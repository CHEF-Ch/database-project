"""第十七周：预测驱动补货的数据库与页面闭环验收。

用法（先准备独立的 v3.0 库、导入数据集并成功运行一次 train_predict.py）：
    $env:DB_NAME = 'MilkTeaShop_week11_v30_test'
    $env:DB_AUTH = 'trusted'
    $env:USER_STORE = 'db'
    python -X utf8 scripts/prediction_restock_test.py

测试会真实写入专用的 v3.0 库：取消一张预测补货单、再生成一张、分批验收、
故意超收触发回滚并检查失败反馈、最后再次尝试重复生成。请勿对业务库运行。
"""
from __future__ import annotations

import json
import sys
from contextlib import closing
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_CEILING
from pathlib import Path
from unittest.mock import patch

import pyodbc

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _csrf_client import make_client  # noqa: E402
from app import create_app  # noqa: E402
from app.config import Config  # noqa: E402
from app.services import inventory_service  # noqa: E402


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print(f"PASS  {message}")


def direct_connect():
    driver = next(
        (d for d in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server")
         if d in pyodbc.drivers()),
        None,
    )
    check(driver, "需要 Microsoft ODBC Driver 17 或 18")
    return pyodbc.connect(
        f"DRIVER={{{driver}}};SERVER={Config.DB_SERVER};DATABASE={Config.DB_NAME};"
        "Trusted_Connection=yes;TrustServerCertificate=yes;",
        autocommit=True, timeout=10,
    )


def next_restock_id(cur):
    cur.execute(
        "SELECT ISNULL(MAX(TRY_CAST(SUBSTRING(restock_id, 2, 7) AS int)), 0) + 1 "
        "FROM dbo.inv_restock"
    )
    return f"R{int(cur.fetchval()):07d}"


def stock_map(cur):
    return {mid: stock for mid, stock in cur.execute(
        "SELECT material_id, stock_qty FROM dbo.item_material")}


def count_logs(cur, restock_id):
    return int(cur.execute(
        "SELECT COUNT(*) FROM dbo.inv_stock_log WHERE restock_id = ?", restock_id
    ).fetchval())


def feedback_count(cur, restock_id):
    return int(cur.execute(
        "SELECT COUNT(*) FROM dbo.restock_feedback WHERE restock_id = ?", restock_id
    ).fetchval())


def login_stock(client):
    response = client.post("/login", data={"username": "stock1", "password": "stock123"})
    check(response.status_code == 302, "库存员 stock1 登录成功")


def check_legacy_display(client):
    """用归档中的原始说明和失败详情检查兼容展示，不改动任何历史行。"""
    archived = json.loads((ROOT / "result/week16/run.json").read_text(encoding="utf-8-sig"))
    archived["run_at"] = datetime.fromisoformat(archived["run_at"])
    rows = (ROOT / "result/week17/db_state.txt").read_text(encoding="utf-8-sig").splitlines()
    detail = next(line.split(" | ")[-1] for line in rows if "SQLExecDirectW" in line and "51610" in line)
    failures = [{"status": "FAILED", "message": msg} for msg in (detail, "未知错误 SQLSTATE 12345")]
    with patch.object(inventory_service, "latest_prediction",
                      return_value={"run": archived, "results": [], "suggestions": []}), \
         patch.object(inventory_service, "latest_restock_feedback", return_value=failures):
        response = client.get("/inventory/predictions")
    html = response.get_data(as_text=True)
    check(response.status_code == 200 and "先按原料汇总" in html
          and archived["safety_stock_rule"] not in html, "旧运行页面使用实际汇总公式")
    check("已有有效补货单" in html and "补货操作未完成" in html
          and not any(token in html for token in ("ODBC", "SQLExecDirectW", "SQLSTATE", "51610")),
          "旧回执和未知失败信息均只显示业务提示")


def main():
    check(Config.DB_AUTH == "trusted", "本验收使用 Windows 集成认证")
    check(Config.DB_NAME.startswith(("MilkTeaShop_week11_v30", "MilkTeaShop_week30")),
          f"只接受 v3.0 专用验收库，当前 {Config.DB_NAME}")

    with closing(direct_connect()) as cn:
        cur = cn.cursor()
        version = cur.execute(
            "SELECT CONVERT(nvarchar(20), value) FROM sys.extended_properties "
            "WHERE class=0 AND name=N'milktea_schema_version'"
        ).fetchval()
        check(version == "3.0", f"数据库版本为 {version}")
        check(cur.execute("SELECT COUNT(*) FROM dbo.prediction_sales_daily").fetchval() == 450,
              "prediction_sales_daily 共 450 行")
        check(cur.execute("SELECT COUNT(*) FROM dbo.prediction_dataset").fetchval() >= 1,
              "prediction_dataset 已导入版本记录")

        run_id = cur.execute("SELECT dbo.fn_latest_valid_prediction(NULL)").fetchval()
        check(run_id is not None, "fn_latest_valid_prediction 能选中最新有效运行")
        run = cur.execute(
            "SELECT target_date, dataset_version, train_start, train_end, test_start, test_end "
            "FROM dbo.prediction_run WHERE run_id = ?", run_id
        ).fetchone()
        check(run is not None and run[0] == date(2026, 12, 14), f"最新有效运行 {run_id} 的目标日期为次日")
        check(not cur.execute(
            "SELECT 1 FROM dbo.inv_restock WHERE prediction_run_id = ? "
            "AND restock_status <> 'CANCELLED'", run_id
        ).fetchone(), "测试开始前该运行没有有效预测补货单（重复演示请另建独立种子库）")

        results = cur.execute(
            "SELECT COUNT(*) FROM dbo.prediction_result WHERE run_id = ?", run_id
        ).fetchval()
        metrics = cur.execute(
            "SELECT COUNT(*) FROM dbo.prediction_metric WHERE run_id = ?", run_id
        ).fetchval()
        demands = cur.execute(
            "SELECT product_id, material_id, material_demand "
            "FROM dbo.prediction_material_demand WHERE run_id = ?", run_id
        ).fetchall()
        suggestions = cur.execute(
            "SELECT material_id, material_demand, available_qty, safety_stock, suggested_qty "
            "FROM dbo.replenishment_suggestion WHERE run_id = ? ORDER BY material_id", run_id
        ).fetchall()
        check(results == 5 and metrics == 5, "5 个商品都有预测结果和测试指标")
        check(len(demands) == 23 and len(suggestions) == 7,
              "23 条商品×原料需求汇总为 7 条原料补货建议")
        aggregated = {}
        for _pid, mid, demand in demands:
            aggregated[mid] = aggregated.get(mid, Decimal("0")) + demand
        for mid, demand, available, safety, suggested in suggestions:
            check(aggregated[mid] == demand, f"{mid} 原料需求等于各商品需求之和")
            expected = max(Decimal("0"), (demand + safety - available).to_integral_value(
                rounding=ROUND_CEILING))
            check(suggested == expected, f"{mid} 建议量 = max(0, ceil(需求+安全-可用))")
        positive = {mid: qty for mid, _demand, _available, _safety, qty in suggestions if qty > 0}
        check(positive == {"M0000002": Decimal("9850.00")},
              "标准种子库仅鲜奶需补 9,850 毫升（收齐后重跑请使用新库）")

        stock_before = stock_map(cur)
        app = create_app()
        app.config["SERVER_NAME"] = "localhost"
        anon = make_client(app)
        health = anon.get("/health").get_json()
        check(health["database"] == Config.DB_NAME and health["schema_version"] == "3.0"
              and health["fingerprint"]["total"] == 412 and health["fingerprint"]["match"],
              "应用连接本轮验收库，结构指纹 412 匹配")
        check(anon.get("/inventory/predictions").status_code == 401,
              "未登录访问预测补货页返回 401")
        for role, username, password in (
            ("clerk", "clerk1", "clerk123"),
            ("customer", "customer1", "cust123"),
            ("maker", "maker1", "maker123"),
            ("manager", "manager1", "mgr123"),
        ):
            other = make_client(app)
            check(other.post("/login", data={"username": username, "password": password}).status_code == 302,
                  f"{role} 登录成功")
            check(other.get("/inventory/predictions").status_code == 403,
                  f"{role} 无预测补货权限")
        client = make_client(app)
        login_stock(client)
        for path in ("/inventory/", "/inventory/restocks"):
            nav = client.get(path)
            check(nav.status_code == 200 and 'href="/inventory/predictions"' in nav.get_data(as_text=True),
                  f"v3.0 库存员可从 {path} 进入预测补货")
        page = client.get("/inventory/predictions")
        text = page.get_data(as_text=True)
        check(page.status_code == 200 and f"运行 {run_id}" in text
              and "按最新有效预测生成补货单" in text, "库存员可打开预测补货页面")
        rule = cur.execute("SELECT safety_stock_rule FROM dbo.prediction_run WHERE run_id = ?",
                           run_id).fetchval()
        check("先按原料汇总" in rule and rule in text, "新运行规则与页面展示一致")
        check_legacy_display(client)

        first_id = next_restock_id(cur)
        response = client.post(
            "/inventory/predictions/restock",
            data={"supplier_name": "预测供应商A", "target_date": str(run[0])},
        )
        check(response.status_code == 302, "页面按预测生成第一张补货单")
        check(tuple(cur.execute(
            "SELECT prediction_run_id, restock_status FROM dbo.inv_restock WHERE restock_id = ?",
            first_id).fetchone()) == (run_id, "PENDING"),
            f"{first_id} 为待验收且保留预测运行编号")
        first_items = dict(cur.execute(
            "SELECT material_id, qty FROM dbo.inv_restock_item WHERE restock_id = ?",
            first_id).fetchall())
        check(first_items == positive, "补货明细只取 positive 建议，数量与建议表一致")
        check(stock_map(cur) == stock_before and count_logs(cur, first_id) == 0,
              "生成补货单不改库存、不写库存流水")
        pending_feedback = cur.execute(
            "SELECT COUNT(*) FROM dbo.restock_feedback WHERE restock_id = ? AND status = 'PENDING'",
            first_id).fetchval()
        check(pending_feedback == len(first_items), "生成补货单写入逐原料 PENDING 反馈")

        response = client.post(f"/inventory/restocks/{first_id}/cancel")
        check(response.status_code == 302, f"{first_id} 取消成功")
        check(cur.execute("SELECT restock_status FROM dbo.inv_restock WHERE restock_id = ?",
                          first_id).fetchval() == "CANCELLED",
              f"{first_id} 状态为已取消")
        check(cur.execute("SELECT COUNT(*) FROM dbo.restock_feedback WHERE restock_id = ? "
                          "AND status = 'CANCELLED'", first_id).fetchval() == 1,
              "取消补货单写入 CANCELLED 反馈")
        check(stock_map(cur) == stock_before, "取消不改库存")

        second_id = next_restock_id(cur)
        response = client.post(
            "/inventory/predictions/restock",
            data={"supplier_name": "预测供应商B", "target_date": str(run[0])},
        )
        check(response.status_code == 302, "同一预测运行在取消后可以重新生成补货单")
        check(cur.execute("SELECT restock_status FROM dbo.inv_restock WHERE restock_id = ?",
                          second_id).fetchval() == "PENDING",
              f"{second_id} 为待验收")

        item_mid, item_qty = cur.execute(
            "SELECT TOP (1) material_id, qty FROM dbo.inv_restock_item "
            "WHERE restock_id = ? ORDER BY material_id", second_id
        ).fetchone()
        half = (item_qty / 2).quantize(Decimal("0.01"))
        if half <= 0 or half >= item_qty:
            half = Decimal("0.01")
        remaining_before = item_qty - half
        check(remaining_before > 0, "存在可用于分批验收的剩余量")

        receive_url = f"/inventory/restocks/{second_id}/receive"
        response = client.post(receive_url, data={
            "receipt_no": "0", f"received_{item_mid}": str(half),
        })
        check(response.status_code == 302 and response.location.endswith("/inventory/restocks"),
              f"第一批通过页面 POST 验收 {half} 毫升，返回 302")
        check(tuple(cur.execute("SELECT restock_status, receipt_no FROM dbo.inv_restock "
                                "WHERE restock_id = ?", second_id).fetchone()) == ("PARTIAL", 1),
              "部分验收后状态 PARTIAL、批次号 1")
        check(cur.execute("SELECT received_qty FROM dbo.inv_restock_item "
                          "WHERE restock_id = ? AND material_id = ?",
                          second_id, item_mid).fetchval() == half,
              "第一批实收累计正确")
        check(stock_map(cur)[item_mid] == stock_before[item_mid] + half,
              "第一批入库后库存增加")
        check(count_logs(cur, second_id) == 1, "第一批写入一条 IN 流水")
        check(cur.execute("SELECT status FROM dbo.restock_feedback WHERE restock_id = ? "
                          "ORDER BY feedback_id DESC", second_id).fetchone()[0] == "PARTIAL",
              "第一批写入 PARTIAL 反馈")

        before_stock = stock_map(cur)[item_mid]
        before_logs = count_logs(cur, second_id)
        before_feedback = feedback_count(cur, second_id)
        too_much = remaining_before + Decimal("1.00")
        failed = False
        try:
            cur.execute(
                "EXEC dbo.usp_receive_restock ?, ?, ?, ?, ?", second_id, "E0000003",
                None, json.dumps({item_mid: str(too_much)}), 1,
            )
        except pyodbc.Error as exc:
            failed = "51503" in str(exc)
        check(failed, "直调验收过程提交超量数据触发 51503")
        check(stock_map(cur)[item_mid] == before_stock
              and cur.execute("SELECT received_qty FROM dbo.inv_restock_item "
                              "WHERE restock_id = ? AND material_id = ?",
                              second_id, item_mid).fetchval() == half,
              "超收失败后库存和已收数量不变")
        check(tuple(cur.execute("SELECT restock_status, receipt_no FROM dbo.inv_restock "
                                "WHERE restock_id = ?", second_id).fetchone()) == ("PARTIAL", 1),
              "超收失败后单据状态和批次号不变")
        check(count_logs(cur, second_id) == before_logs, "超收失败不写 IN 流水")
        check(feedback_count(cur, second_id) == before_feedback + 1,
              "回滚后独立追加一条失败反馈")
        latest_feedback = cur.execute(
            "SELECT status, message FROM dbo.restock_feedback WHERE restock_id = ? "
            "ORDER BY feedback_id DESC", second_id
        ).fetchone()
        check(latest_feedback[0] == "FAILED" and "超出未收数量" in latest_feedback[1],
              "失败反馈保存状态和原因")

        response = client.post(receive_url, data={
            "receipt_no": "1", f"received_{item_mid}": str(remaining_before),
        })
        check(response.status_code == 302 and response.location.endswith("/inventory/restocks"),
              f"第二批通过页面 POST 验收 {remaining_before} 毫升，返回 302")
        check(cur.execute("SELECT COUNT(*) FROM dbo.inv_restock WHERE restock_id = ? "
                          "AND received_at >= created_at", second_id).fetchval() == 1,
              "收齐时间不早于补货单创建时间")
        check(tuple(cur.execute("SELECT restock_status, receipt_no FROM dbo.inv_restock "
                                "WHERE restock_id = ?", second_id).fetchone()) == ("RECEIVED", 2),
              "全部入库后状态 RECEIVED、批次号 2")
        check(cur.execute("SELECT received_qty FROM dbo.inv_restock_item "
                          "WHERE restock_id = ? AND material_id = ?",
                          second_id, item_mid).fetchval() == item_qty,
              "全部入库后累计实收等于计划量")
        check(stock_map(cur)[item_mid] == stock_before[item_mid] + item_qty,
              "两批合计库存增量等于建议量")
        check(count_logs(cur, second_id) == 2, "两批验收共写两条 IN 流水")
        check(cur.execute("SELECT status FROM dbo.restock_feedback WHERE restock_id = ? "
                          "ORDER BY feedback_id DESC", second_id).fetchone()[0] == "RECEIVED",
              "全部入库写入 RECEIVED 反馈")

        restock_before = cur.execute("SELECT COUNT(*) FROM dbo.inv_restock").fetchval()
        feedback_before = cur.execute("SELECT COUNT(*) FROM dbo.restock_feedback").fetchval()
        response = client.post(
            "/inventory/predictions/restock",
            data={"supplier_name": "预测供应商C", "target_date": str(run[0])},
        )
        check(response.status_code == 409 and "已有有效补货单" in response.get_data(as_text=True),
              "同一运行已有有效补货单时页面返回 409")
        check(cur.execute("SELECT COUNT(*) FROM dbo.inv_restock").fetchval() == restock_before,
              "重复生成失败后没有新增补货单")
        check(cur.execute("SELECT COUNT(*) FROM dbo.restock_feedback").fetchval() == feedback_before + 1,
              "应用层回滚后独立追加失败反馈")
        msg = cur.execute("SELECT TOP 1 message FROM dbo.restock_feedback "
                          "WHERE run_id = ? AND status = 'FAILED' ORDER BY feedback_id DESC",
                          run_id).fetchval()
        check(msg == "该预测运行已有有效补货单，不能重复生成。", "失败回执只保存业务提示")
        for html in (response.get_data(as_text=True),
                     client.get("/inventory/predictions").get_data(as_text=True)):
            check(msg in html and not any(t in html for t in ("ODBC", "SQLSTATE", "SQLExecDirectW", "51610")),
                  "重复提交响应与刷新后的回执均不含驱动详情")

        # 失败运行、缺少结果的成功运行、错误目标日期的运行都不能被选中。
        run_values = cur.execute(
            "SELECT dataset_version, train_start, train_end, test_start, test_end, "
            "model_name, model_detail, safety_stock_rule FROM dbo.prediction_run WHERE run_id = ?",
            run_id,
        ).fetchone()
        fake_ids = []
        insert_sql = (
            "INSERT dbo.prediction_run (run_at, target_date, dataset_version, train_start, "
            "train_end, test_start, test_end, model_name, model_detail, safety_stock_rule, "
            "status, error_message) OUTPUT INSERTED.run_id VALUES (?,?,?,?,?,?,?,?,?,?,?,?)"
        )
        for target, status, error in (
            (run[0], "FAILED", "test failure"),
            (run[0], "SUCCESS", None),
            (run[0] + timedelta(days=1), "SUCCESS", None),
        ):
            cur.execute(insert_sql, datetime.now(), target, run_values[0],
                        run_values[1], run_values[2], run_values[3], run_values[4],
                        run_values[5], run_values[6], run_values[7], status, error)
            fake_ids.append(int(cur.fetchval()))
        check(cur.execute("SELECT dbo.fn_latest_valid_prediction(NULL)").fetchval() == run_id,
              "失败、缺结果、错误目标日期的运行均不覆盖最新有效运行")
        check(cur.execute("SELECT dbo.fn_latest_valid_prediction(?)", run[0]).fetchval() == run_id,
              "指定当前目标日期仍选中原有效运行")
        check(cur.execute("SELECT dbo.fn_latest_valid_prediction(?)",
                          run[0] + timedelta(days=1)).fetchval() is None,
              "错误目标日期查不到有效运行")
        for fake in fake_ids:
            cur.execute("DELETE dbo.prediction_run WHERE run_id = ?", fake)

        duplicate_suggestion = False
        try:
            cur.execute("EXEC dbo.usp_build_replenishment_suggestions ?", run_id)
        except pyodbc.Error as exc:
            duplicate_suggestion = "51602" in str(exc)
        check(duplicate_suggestion, "同一运行不能重复生成补货建议")

        wrong_target = False
        try:
            cur.execute(
                "EXEC dbo.usp_create_restock_from_prediction ?, ?, ?, ?, ?",
                next_restock_id(cur), "预测供应商D", "E0000003", datetime.now(),
                run[0] + timedelta(days=1),
            )
        except pyodbc.Error as exc:
            wrong_target = "51607" in str(exc)
        check(wrong_target, "错误目标日期无法生成预测补货单")

        print("\nALL PREDICTION RESTOCK TESTS PASSED")


if __name__ == "__main__":
    main()
