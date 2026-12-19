"""第十五周：从专用 SQL Server 库生成、复核并导出连续 90 天的商品日销量。"""
import argparse
import csv
import hashlib
import io
import re
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

import pyodbc

ROOT = Path(__file__).resolve().parents[1]
DB = "MilkTeaShop_week15_synthetic"
OUT = ROOT / "result/week15"
START = date(2026, 9, 15)
DAYS = [START + timedelta(days=i) for i in range(90)]
FIELDS = "product_id sales_date sales_qty weekday_no is_weekend is_holiday is_workday".split()
VALID = {"PAID", "MAKING", "COMPLETED"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sql(path):
    return (ROOT / path).read_text(encoding="utf-8-sig")


def connect(database, server):
    driver = next((d for d in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server")
                   if d in pyodbc.drivers()), None)
    check(driver, "需要 Microsoft ODBC Driver 17 或 18")
    check(re.fullmatch(r"[\w.\\-]+", server), "请提供本机 SQL Server 实例名")
    return pyodbc.connect(f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};"
                          "Trusted_Connection=yes;TrustServerCertificate=yes;",
                          autocommit=True, timeout=8)


def run(cur, batch):
    cur.execute(batch)
    while cur.nextset():
        pass


def build(cur):
    """仅新空库。保留项目原始 DDL 和约束，剔除脚本原有的切库指令。"""
    for name in ("01-schema.sql", "constraint.sql", "function.sql"):
        source = sql("sql/" + name).replace("USE [MilkTeaShop];", "")
        if name == "constraint.sql":
            # 第四周附带的反例会回滚外层事务。这里只部署约束定义。
            source, marker, _ = source.partition("CREATE TABLE #results")
            check(marker and "CK_mkt_member_coupon_coupon_status" in source, "约束脚本分界已变化")
        check(not re.search(r"(?im)^\s*USE\s+", source), f"{name} 出现额外切库指令")
        for batch in re.split(r"(?im)^[ \t]*GO[ \t]*$", source):
            if re.search(r"\S", re.sub(r"/\*.*?\*/|--[^\n]*", "", batch, flags=re.S)):
                run(cur, batch)
    seeds = sql("sql/02-seed.sql")
    for table in ("staff_employee", "item_material", "item_product", "item_recipe"):
        statements = re.findall(rf"^INSERT INTO {table} \(.*?;", seeds, re.M | re.S)
        check(len(statements) == 1, f"缺少或重复的种子 INSERT {table}")
        run(cur, statements[0])
    run(cur, sql("scripts/week15_synth_data.sql"))


def calendar(day):
    weekday = day.isoweekday()
    holiday = (date(2026, 9, 25) <= day <= date(2026, 9, 27)
               or date(2026, 10, 1) <= day <= date(2026, 10, 7))
    makeup = day in (date(2026, 9, 20), date(2026, 10, 10))
    return weekday, int(weekday >= 6), int(holiday), int(makeup or (weekday < 6 and not holiday))


def audit(cur):
    """用原始明细独立重算，避免用特征查询本身作期望值。"""
    products = dict(cur.execute("SELECT product_id, size FROM dbo.item_product WHERE sale_status='ON_SALE'").fetchall())
    check(set(products) == {f"P{i:07d}" for i in range(1, 6)}, "商品清单错误")
    recipe = defaultdict(list)
    for product, mat, qty in cur.execute("SELECT product_id, material_id, qty FROM dbo.item_recipe"):
        recipe[product].append((mat, qty))
    orders = {}
    for oid, created, status, subtotal, discount, total in cur.execute(
            "SELECT order_id,created_at,order_status,item_subtotal,coupon_discount,total_amount FROM dbo.shop_order"):
        check(created.date() in DAYS and oid[:8] == created.strftime("%Y%m%d"), f"日期越界 {oid}")
        check(total == subtotal - discount, f"订单金额不符 {oid}")
        orders[oid] = (created.date(), status, subtotal)
    statuses = Counter(v[1] for v in orders.values())
    check(set(statuses) == VALID | {"PENDING", "CANCELLED", "REFUNDED"}, "状态覆盖不足")
    sold, all_units, amounts, lines, usage, reserved = (Counter() for _ in range(6))
    multi_cup = 0
    for oid, pid, size, qty, price in cur.execute(
            "SELECT order_id,product_id,size,qty,unit_price FROM dbo.order_item"):
        day, status, _ = orders[oid]
        check(products[pid] == size and qty > 0 and price > 0 and recipe[pid], f"非法明细 {oid}")
        multi_cup += qty > 1
        lines[oid] += 1
        amounts[oid] += qty * price
        all_units[day, pid] += qty
        if status in VALID:
            sold[day, pid] += qty
        for mat, unit in recipe[pid]:
            if status in VALID or status == "REFUNDED":
                usage[day, mat] += qty * unit
            elif status == "PENDING":
                reserved[mat] += qty * unit
    check(all(oid in lines and amounts[oid] == row[2] for oid, row in orders.items()), "订单缺明细或金额不符")
    multi_line = sum(n > 1 for n in lines.values())
    check(multi_cup and multi_line, "缺少多杯或多明细样本")

    stock = {m: (qty, held) for m, qty, held in cur.execute(
        "SELECT material_id,stock_qty,reserved_qty FROM dbo.item_material")}
    history = cur.execute("""
        SELECT sales_date, material_id, opening_qty, inbound_qty, used_qty, closing_qty
        FROM dbo.week15_inventory ORDER BY sales_date,material_id""").fetchall()
    check([(r[0], r[1]) for r in history] == [(d, m) for d in DAYS for m in sorted(stock)], "库存日期不完整")
    last = {}
    for day, mat, opening, inbound, used, end in history:
        check(min(opening, inbound, used, end) >= 0 and opening == last.get(mat, opening)
              and opening + inbound - used == end and used == usage[day, mat], f"库存不平 {day} {mat}")
        last[mat] = end
    check(all(stock[m] == (last[m], reserved[m]) for m in stock), "期末库存或预占不匹配")

    cur.execute(sql("sql/feature_dataset.sql"))
    check([c[0] for c in cur.description] == FIELDS, "特征列不符")
    rows = [(p, d, n, *map(int, flags)) for p, d, n, *flags in cur.fetchall()]
    expected = [(p, d, sold[d, p], *calendar(d)) for d in DAYS for p in sorted(products)]
    check(rows == expected, "日期、商品、销量、标记或排序与独立重算不一致")
    summary = Counter()
    for d, p, n in cur.execute("""
        SELECT c.sales_date, f.product_id, SUM(f.sold_qty)
        FROM dbo.week15_calendar c CROSS APPLY dbo.fn_sales_summary(c.sales_date,c.sales_date) f
        GROUP BY c.sales_date, f.product_id"""):
        summary[d, p] = n
    check(summary == sold, "fn_sales_summary 对账失败")
    empty = [(d, p) for p, d, *_ in rows if not all_units[d, p]]
    invalid = [(d, p) for p, d, n, *_ in rows if not n and all_units[d, p]]
    check(empty and invalid, "未覆盖两种补零情形")
    train = [r for r in rows if r[1] < DAYS[76]]
    test = [r for r in rows if r[1] >= DAYS[76]]
    check(len(train) == 380 and len(test) == 70 and train[-1][1] < test[0][1]
          and train + test == rows, "时间切分错误")

    version = cur.execute("SELECT SERVERPROPERTY('ProductVersion')").fetchval()
    report = [
        f"数据库 {DB}    SQL Server {version}",
        f"固定种子 20261214    窗口 {START} 至 {DAYS[-1]}",
        f"订单 {len(orders)}    明细 {sum(lines.values())}    多明细订单 {multi_line}    多杯明细 {multi_cup}",
        "订单数  " + "  ".join(f"{s}={statuses[s]}" for s in sorted(statuses)),
        f"所有状态 {sum(all_units.values())} 杯    有效销量 {sum(sold.values())} 杯    排除 {sum(all_units.values())-sum(sold.values())} 杯",
        f"无单补零 {len(empty)} 行（例 {empty[0][0]} {empty[0][1]}）    仅无效单补零 {len(invalid)} 行（例 {invalid[0][0]} {invalid[0][1]}）",
        f"PASS  {len(history)} 行原料日库存，配方耗用、连续结存、期末库存与预占逐项相符",
        "PASS  450 个商品日，原始明细与 fn_sales_summary 两路对账差异均为 0",
        "PASS  90 天 × 5 款，日期连续，重复键、缺失值、负销量均为 0",
        "PASS  训练与测试按日期划分，同日无交叉，顺序拼接等于全集",
    ]
    daily = Counter()
    for _, d, qty, *_ in rows:
        daily[d] += qty
    groups = defaultdict(list)
    for day in DAYS:
        _, _, holiday, work = calendar(day)
        groups["节假日" if holiday else "工作日" if work else "普通周末"].append(daily[day])
    for label, values in groups.items():
        report.append(f"{label} {len(values)} 天    总量 {sum(values)} 杯    日均 {sum(values)/len(values):.2f} 杯")
    for pid in sorted(products):
        report.append(f"{pid}    训练 {sum(r[2] for r in train if r[0]==pid)} 杯    测试 {sum(r[2] for r in test if r[0]==pid)} 杯")
    data = {}
    for name, subset in (("full", rows), ("train", train), ("test", test)):
        buf = io.StringIO(newline="")
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(FIELDS)
        writer.writerows(subset)
        data[name + ".csv"] = buf.getvalue().encode("utf-8")
        digest = hashlib.sha256(data[name + ".csv"]).hexdigest()
        report.append(f"{name}.csv  {subset[0][1]} 至 {subset[-1][1]}  {len(subset)} 行  SHA256 {digest}")
    return data, report


def export_history(cur, folder):
    """导出实验分析用的源字段，便于在没有 SQL Server 时核对明细。"""
    queries = {
        "shop_order": "order_id,created_at,order_status,item_subtotal,coupon_discount,total_amount",
        "order_item": "order_id,item_line,product_id,size,qty,unit_price",
        "item_product": "product_id,name,size,unit_price,sale_status",
        "item_recipe": "product_id,material_id,qty",
        "item_material": "material_id,name,unit,stock_qty,reserved_qty,safety_stock",
        "week15_inventory": "sales_date,material_id,opening_qty,inbound_qty,used_qty,closing_qty",
    }
    folder.mkdir(parents=True, exist_ok=True)
    for table, columns in queries.items():
        cur.execute(f"SELECT {columns} FROM dbo.{table} ORDER BY 1,2")
        with (folder / (table + ".csv")).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(columns.split(","))
            writer.writerows(cur)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", default=r".\SQLEXPRESS")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="只读核对已有库和导出文件")
    mode.add_argument("--history", action="store_true", help="同时导出六份合成历史数据")
    args = parser.parse_args()
    with closing(connect("master", args.server)) as cn:
        cur = cn.cursor()
        if cur.execute("SELECT DB_ID(?)", DB).fetchval() is None:
            check(not args.check, "找不到实验库")
            cur.execute(f"CREATE DATABASE [{DB}]")
    with closing(connect(DB, args.server)) as cn:
        cur = cn.cursor()
        check(cur.execute("SELECT DB_NAME()").fetchval() == DB, "目标库错误")
        cur.execute("SET XACT_ABORT ON; SET NOCOUNT ON; SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;")
        fresh = not cur.execute("SELECT COUNT(*) FROM sys.tables").fetchval()
        if fresh:
            check(not args.check, "实验库为空")
            # 两次都从空库建表，首次完整回滚，第二次通过全量比对后才提交。
            for attempt in (1, 2):
                cur.execute("BEGIN TRANSACTION")
                try:
                    build(cur)
                    result = audit(cur)
                    if attempt == 1:
                        first = result
                        cur.execute("ROLLBACK TRANSACTION")
                        print("PASS  第一遍生成及核对完成，已回滚至空库")
                    else:
                        check(result == first, "两次生成的 CSV 或统计不一致")
                        cur.execute("COMMIT TRANSACTION")
                        print("PASS  第二遍结果一致，已提交至独立库")
                except BaseException:
                    cur.execute("IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION")
                    raise
        # 已有库只查询，不覆盖数据。再次核对实际持久化的内容。
        data, report = audit(cur)
        if fresh:
            check((data, report) == first, "提交后数据不一致")
        if args.history:
            export_history(cur, OUT / "history")
    print("\n".join(report))
    if args.check:
        for name, payload in data.items():
            check((OUT / name).read_bytes() == payload, f"{name} 与数据库不一致")
        print("PASS  三份 CSV 逐字节回读一致")
    else:
        OUT.mkdir(parents=True, exist_ok=True)
        for name, payload in data.items():
            (OUT / name).write_bytes(payload)
        (OUT / "quality.txt").write_bytes(("\n".join(report) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
