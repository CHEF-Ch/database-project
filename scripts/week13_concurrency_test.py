"""实跑第十三周②、③的分步 SQL，按实际锁等待同步两个 ODBC 会话。"""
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--server", default=r".\SQLEXPRESS")
    parser.add_argument("--driver", default="ODBC Driver 18 for SQL Server")
    parser.add_argument("--write", action="store_true", help="将通过的两项证据保存到 result/")
    args = parser.parse_args()
    if not re.fullmatch(r"MilkTeaShop_week11_week13_[A-Za-z0-9_]{1,60}", args.database):
        parser.error("请指定库名以 MilkTeaShop_week11_week13_ 开头的专用验收库")
    pyodbc.pooling = False
    lock_log, isolation_log = [], []
    with connection(args, args.database) as conn:
        metadata = query(conn, """
            SELECT CAST(SERVERPROPERTY('ProductVersion') AS varchar(30)) AS engine,
                   CONVERT(varchar(10), value) AS schema_version
            FROM sys.extended_properties WHERE class = 0 AND name = N'milktea_schema_version';
            """)
        expect(metadata[0]["schema_version"], "2.5")
        for log in (lock_log, isolation_log):
            record(log, "SQL Server / schema", metadata)

    original_rcsi = rcsi(args, lock_log)
    try:
        if original_rcsi:
            rcsi(args, lock_log, False)
        lock_wait(args, lock_log)
        rcsi(args, isolation_log)
        dirty_read(args, isolation_log, "READ UNCOMMITTED, RCSI OFF", "B1", 15)
        dirty_read(args, isolation_log, "READ COMMITTED, RCSI OFF", "B2", 10, waits=True)
        repeated_read(args, isolation_log, "RC")
        repeated_read(args, isolation_log, "RR")
        rcsi(args, isolation_log, True)
        dirty_read(args, isolation_log, "READ COMMITTED, RCSI ON", "B2", 10)
        dirty_read(args, isolation_log, "READCOMMITTEDLOCK, RCSI ON", "B3", 10, waits=True)
    finally:
        if rcsi(args, isolation_log) != original_rcsi:
            rcsi(args, isolation_log, original_rcsi)
        reset(args, isolation_log)

    if args.write:
        date = datetime.now(SHANGHAI).strftime("%Y%m%d")
        result = SCRIPTS.parent / "result"
        for title, log in (("②锁等待", lock_log), ("③隔离级别", isolation_log)):
            (result / f"第13周-{title}-{date}.txt").write_text("\n".join(log) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
