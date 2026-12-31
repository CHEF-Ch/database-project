"""实跑第十三周②—⑤的分步 SQL，按实际锁等待或死锁同步两个 ODBC 会话。"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
from time import monotonic, sleep

import pyodbc


SCRIPTS = Path(__file__).resolve().parent
SHANGHAI = timezone(timedelta(hours=8))
TRAN_COUNT = 'SELECT @@TRANCOUNT AS trancount;'
WAITING = """
SELECT wait_type, wait_resource, blocking_session_id
FROM sys.dm_exec_requests
WHERE session_id = ? AND blocking_session_id = ? AND wait_type LIKE 'LCK[_]M[_]%';
"""
LOCKS = """
SELECT l.request_session_id AS spid, OBJECT_NAME(p.object_id) AS table_name,
       l.resource_type, l.request_mode, l.request_status,
       RTRIM(l.resource_description) AS resource_description
FROM sys.dm_tran_locks AS l
JOIN sys.partitions AS p ON p.hobt_id = l.resource_associated_entity_id
WHERE l.resource_database_id = DB_ID() AND l.request_session_id IN (?, ?)
  AND p.object_id = OBJECT_ID('dbo.item_material')
ORDER BY spid, l.request_status, l.resource_type, l.request_mode;
"""


def expect(actual, expected):
    if actual != expected:
        raise AssertionError(f"实际 {actual!r}，预期 {expected!r}")


def query(conn, sql, *params):
    result = []
    with conn.cursor() as cur:
        cur.execute(sql, *params)
        while True:
            if cur.description:
                columns = [column[0] for column in cur.description]
                result.extend(dict(zip(columns, row)) for row in cur.fetchall())
            if not cur.nextset():
                return result


def record(log, label, rows=()):
    output = " | ".join(", ".join(f"{key}={value}" for key, value in row.items()) for row in rows)
    now = datetime.now(SHANGHAI).isoformat(timespec="milliseconds")
    line = f"{now} {label}" + (f" → {output}" if output else "")
    log.append(line)
    print(line, flush=True)
    return rows


def read_steps(scenario, role):
    path = SCRIPTS / f"week13_{scenario}_{role}.sql"
    parts = re.split(r"^-- step: (\w+)\s*\n", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2]))


@contextmanager
def connection(args, database):
    conn = pyodbc.connect(
        f"DRIVER={{{args.driver}}};SERVER={args.server};DATABASE={database};"
        "Trusted_Connection=yes;TrustServerCertificate=yes;",
        autocommit=True, timeout=5,
    )
    try:
        conn.timeout = 20
        query(conn, "SET LOCK_TIMEOUT 15000;")
        yield conn
    finally:
        conn.close()


@contextmanager
def sessions(args, scenario, log):
    with connection(args, args.database) as a, connection(args, args.database) as b:
        meta = """
        SELECT @@SPID AS spid, DB_NAME() AS database_name,
               transaction_isolation_level AS isolation_level
        FROM sys.dm_exec_sessions WHERE session_id = @@SPID;
        """
        a_meta = record(log, "连接 A（isolation_level=2 表示 READ COMMITTED）", query(a, meta))[0]
        b_meta = record(log, "连接 B", query(b, meta))[0]
        expect(a_meta["database_name"], args.database)
        expect(b_meta["database_name"], args.database)
        expect((a_meta["isolation_level"], b_meta["isolation_level"]), (2, 2))
        if a_meta["spid"] == b_meta["spid"]:
            raise AssertionError("A/B 共用了同一个 SQL Server 会话")

        def for_role(role, conn):
            steps = read_steps(scenario, role)

            def execute(name):
                record(log, f"{role} {name} 开始")
                return record(log, f"{role} {name} 完成", query(conn, steps[name]))

            return execute

        yield a, b, a_meta["spid"], b_meta["spid"], for_role("A", a), for_role("B", b)
        for role, conn in (("A", a), ("B", b)):
            check = query(conn, """
                SELECT @@TRANCOUNT AS trancount, transaction_isolation_level AS isolation_level
                FROM sys.dm_exec_sessions WHERE session_id = @@SPID;
                """)
            expect(record(log, f"{role} 结束（隔离级别已恢复）", check),
                   [{"trancount": 0, "isolation_level": 2}])


def release_after_wait(a, a_id, b_id, blocked_step, release, log):
    """观察到 B 被 A 阻塞后才释放 A。异常路径也释放事务，避免悬挂。"""
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(blocked_step)
        try:
            deadline = monotonic() + 8
            while monotonic() < deadline and not pending.done():
                waiting = query(a, WAITING, b_id, a_id)
                if waiting:
                    record(log, f"B({b_id}) 等待 A({a_id})，原料 P=M9900001", waiting)
                    locks = record(log, "dbo.item_material 锁快照", query(a, LOCKS, a_id, b_id))
                    held = {
                        (row["resource_type"], row["resource_description"])
                        for row in locks if row["spid"] == a_id and row["request_status"] == "GRANT"
                    }
                    requested = {
                        (row["resource_type"], row["resource_description"])
                        for row in locks if row["spid"] == b_id and row["request_status"] in ("WAIT", "CONVERT")
                    }
                    if not held & requested:
                        raise AssertionError("A 持有的库存锁与 B 等待的库存资源不一致")
                    break
                sleep(0.05)
            else:
                if pending.done():
                    pending.result()
                raise AssertionError("B 未出现由 A 引起的预期锁等待")
            release()
        finally:
            query(a, "IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;")
        return pending.result(timeout=20)


def observe_wait(observer, a_id, b_id, log, label):
    """观察 B 在 A 持有的库存键上等待，返回当时的锁快照。"""
    deadline = monotonic() + 8
    while monotonic() < deadline:
        waiting = query(observer, WAITING, b_id, a_id)
        if waiting:
            record(log, f"{label}：B({b_id}) 等待 A({a_id})", waiting)
            locks = record(log, "dbo.item_material 锁快照", query(observer, LOCKS, a_id, b_id))
            held = {
                (row["resource_type"], row["resource_description"])
                for row in locks if row["spid"] == a_id and row["request_status"] == "GRANT"
            }
            requested = {
                (row["resource_type"], row["resource_description"])
                for row in locks if row["spid"] == b_id and row["request_status"] in ("WAIT", "CONVERT")
            }
            if not held & requested:
                raise AssertionError("A 持有的库存锁与 B 等待的库存资源不一致")
            return locks
        sleep(0.05)
    raise AssertionError("B 未出现由 A 引起的预期锁等待")


def guard(run, step, role, errors, log):
    """在线程里执行可能被死锁终止的语句，把错误收集下来而不是让线程静默抛出。"""
    try:
        return run(step)
    except pyodbc.Error as exc:
        text = " ".join(str(part) for part in exc.args)
        errors[role] = text
        record(log, f"{role} {step} 失败", [{"error": text}])
        return None


def reset(args, log):
    script = (SCRIPTS / "week13_reset.sql").read_text(encoding="utf-8-sig")
    with connection(args, args.database) as conn:
        for batch in re.split(r"^GO\s*$", script.replace(":ON ERROR EXIT\n", "", 1), flags=re.MULTILINE):
            if batch.strip():
                query(conn, batch)
        stocks = query(conn, """
            SELECT material_id, stock_qty FROM dbo.item_material
            WHERE material_id IN ('M9900001', 'M9900002') ORDER BY material_id;
            """)
        expect([row["stock_qty"] for row in stocks], [10, 8])
        record(log, "重置基线", stocks)


def lock_wait(args, log):
    for end in ("commit", "rollback"):
        record(log, f"② 普通写入等待，A {end}")
        reset(args, log)
        with sessions(args, "lock_wait", log) as (a, _, a_id, b_id, run_a, run_b):
            run_a("A1")
            run_b("B1")
            expect(run_a("A2"), [{"order_status": "PENDING", "qty": 2, "stock_qty": 10, "reserved_qty": 0}])
            expect(run_a("A3"), [{"stock_qty": 8, "trancount": 1}])

            def finish_order():
                expect(run_a("A4"), [{"affected": 1}])
                run_a(f"A5_{end}")

            expect(release_after_wait(a, a_id, b_id, lambda: run_b("B2"), finish_order, log),
                   [{"affected": 1}])
            committed = end == "commit"
            expect(run_b("B3"), [{
                "stock_qty": 13 if committed else 15,
                "reserved_qty": 0,
                "order_status": "COMPLETED" if committed else "PENDING",
                "paid_and_completed": committed,
                "restock_status": "RECEIVED",
                "sales": int(committed),
                "receipts": 1,
                "updates": 2 if committed else 1,
            }])
            expect(run_a("A6_repeat"), [{"affected": 0}])
            record(log, "A 重复调用 usp_complete_order：affected=0，未重复完成")
            expect(run_b("B4_repeat"), [{"affected": 0}])
            record(log, "B 重复调用 usp_receive_restock：affected=0，未重复入库")
        record(log, f"PASS ② A {end}")


def dirty_read(args, log, label, step, initial_stock, waits=False):
    record(log, f"③ 脏读对照：{label}")
    reset(args, log)
    with sessions(args, "dirty_read", log) as (a, _, a_id, b_id, run_a, run_b):
        run_b("B0")
        expect(run_a("A1"), [{"affected": 1}, {"stock_qty": 15, "trancount": 1}])

        def rollback_restock():
            expect(run_a("A2"), [{"stock_qty": 10, "restock_status": "PENDING", "receipts": 0, "updates": 0}])

        if waits:
            read = release_after_wait(a, a_id, b_id, lambda: run_b(step), rollback_restock, log)
        else:
            read = run_b(step)
            rollback_restock()
        expect(read, [{"stock_qty": initial_stock}])
        expect(run_b("B4"), [{"stock_qty": 10}])
    record(log, f"PASS ③ {label}")


def repeated_read(args, log, isolation):
    record(log, f"③ 同一事务两次读：{isolation}")
    reset(args, log)
    with sessions(args, "repeatable_read", log) as (a, _, a_id, b_id, run_a, run_b):
        run_a("A0")
        run_b("B1")
        expect(run_a(f"A1_{isolation}"), [{"stock_qty": 10, "trancount": 1}])
        if isolation == "RC":
            expect(run_b("B2"), [{"affected": 1}])
            expect(run_a("A2"), [{"stock_qty": 15, "trancount": 1}])
            expect(run_a("A3"), [{"trancount": 0}])
        else:
            def finish_reader():
                expect(run_a("A2"), [{"stock_qty": 10, "trancount": 1}])
                expect(run_a("A3"), [{"trancount": 0}])

            expect(release_after_wait(a, a_id, b_id, lambda: run_b("B2"), finish_reader, log),
                   [{"affected": 1}])
        expect(run_b("B3"), [{"stock_qty": 15, "restock_status": "RECEIVED", "receipts": 1}])
    record(log, f"PASS ③ 两次读 {isolation}")


def rcsi(args, log, enabled=None):
    with connection(args, "master") as conn:
        if enabled is not None:
            setting = "ON" if enabled else "OFF"
            query(conn, f"ALTER DATABASE [{args.database}] SET READ_COMMITTED_SNAPSHOT {setting};")
        rows = query(conn, """
            SELECT name, is_read_committed_snapshot_on AS rcsi, snapshot_isolation_state_desc AS snapshot_isolation
            FROM sys.databases WHERE name = ?;
            """, args.database)
        value = record(log, "数据库隔离设置", rows)[0]["rcsi"]
        if enabled is not None:
            expect(value, enabled)
        return value


DEADLOCK = "1205"
MATERIALS = {"A": "M9900001", "B": "M9900002"}
BASELINE = {"M9900001": 10, "M9900002": 8}


def own_stock(conn, material_id):
    return query(conn, "SELECT stock_qty FROM dbo.item_material WHERE material_id = ?;", material_id)


def deadlock(args, log):
    """④ 交叉顺序：A 扣 P 后请求 Q，B 扣 Q 后请求 P，捕获 1205 与受害方回滚。"""
    record(log, "④ 交叉顺序：A 扣 P → 请求 Q，B 扣 Q → 请求 P")
    reset(args, log)
    errors = {}
    with sessions(args, "deadlock", log) as (a, b, a_id, b_id, run_a, run_b):
        run_a("A1")
        run_b("B1")
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(guard, run_b, "B2", "B", errors, log)
            observe_wait(a, a_id, b_id, log, "④ B2 请求 P")
            try:
                run_a("A2")
            except pyodbc.Error as exc:
                errors["A"] = " ".join(str(part) for part in exc.args)
                record(log, f"A({a_id}) A2 请求 Q 失败", [{"error": errors["A"]}])
            pending.result(timeout=20)

        victims = [role for role, text in errors.items() if DEADLOCK in text]
        expect(len(errors), 1)
        expect(len(victims), 1)
        victim = victims[0]
        survivor = "B" if victim == "A" else "A"
        record(log, "死锁受害方与错误号", [{
            "role": victim, "error_1205": DEADLOCK in errors[victim], "error": errors[victim],
        }])

        conns = {"A": a, "B": b}
        counts = {role: query(conn, TRAN_COUNT)[0]["trancount"] for role, conn in conns.items()}
        record(log, "两方事务计数", [{"role": role, "trancount": value} for role, value in counts.items()])
        expect(counts[victim], 0)
        expect(counts[survivor], 1)

        # 幸存者仍持有未提交的扣料；受害方已不持有该资源的锁。
        survivor_stock = own_stock(conns[survivor], MATERIALS[survivor])
        expect(survivor_stock, [{"stock_qty": BASELINE[MATERIALS[survivor]] - 2}])
        record(log, "幸存者仍持有未提交的扣料", [{
            "role": survivor, "material_id": MATERIALS[survivor],
            "stock_qty": survivor_stock[0]["stock_qty"],
        }])
        locks = record(log, "死锁后锁快照", query(conns[survivor], LOCKS, a_id, b_id))
        survivor_spid = b_id if victim == "A" else a_id
        victim_spid = a_id if victim == "A" else b_id
        # 正向对照：幸存方仍有锁行，证明 LOCKS 查询没有返回空集（空集时下面的“受害方无锁”会空转通过）。
        expect(len([row for row in locks if row["spid"] == survivor_spid]) > 0, True)
        expect([row for row in locks if row["spid"] == victim_spid], [])

        (run_a if survivor == "A" else run_b)(f"{survivor}3_rollback")
        # 幸存者回滚后，受害方读到的仍是基线值：其未提交的扣料已被 1205 撤销。
        victim_stock = own_stock(conns[victim], MATERIALS[victim])
        expect(victim_stock, [{"stock_qty": BASELINE[MATERIALS[victim]]}])
        record(log, "受害方未提交的扣料已随事务回滚", [{
            "role": victim, "material_id": MATERIALS[victim],
            "stock_qty": victim_stock[0]["stock_qty"],
        }])
        expect(query(a, """
            SELECT material_id, stock_qty FROM dbo.item_material
            WHERE material_id IN ('M9900001', 'M9900002') ORDER BY material_id;
            """), [{"material_id": "M9900001", "stock_qty": 10}, {"material_id": "M9900002", "stock_qty": 8}])
        record(log, "双方事务结束后回到基线 P=10、Q=8")
    record(log, f"PASS ④ 交叉顺序出现 1205，受害方为 {victim}")


def ordered(args, log):
    """④ 同序改进：两条业务都按 material_id 升序，只出现普通等待。"""
    record(log, "④ 同序改进：A 按 P→Q 扣料，B 走真实补货过程（内部 ORDER BY material_id，也是 P→Q）")
    reset(args, log)
    errors = {}
    with sessions(args, "ordered", log) as (a, _, a_id, b_id, run_a, run_b):
        run_b("B0")
        run_a("A1")
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(guard, run_b, "B1", "B", errors, log)
            observe_wait(a, a_id, b_id, log, "④ 同序 B1 在 P 上等待")
            run_a("A2")
            run_a("A3")
            result = pending.result(timeout=20)
        expect(errors, {})
        expect(result, [{"affected": 1}])
        expect(run_b("B2"), [{
            "p_qty": 10, "q_qty": 8, "restock_status": "RECEIVED", "receipts": 2, "p_updates": 2,
        }])
        run_b("B3")
    record(log, "PASS ④ 同序后无 1205，B 等 A 提交后完成入库")


def purchase(args, log):
    """⑤ P=10 时两个会话各购 P×6：提交轮只有 A 成单，B 的单库存不足停在 PENDING；回滚轮 A 全撤、B 继续后自行回滚。"""
    for end in ("commit", "rollback"):
        record(log, f"⑤ P=10 时两个会话各购 P×6，A {end}")
        reset(args, log)
        with sessions(args, "purchase", log) as (a, _, a_id, b_id, run_a, run_b):
            expect(run_b("B0"), [{"order_id": "209912130012", "order_status": "PENDING"}])
            record(log, "B 已建自己的待支付单 209912130012（尚未预占、未扣料）")
            expect(run_a("A1"), [{
                "spid": a_id, "stock_qty": 10, "reserved_qty": 6, "trancount": 1,
            }])
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(run_b, "B1")
                try:
                    observe_wait(a, a_id, b_id, log, "⑤ B1 购 P×6 被 A 的预占挡住")
                    expect(run_a("A2"), [{"stock_qty": 4, "reserved_qty": 0}])
                    run_a(f"A3_{end}")
                finally:
                    # 断言失败时也要释放 A 的锁，否则线程里的 B1 会一直挂到 LOCK_TIMEOUT。
                    query(a, "IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;")
                blocked = pending.result(timeout=20)
            if end == "commit":
                expect(blocked, [{"reserved": 0, "moved": 0, "trancount": 1}])
                record(log, "A 提交后 B 重新评估可售量不足，预占 0 行→支付失败；moved=0 证明订单没被改状态")
                expect(run_b("B2"), [{
                    "stock_qty": 4, "reserved_qty": 0, "a_orders": 1, "a_sales": 1, "a_usages": 1,
                    "b_orders": 1, "b_status": "PENDING", "b_paid_at": None,
                    "b_pay_method": None, "b_items": 1, "b_usages": 0, "b_logs": 0,
                    "fixture_orders": 4,
                }])
                expect(run_a("A4_repeat"), [{
                    "affected": 0, "stock_qty": 4, "reserved_qty": 0, "sales": 1,
                }])
            else:
                expect(blocked, [{"reserved": 1, "moved": 1, "trancount": 1}])
                record(log, "A 回滚后 B 的预占得以继续并转 MAKING，B 自行回滚后订单回到 PENDING")
                expect(run_b("B2"), [{
                    "stock_qty": 10, "reserved_qty": 0, "a_orders": 0, "a_sales": 0, "a_usages": 0,
                    "b_orders": 1, "b_status": "PENDING", "b_paid_at": None,
                    "b_pay_method": None, "b_items": 1, "b_usages": 0, "b_logs": 0,
                    "fixture_orders": 3,
                }])
                expect(run_a("A4_check"), [{
                    "stock_qty": 10, "reserved_qty": 0, "orders": 0, "usages": 0, "logs": 0,
                }])
        record(log, f"PASS ⑤ 并发购买（A {end}）")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--server", default=r".\SQLEXPRESS")
    parser.add_argument("--driver", default="ODBC Driver 18 for SQL Server")
    parser.add_argument("--write", action="store_true", help="将通过项的证据保存到 result/")
    parser.add_argument(
        "--only", default="",
        help="只跑指定场景，逗号分隔：locks,isolation,deadlock,purchase；默认全部",
    )
    args = parser.parse_args()
    if not re.fullmatch(r"MilkTeaShop_week11_week13_[A-Za-z0-9_]{1,60}", args.database):
        parser.error("请指定库名以 MilkTeaShop_week11_week13_ 开头的专用验收库")
    wanted = {name.strip() for name in args.only.split(",") if name.strip()} or {
        "locks", "isolation", "deadlock", "purchase",
    }
    unknown = wanted - {"locks", "isolation", "deadlock", "purchase"}
    if unknown:
        parser.error(f"未知场景：{', '.join(sorted(unknown))}")
    pyodbc.pooling = False
    logs = {"locks": [], "isolation": [], "deadlock": [], "purchase": []}
    titles = {"locks": "②锁等待", "isolation": "③隔离级别", "deadlock": "④死锁", "purchase": "⑤并发业务"}
    with connection(args, args.database) as conn:
        metadata = query(conn, """
            SELECT CAST(SERVERPROPERTY('ProductVersion') AS varchar(30)) AS engine,
                   CONVERT(varchar(10), value) AS schema_version
            FROM sys.extended_properties WHERE class = 0 AND name = N'milktea_schema_version';
            """)
        if metadata[0]["schema_version"] not in {"2.5", "2.6", "2.7", "3.0"}:
            raise AssertionError(f"需要 v2.5 及以上专用库，实际 {metadata!r}")
        for name in wanted:
            record(logs[name], "SQL Server / schema", metadata)

    original_rcsi = rcsi(args, logs["locks"] if "locks" in wanted else [])
    try:
        if "locks" in wanted:
            if original_rcsi:
                rcsi(args, logs["locks"], False)
            lock_wait(args, logs["locks"])
        if "isolation" in wanted:
            rcsi(args, logs["isolation"])
            dirty_read(args, logs["isolation"], "READ UNCOMMITTED, RCSI OFF", "B1", 15)
            dirty_read(args, logs["isolation"], "READ COMMITTED, RCSI OFF", "B2", 10, waits=True)
            repeated_read(args, logs["isolation"], "RC")
            repeated_read(args, logs["isolation"], "RR")
            rcsi(args, logs["isolation"], True)
            dirty_read(args, logs["isolation"], "READ COMMITTED, RCSI ON", "B2", 10)
            dirty_read(args, logs["isolation"], "READCOMMITTEDLOCK, RCSI ON", "B3", 10, waits=True)
        if "deadlock" in wanted:
            rcsi(args, logs["deadlock"])
            deadlock(args, logs["deadlock"])
            ordered(args, logs["deadlock"])
        if "purchase" in wanted:
            rcsi(args, logs["purchase"])
            purchase(args, logs["purchase"])
    finally:
        # 收尾也要落盘：否则“结束已恢复 RCSI”只是代码行为，证据里看不到（旧版写入字面量 [] 被丢弃）。
        tail = logs["isolation"] if "isolation" in wanted else logs[sorted(wanted)[0]]
        if rcsi(args, []) != original_rcsi:
            rcsi(args, tail, original_rcsi)
        reset(args, tail)

    if args.write:
        date = datetime.now(SHANGHAI).strftime("%Y%m%d")
        result = SCRIPTS.parent / "result"
        for name in wanted:
            log = logs[name]
            if log:
                (result / f"第13周-{titles[name]}-{date}.txt").write_text("\n".join(log) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
