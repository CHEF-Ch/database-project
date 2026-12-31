"""读取 v3.0 数据库，输出第 16/17 周预测、补货单和反馈的只读报表。

用法：
    python -X utf8 scripts/prediction_report.py --database MilkTeaShop_week11_v30_final_20261231
"""
from __future__ import annotations

import argparse
import re
from contextlib import closing
from pathlib import Path

import pyodbc

PROTECTED = {"master", "model", "msdb", "tempdb", "MilkTeaShop", "MilkTeaShop_v01"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def connect(database, server):
    driver = next(
        (d for d in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server")
         if d in pyodbc.drivers()), None)
    check(driver, "需要 Microsoft ODBC Driver 17 或 18")
    check(re.fullmatch(r"[\w.\\-]+", server), "请提供本机 SQL Server 实例名")
    check(database not in PROTECTED, "请选择独立测试库")
    return pyodbc.connect(
        f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};"
        "Trusted_Connection=yes;TrustServerCertificate=yes;",
        autocommit=True, timeout=10)


def section(title):
    print()
    print("=" * 78)
    print(title)
    print("=" * 78)


def table(cur, sql, params=()):
    rows = cur.execute(sql, *params).fetchall()
    if not rows:
        print("(无记录)")
        return
    headers = [d[0] for d in cur.description]
    print(" | ".join(headers))
    print("-" * 78)
    for row in rows:
        print(" | ".join("" if v is None else str(v) for v in row))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", default=r".\SQLEXPRESS")
    parser.add_argument("--database", required=True)
    args = parser.parse_args()

    with closing(connect(args.database, args.server)) as cn:
        cur = cn.cursor()
        version = cur.execute(
            "SELECT CONVERT(nvarchar(20), value) FROM sys.extended_properties "
            "WHERE class=0 AND name=N'milktea_schema_version'"
        ).fetchval()
        check(version == "3.0", f"目标库版本为 {version}，需要 3.0")
        server = cur.execute("SELECT CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(50))").fetchval()
        print(f"数据库 {args.database}    SQL Server {server}    schema_version {version}")

        section("1. 数据集版本")
        table(cur, "SELECT dataset_version, period_start, period_end, row_count, sha256, "
                   "loaded_at, source_note FROM dbo.prediction_dataset ORDER BY loaded_at")

        section("2. 预测运行（含失败记录）")
        table(cur, "SELECT run_id, CONVERT(nvarchar(19), run_at, 120) AS run_at, target_date, "
                   "dataset_version, train_start, train_end, test_start, test_end, status, "
                   "model_name, error_message FROM dbo.prediction_run ORDER BY run_id")

        latest = cur.execute("SELECT dbo.fn_latest_valid_prediction(NULL)").fetchval()
        print(f"\n最新有效预测运行：{latest}")
        if latest is not None:
            section("3. 最新有效运行的次日预测")
            table(cur, "SELECT product_id, product_name, raw_predicted_qty, predicted_qty, "
                       "rounded_qty, mae, rmse, r2 FROM dbo.vw_prediction_result "
                       "WHERE run_id = ? ORDER BY product_id", (latest,))

            section("4. 补货建议（按原料汇总）")
            table(cur, "SELECT material_id, material_name, unit, material_demand, available_qty, "
                       "safety_stock, suggested_qty, product_ids FROM dbo.vw_replenishment_suggestion "
                       "WHERE run_id = ? ORDER BY material_id", (latest,))

            section("5. 商品×原料需求")
            table(cur, "SELECT product_id, product_name, material_id, material_name, unit, "
                       "predicted_qty, rounded_qty, recipe_qty, material_demand "
                       "FROM dbo.vw_prediction_material_demand WHERE run_id = ? "
                       "ORDER BY product_id, material_id", (latest,))

            section("6. 预测补货单")
            table(cur, "SELECT r.restock_id, r.restock_status, r.prediction_run_id, "
                       "r.supplier_name, r.employee_id, CONVERT(nvarchar(19), r.created_at, 120) "
                       "AS created_at, r.received_at, r.receipt_no, i.material_id, i.qty, "
                       "i.received_qty FROM dbo.inv_restock AS r "
                       "JOIN dbo.inv_restock_item AS i ON i.restock_id = r.restock_id "
                       "WHERE r.prediction_run_id = ? ORDER BY r.created_at, r.restock_id, i.material_id",
                  (latest,))

            section("7. 补货反馈（按商品×原料展开）")
            table(cur, "SELECT f.feedback_id, f.run_id, f.restock_id, f.material_id, "
                       "f.material_name, f.product_id, f.product_name, "
                       "f.material_suggested_qty, f.material_actual_qty, "
                       "f.material_stock_before, f.material_stock_after, f.status, "
                       "CONVERT(nvarchar(19), f.executed_at, 120) AS executed_at, f.message "
                       "FROM dbo.vw_restock_feedback_detail AS f "
                       "WHERE f.run_id = ? ORDER BY f.feedback_id, f.product_id", (latest,))


if __name__ == "__main__":
    main()
