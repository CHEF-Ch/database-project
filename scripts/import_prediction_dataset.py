"""把第十五周导出的商品日销量 CSV 装载到 v3.0 的数据库表。

用法：
    python -X utf8 scripts/import_prediction_dataset.py --database MilkTeaShop_week11_v30_demo

只接受 v3.0 的隔离库。脚本先校验 CSV 的列、行数、商品、日期连续性、补零和
日期特征，再与数据库中的 prediction_calendar 核对。首次运行写入
prediction_dataset 和 prediction_sales_daily；重复运行只校验，不覆盖。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import re
from contextlib import closing
from pathlib import Path

import pyodbc

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "result/week15/full.csv"
DEFAULT_VERSION = "week15-20261214"
FIELDS = "product_id sales_date sales_qty weekday_no is_weekend is_holiday is_workday".split()
PROTECTED = {"master", "model", "msdb", "tempdb", "MilkTeaShop", "MilkTeaShop_v01"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def connect(database, server):
    driver = next((d for d in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server")
                   if d in pyodbc.drivers()), None)
    check(driver, "需要 Microsoft ODBC Driver 17 或 18")
    check(re.fullmatch(r"[\w.\\-]+", server), "请提供本机 SQL Server 实例名")
    check(database not in PROTECTED, "请选择独立的 v3.0 测试库，不要写业务库")
    check(database.startswith(("MilkTeaShop_week11_v30", "MilkTeaShop_week16", "MilkTeaShop_v30")),
          "数据库名需以 MilkTeaShop_v30 或 MilkTeaShop_week11_v30 开头")
    return pyodbc.connect(
        f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};"
        "Trusted_Connection=yes;TrustServerCertificate=yes;",
        autocommit=False, timeout=8)


def read_csv(path):
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    check(reader.fieldnames == FIELDS, f"CSV 表头不符：{reader.fieldnames}")
    rows = []
    for item in reader:
        rows.append((
            item["product_id"], item["sales_date"], int(item["sales_qty"]),
            int(item["weekday_no"]), int(item["is_weekend"]),
            int(item["is_holiday"]), int(item["is_workday"]),
        ))
    return rows, hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", default=r".\SQLEXPRESS")
    parser.add_argument("--database", required=True)
    parser.add_argument("--csv", type=Path, default=CSV_PATH)
    parser.add_argument("--dataset-version", default=DEFAULT_VERSION)
    args = parser.parse_args()

    rows, digest = read_csv(args.csv)
    check(len(rows) == 450, f"期望 450 行，实际 {len(rows)}")
    products = sorted({r[0] for r in rows})
    dates = sorted({r[1] for r in rows})
    check(products == [f"P{i:07d}" for i in range(1, 6)], f"商品清单不符：{products}")
    check(len(dates) == 90 and dates[0] == "2026-09-15" and dates[-1] == "2026-12-13", "日期窗不符")
    check(len({(r[0], r[1]) for r in rows}) == len(rows), "存在重复商品日")
    check(all(r[2] >= 0 for r in rows), "销量出现负数")
    check(all(len(r) == 7 for r in rows), "列数异常")
    for pid in products:
        own = sorted(r[1] for r in rows if r[0] == pid)
        check(own == dates, f"{pid} 日期不完整")
    period_start, period_end = dates[0], dates[-1]

    with closing(connect(args.database, args.server)) as cn:
        cur = cn.cursor()
        version = cur.execute(
            "SELECT CONVERT(nvarchar(20), value) FROM sys.extended_properties "
            "WHERE class=0 AND name=N'milktea_schema_version'"
        ).fetchval()
        check(version == "3.0", f"目标库版本为 {version}，需要 3.0")
        on_sale = sorted(r[0] for r in cur.execute(
            "SELECT product_id FROM dbo.item_product WHERE sale_status='ON_SALE'"))
        check(on_sale == products, f"在售商品与数据集商品不一致：{on_sale}")

        cal = {str(d): (w, we, ho, wk) for d, w, we, ho, wk in cur.execute(
            "SELECT cal_date, weekday_no, is_weekend, is_holiday, is_workday "
            "FROM dbo.prediction_calendar WHERE cal_date BETWEEN ? AND ?",
            period_start, period_end)}
        check(len(cal) == len(dates), "prediction_calendar 日期不完整")
        for r in rows:
            pid, day, qty, w, we, ho, wk = r
            check(cal[day] == (w, we, ho, wk), f"日期特征与日历不一致 {day}")

        existing = cur.execute(
            "SELECT period_start, period_end, row_count, sha256 "
            "FROM dbo.prediction_dataset WHERE dataset_version = ?",
            args.dataset_version,
        ).fetchone()
        if existing:
            check(str(existing[0]) == period_start and str(existing[1]) == period_end
                  and int(existing[2]) == len(rows) and existing[3].strip() == digest,
                  "同名数据集版本已存在但元数据不同，拒绝覆盖")
            actual = [
                (r[0], str(r[1]), int(r[2]), int(r[3]), int(r[4]), int(r[5]), int(r[6]))
                for r in cur.execute(
                    "SELECT product_id, sales_date, sales_qty, weekday_no, "
                    "is_weekend, is_holiday, is_workday "
                    "FROM dbo.prediction_sales_daily WHERE dataset_version = ? "
                    "ORDER BY sales_date, product_id", args.dataset_version)
            ]
            check(actual == rows, "已导入的明细与 CSV 不一致")
            print(f"PASS  数据集 {args.dataset_version} 已存在，450 行与 CSV 逐项一致")
        else:
            cur.execute(
                "INSERT dbo.prediction_dataset "
                "(dataset_version, period_start, period_end, row_count, sha256, source_note) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                args.dataset_version, period_start, period_end, len(rows), digest,
                "第十五周 full.csv；训练 2026-09-15 至 2026-11-29，测试 2026-11-30 至 2026-12-13",
            )
            cur.executemany(
                "INSERT dbo.prediction_sales_daily "
                "(dataset_version, product_id, sales_date, sales_qty, weekday_no, "
                "is_weekend, is_holiday, is_workday) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [(args.dataset_version, *r) for r in rows],
            )
            cn.commit()
            print(f"PASS  数据集 {args.dataset_version} 已导入 {len(rows)} 行")
        print(f"PASS  数据集 {args.dataset_version}  期间 {period_start} 至 {period_end}  "
              f"{len(products)} 个商品 × {len(dates)} 天  SHA256 {digest}")
        print(f"PASS  在售商品 {len(on_sale)} 个；日期特征与 prediction_calendar 450 行一致；无重复、负销量")


if __name__ == "__main__":
    main()
