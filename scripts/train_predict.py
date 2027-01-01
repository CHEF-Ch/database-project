"""第十六周：从数据库读取商品日销量，按商品训练线性回归并写回次日预测。

用法（v3.0 隔离库，Windows 集成认证）：
    python -X utf8 scripts/train_predict.py --database MilkTeaShop_week11_v30_demo

流程：
  1. prediction_sales_daily / prediction_dataset 读取第 15 周数据集和版本；
  2. 按商品构造只使用预测日之前销量的特征（星期、周末/节假日、滞后、7 日均值）；
  3. 先按时间保留最后 14 天作为测试集评价，再用全部历史拟合最终模型；
  4. 预测次日，原始值、非负值、用于补货的向上取整值分别保留；
  5. 写入 prediction_run / prediction_result / prediction_metric，并调用数据库过程生成
     replenishment_suggestion。失败时回滚业务事务，另起事务写 FAILED 运行记录。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import defaultdict
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import sklearn
from sklearn.linear_model import LinearRegression

try:
    import pyodbc
except ImportError as exc:  # pragma: no cover - 环境缺依赖时给出可读提示
    raise SystemExit("需要 pyodbc：python -m pip install -r requirements.txt") from exc

ROOT = Path(__file__).resolve().parents[1]
FEATURE_NAMES = [
    "weekday_no", "is_weekend", "is_holiday", "is_workday",
    "lag_1", "lag_2", "lag_3", "rolling_7",
]
WARMUP_DAYS = 7
TEST_DAYS = 14
MODEL_NAME = "sklearn.linear_model.LinearRegression"
SAFETY_RULE = (
    "先按原料汇总各商品需求 Σ(向上取整预测杯数 × 单杯配方用量)，"
    "再计算建议量 = max(0, CEILING(汇总需求 + 安全库存 − 可用库存))。"
    "可用库存 = 现存量 − 预占量。"
)
PROTECTED = {"master", "model", "msdb", "tempdb", "MilkTeaShop", "MilkTeaShop_v01"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def connect(database, server):
    driver = next(
        (d for d in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server")
         if d in pyodbc.drivers()),
        None,
    )
    check(driver, "需要 Microsoft ODBC Driver 17 或 18")
    check(re.fullmatch(r"[\w.\\-]+", server), "请提供本机 SQL Server 实例名")
    check(database not in PROTECTED, "请选择独立的 v3.0 测试库")
    check(database.startswith(("MilkTeaShop_week11_v30", "MilkTeaShop_week16", "MilkTeaShop_v30")),
          "数据库名需以 MilkTeaShop_v30 或 MilkTeaShop_week11_v30 开头")
    return pyodbc.connect(
        f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};"
        "Trusted_Connection=yes;TrustServerCertificate=yes;",
        autocommit=False, timeout=10,
    )


def load_dataset(cur, version):
    if version is None:
        version = cur.execute(
            "SELECT TOP (1) dataset_version FROM dbo.prediction_dataset "
            "ORDER BY loaded_at DESC, dataset_version DESC"
        ).fetchval()
    check(version, "数据库没有预测数据集，请先运行 scripts/import_prediction_dataset.py")
    meta = cur.execute(
        "SELECT dataset_version, period_start, period_end, row_count, sha256, loaded_at "
        "FROM dbo.prediction_dataset WHERE dataset_version = ?", version
    ).fetchone()
    check(meta is not None, f"找不到数据集版本 {version}")
    version, period_start, period_end, row_count, sha512, loaded_at = meta
    rows = cur.execute(
        "SELECT product_id, sales_date, sales_qty, weekday_no, is_weekend, "
        "is_holiday, is_workday FROM dbo.prediction_sales_daily "
        "WHERE dataset_version = ? ORDER BY sales_date, product_id", version
    ).fetchall()
    check(len(rows) == int(row_count), "数据集行数与 prediction_dataset.row_count 不一致")
    days = (period_end - period_start).days + 1
    on_sale = sorted(r[0] for r in cur.execute(
        "SELECT product_id FROM dbo.item_product WHERE sale_status = 'ON_SALE'"))
    products = sorted({r[0] for r in rows})
    check(products == on_sale, f"数据集商品与在售商品不一致：{products} / {on_sale}")
    check(days == 90, f"数据集不是 90 天：{days}")
    by_product = defaultdict(list)
    for r in rows:
        by_product[r[0]].append({
            "product_id": r[0], "sales_date": r[1], "sales_qty": int(r[2]),
            "weekday_no": int(r[3]), "is_weekend": int(r[4]),
            "is_holiday": int(r[5]), "is_workday": int(r[6]),
        })
    for pid, items in by_product.items():
        check(len(items) == days, f"{pid} 行数不是 {days}")
        check([x["sales_date"] for x in items] ==
              [period_start + timedelta(days=i) for i in range(days)],
              f"{pid} 日期不连续")
        check(all(x["sales_qty"] >= 0 for x in items), f"{pid} 出现负销量")
    # 特征日历必须覆盖数据集每一天，且与数据集内的标记一致。
    cal = {d: (int(w), int(we), int(ho), int(wk)) for d, w, we, ho, wk in cur.execute(
        "SELECT cal_date, weekday_no, is_weekend, is_holiday, is_workday "
        "FROM dbo.prediction_calendar WHERE cal_date BETWEEN ? AND ?",
        period_start, period_end)}
    check(len(cal) == days, "prediction_calendar 不完整")
    for items in by_product.values():
        for x in items:
            check(cal[x["sales_date"]] ==
                  (x["weekday_no"], x["is_weekend"], x["is_holiday"], x["is_workday"]),
                  f"日期特征不一致 {x['sales_date']}")
    return {
        "version": version, "period_start": period_start, "period_end": period_end,
        "row_count": int(row_count), "sha256": sha512.strip(), "loaded_at": loaded_at,
        "rows": by_product,
    }


def target_calendar(cur, target_date):
    row = cur.execute(
        "SELECT weekday_no, is_weekend, is_holiday, is_workday "
        "FROM dbo.prediction_calendar WHERE cal_date = ?", target_date
    ).fetchone()
    check(row is not None, f"prediction_calendar 缺少目标日期 {target_date}")
    return {"weekday_no": int(row[0]), "is_weekend": int(row[1]),
            "is_holiday": int(row[2]), "is_workday": int(row[3])}


def feature_vector(day_row, by_date, day):
    def sales(offset):
        return float(by_date[day - timedelta(days=offset)]["sales_qty"])
    return [
        float(day_row["weekday_no"]), float(day_row["is_weekend"]),
        float(day_row["is_holiday"]), float(day_row["is_workday"]),
        sales(1), sales(2), sales(3),
        sum(sales(k) for k in range(1, 8)) / 7.0,
    ]


def build_product_features(rows, product_id, target_cal):
    by_date = {x["sales_date"]: x for x in rows[product_id]}
    dates = sorted(by_date)
    # 每个样本只使用目标日之前 7 天的销量；前 7 天只做暖机，不进入拟合。
    feature_rows = []
    for day in dates:
        if day - timedelta(days=WARMUP_DAYS) not in by_date:
            continue
        feature_rows.append((day, feature_vector(by_date[day], by_date, day),
                             float(by_date[day]["sales_qty"])))
    target_day = max(dates) + timedelta(days=1)
    check(all(target_day - timedelta(days=k) in by_date for k in range(1, 8)),
          f"{product_id} 目标日前 7 天历史不完整")
    target_x = feature_vector(target_cal, by_date, target_day)
    return feature_rows, target_x


def evaluate(X_train, y_train, X_test, y_test):
    model = LinearRegression().fit(X_train, y_train)
    raw = model.predict(X_test)
    pred = np.maximum(0.0, raw)
    mae = float(np.mean(np.abs(y_test - pred)))
    rmse = float(np.sqrt(np.mean((y_test - pred) ** 2)))
    sst = float(np.sum((y_test - np.mean(y_test)) ** 2))
    r2 = 1.0 - float(np.sum((y_test - pred) ** 2)) / sst if sst > 0 else None
    return model, raw, pred, mae, rmse, r2


def run_model(dataset, target_date, target_cal):
    period_start, period_end = dataset["period_start"], dataset["period_end"]
    feature_start = period_start + timedelta(days=WARMUP_DAYS)
    test_start = period_end - timedelta(days=TEST_DAYS - 1)
    train_end = test_start - timedelta(days=1)
    check(train_end >= feature_start, "训练窗口不足")
    results = {}
    test_rows = []
    for pid in sorted(dataset["rows"]):
        feature_rows, target_x = build_product_features(dataset["rows"], pid, target_cal)
        train = [r for r in feature_rows if r[0] <= train_end]
        test = [r for r in feature_rows if r[0] >= test_start]
        check(len(test) == TEST_DAYS, f"{pid} 测试行数不是 {TEST_DAYS}")
        check(all(r[0] <= train_end for r in train), f"{pid} 训练窗口混入未来数据")
        X_train = np.array([r[1] for r in train], dtype=float)
        y_train = np.array([r[2] for r in train], dtype=float)
        X_test = np.array([r[1] for r in test], dtype=float)
        y_test = np.array([r[2] for r in test], dtype=float)
        eval_model, raw_test, pred_test, mae, rmse, r2 = evaluate(
            X_train, y_train, X_test, y_test)
        final_model = LinearRegression().fit(
            np.array([r[1] for r in feature_rows], dtype=float),
            np.array([r[2] for r in feature_rows], dtype=float),
        )
        target_raw = float(final_model.predict(np.array([target_x], dtype=float))[0])
        target_pred = max(0.0, target_raw)
        results[pid] = {
            "train_rows": len(train), "test_rows": len(test),
            "mae": mae, "rmse": rmse, "r2": r2,
            "intercept": float(final_model.intercept_),
            "coefficients": [float(v) for v in final_model.coef_],
            "raw_predicted_qty": target_raw,
            "predicted_qty": target_pred,
            "rounded_qty": int(math.ceil(target_pred)),
        }
        for day, _, actual in test:
            index = [i for i, r in enumerate(test) if r[0] == day][0]
            test_rows.append({
                "product_id": pid, "sales_date": day, "actual_qty": int(actual),
                "raw_predicted_qty": float(raw_test[index]),
                "predicted_qty": float(pred_test[index]),
            })
    test_rows.sort(key=lambda r: (r["sales_date"], r["product_id"]))
    return {
        "feature_start": feature_start, "train_end": train_end,
        "test_start": test_start, "test_end": period_end,
        "products": results, "test_rows": test_rows,
    }


def write_failure(cur, meta, error):
    try:
        target = meta["target_date"]
        if target <= meta["test_end"]:
            target = meta["test_end"] + timedelta(days=1)
        cur.execute(
            "INSERT dbo.prediction_run (run_at, target_date, dataset_version, train_start, "
            "train_end, test_start, test_end, model_name, model_detail, safety_stock_rule, "
            "status, error_message) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            meta["run_at"], target, meta["dataset_version"],
            meta["train_start"], meta["train_end"], meta["test_start"], meta["test_end"],
            MODEL_NAME, meta["model_detail"], SAFETY_RULE, "FAILED", str(error)[:2000],
        )
        cur.connection.commit()
    except Exception as exc:  # 记录失败不能掩盖原始异常
        try:
            cur.connection.rollback()
        except Exception:
            pass
        print(f"WARN  失败运行记录未写入：{exc}")


def save_success(cur, meta, model_result):
    cur.execute(
        "INSERT dbo.prediction_run (run_at, target_date, dataset_version, train_start, "
        "train_end, test_start, test_end, model_name, model_detail, safety_stock_rule, "
        "status, error_message) OUTPUT INSERTED.run_id VALUES (?,?,?,?,?,?,?,?,?,?,?,NULL)",
        meta["run_at"], meta["target_date"], meta["dataset_version"],
        model_result["feature_start"], model_result["train_end"],
        model_result["test_start"], model_result["test_end"],
        MODEL_NAME, meta["model_detail"], SAFETY_RULE, "SUCCESS",
    )
    run_id = int(cur.fetchone()[0])
    cur.executemany(
        "INSERT dbo.prediction_result "
        "(run_id, product_id, target_date, raw_predicted_qty, predicted_qty) "
        "VALUES (?, ?, ?, ?, ?)",
        [(run_id, pid, meta["target_date"], round(r["raw_predicted_qty"], 4),
          round(r["predicted_qty"], 4)) for pid, r in model_result["products"].items()],
    )
    cur.executemany(
        "INSERT dbo.prediction_metric "
        "(run_id, product_id, train_rows, test_rows, mae, rmse, r2, intercept, coefficients) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(run_id, pid, r["train_rows"], r["test_rows"], round(r["mae"], 4),
          round(r["rmse"], 4), None if r["r2"] is None else round(r["r2"], 6),
          round(r["intercept"], 6), json.dumps([round(c, 6) for c in r["coefficients"]]))
         for pid, r in model_result["products"].items()],
    )
    cur.execute("EXEC dbo.usp_build_replenishment_suggestions ?", run_id)
    return run_id


def verify_run(cur, run_id, meta, model_result):
    run = cur.execute(
        "SELECT status, target_date, dataset_version, train_start, train_end, test_start, "
        "test_end FROM dbo.prediction_run WHERE run_id = ?", run_id
    ).fetchone()
    check(run is not None and run[0] == "SUCCESS", "运行记录未成功写入")
    check(str(run[1]) == str(meta["target_date"]) and run[2] == meta["dataset_version"],
          "运行日期或数据集版本不符")
    result_rows = cur.execute(
        "SELECT product_id, raw_predicted_qty, predicted_qty, rounded_qty "
        "FROM dbo.prediction_result WHERE run_id = ? ORDER BY product_id", run_id
    ).fetchall()
    check(len(result_rows) == len(model_result["products"]), "预测结果行数不符")
    for pid, raw, pred, rounded in result_rows:
        expected = model_result["products"][pid]
        check(abs(float(raw) - expected["raw_predicted_qty"]) < 1e-4, f"{pid} 原始值不符")
        check(abs(float(pred) - expected["predicted_qty"]) < 1e-4, f"{pid} 非负值不符")
        check(int(rounded) == expected["rounded_qty"], f"{pid} 向上取整值不符")
    metric_rows = cur.execute(
        "SELECT COUNT(*) FROM dbo.prediction_metric WHERE run_id = ?", run_id
    ).fetchval()
    check(int(metric_rows) == len(model_result["products"]), "测试指标行数不符")
    suggestions = cur.execute(
        "SELECT material_demand, available_qty, safety_stock, suggested_qty "
        "FROM dbo.replenishment_suggestion WHERE run_id = ?", run_id
    ).fetchall()
    check(len(suggestions) > 0, "没有生成补货建议")
    for demand, available, safety, suggested in suggestions:
        expected = max(0, math.ceil(float(demand) + float(safety) - float(available)))
        check(abs(float(suggested) - expected) < 1e-6, "补货建议公式不符")
    check(cur.execute("SELECT dbo.fn_latest_valid_prediction(?)", meta["target_date"]).fetchval()
          == run_id, "最新有效预测函数未选中本次运行")
    return True


def read_outputs(cur, run_id):
    materials = cur.execute(
        "SELECT s.run_id, r.target_date, s.material_id, m.name, m.unit, "
        "       s.material_demand, s.available_qty, s.safety_stock, s.suggested_qty "
        "FROM dbo.replenishment_suggestion AS s "
        "JOIN dbo.prediction_run AS r ON r.run_id = s.run_id "
        "JOIN dbo.item_material AS m ON m.material_id = s.material_id "
        "WHERE s.run_id = ? ORDER BY s.material_id", run_id
    ).fetchall()
    demands = cur.execute(
        "SELECT d.run_id, r.target_date, d.product_id, p.name, d.material_id, m.name, m.unit, "
        "       d.predicted_qty, pr.rounded_qty, rec.qty, d.material_demand "
        "FROM dbo.prediction_material_demand AS d "
        "JOIN dbo.prediction_run AS r ON r.run_id = d.run_id "
        "JOIN dbo.prediction_result AS pr ON pr.run_id = d.run_id AND pr.product_id = d.product_id "
        "JOIN dbo.item_product AS p ON p.product_id = d.product_id "
        "JOIN dbo.item_material AS m ON m.material_id = d.material_id "
        "JOIN dbo.item_recipe AS rec ON rec.product_id = d.product_id AND rec.material_id = d.material_id "
        "WHERE d.run_id = ? ORDER BY d.product_id, d.material_id", run_id
    ).fetchall()
    return materials, demands


def write_csv(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def write_outputs(out, run_id, meta, model_result, outputs, dataset):
    suggestions, demands = outputs
    out.mkdir(parents=True, exist_ok=True)
    write_csv(
        out / "test_predictions.csv",
        ["product_id", "sales_date", "actual_qty", "raw_predicted_qty", "predicted_qty"],
        [[r["product_id"], r["sales_date"], r["actual_qty"],
          f"{r['raw_predicted_qty']:.4f}", f"{r['predicted_qty']:.4f}"]
         for r in model_result["test_rows"]],
    )
    write_csv(
        out / "predictions.csv",
        ["target_date", "product_id", "raw_predicted_qty", "predicted_qty", "rounded_qty"],
        [[meta["target_date"], pid, f"{r['raw_predicted_qty']:.4f}",
          f"{r['predicted_qty']:.4f}", r["rounded_qty"]]
         for pid, r in model_result["products"].items()],
    )
    write_csv(
        out / "metrics.csv",
        ["product_id", "train_rows", "test_rows", "mae", "rmse", "r2", "intercept",
         "coefficients"],
        [[pid, r["train_rows"], r["test_rows"], f"{r['mae']:.4f}", f"{r['rmse']:.4f}",
          "" if r["r2"] is None else f"{r['r2']:.6f}", f"{r['intercept']:.6f}",
          json.dumps([round(c, 6) for c in r["coefficients"]], separators=(",", ":"))]
         for pid, r in model_result["products"].items()],
    )
    write_csv(
        out / "replenishment_suggestions.csv",
        ["run_id", "target_date", "material_id", "material_name", "unit",
         "material_demand", "available_qty", "safety_stock", "suggested_qty"],
        [list(row) for row in suggestions],
    )
    write_csv(
        out / "product_material_demand.csv",
        ["run_id", "target_date", "product_id", "product_name", "material_id", "material_name",
         "unit", "predicted_qty", "rounded_qty", "recipe_qty", "material_demand"],
        [list(row) for row in demands],
    )
    payload = {
        "run_id": run_id,
        "status": "SUCCESS",
        "run_at": meta["run_at"].isoformat(timespec="seconds"),
        "target_date": str(meta["target_date"]),
        "dataset_version": dataset["version"],
        "dataset_sha256": dataset["sha256"],
        "dataset_period": [str(dataset["period_start"]), str(dataset["period_end"])],
        "dataset_rows": dataset["row_count"],
        "train_start": str(model_result["feature_start"]),
        "train_end": str(model_result["train_end"]),
        "test_start": str(model_result["test_start"]),
        "test_end": str(model_result["test_end"]),
        "warmup_days": WARMUP_DAYS,
        "test_days": TEST_DAYS,
        "model_name": MODEL_NAME,
        "sklearn_version": sklearn.__version__,
        "features": FEATURE_NAMES,
        "safety_stock_rule": SAFETY_RULE,
        "prediction": {
            pid: {
                "raw_predicted_qty": r["raw_predicted_qty"],
                "predicted_qty": r["predicted_qty"],
                "rounded_qty": r["rounded_qty"],
                "mae": r["mae"], "rmse": r["rmse"], "r2": r["r2"],
                "train_rows": r["train_rows"], "test_rows": r["test_rows"],
            }
            for pid, r in model_result["products"].items()
        },
        "material_suggestion_rows": len(suggestions),
        "product_material_demand_rows": len(demands),
    }
    (out / "run.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    lines = [
        f"运行 {run_id}  SUCCESS  {meta['run_at']}",
        f"目标日期 {meta['target_date']}    数据集 {dataset['version']}    "
        f"SHA256 {dataset['sha256']}",
        f"训练 {model_result['feature_start']} 至 {model_result['train_end']} "
        f"({model_result['products'][next(iter(model_result['products']))]['train_rows']} 行/商品，"
        f"前 7 天暖机不计入拟合)    测试 {model_result['test_start']} 至 {model_result['test_end']} "
        f"({TEST_DAYS} 天/商品)",
        f"模型 {MODEL_NAME}    sklearn {sklearn.__version__}    特征 {', '.join(FEATURE_NAMES)}",
        "",
        "预测（原始值允许为负，predicted_qty 已截断为非负，rounded_qty 向上取整供补货）：",
    ]
    for pid, r in model_result["products"].items():
        r2_text = "NA" if r["r2"] is None else f"{r['r2']:.4f}"
        lines.append(
            f"  {pid}  raw={r['raw_predicted_qty']:.4f}  pred={r['predicted_qty']:.4f}  "
            f"rounded={r['rounded_qty']}  mae={r['mae']:.4f}  rmse={r['rmse']:.4f}  "
            f"r2={r2_text}"
        )
    lines.append("")
    lines.append("补货建议（按原料汇总，建议量由数据库计算列保证公式）：")
    for row in suggestions:
        lines.append(
            f"  {row[2]} {row[3]}({row[4]})  需求={row[5]}  可用={row[6]}  "
            f"安全={row[7]}  建议={row[8]}"
        )
    (out / "run.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", default=r".\SQLEXPRESS")
    parser.add_argument("--database", required=True)
    parser.add_argument("--dataset-version", default=None)
    parser.add_argument("--target-date", type=date.fromisoformat, default=None)
    parser.add_argument("--run-at", type=datetime.fromisoformat, default=None)
    parser.add_argument("--out-dir", type=Path, help="导出目录，默认在 logs/predictions 下按本次运行单独存放")
    args = parser.parse_args()

    with closing(connect(args.database, args.server)) as cn:
        cur = cn.cursor()
        version = cur.execute(
            "SELECT CONVERT(nvarchar(20), value) FROM sys.extended_properties "
            "WHERE class=0 AND name=N'milktea_schema_version'"
        ).fetchval()
        check(version == "3.0", f"目标库版本为 {version}，需要 3.0")
        dataset = load_dataset(cur, args.dataset_version)
        period_start, period_end = dataset["period_start"], dataset["period_end"]
        feature_start = period_start + timedelta(days=WARMUP_DAYS)
        test_start = period_end - timedelta(days=TEST_DAYS - 1)
        train_end = test_start - timedelta(days=1)
        target_date = args.target_date or (period_end + timedelta(days=1))
        run_at = args.run_at or datetime.now().replace(microsecond=0)
        meta = {
            "run_at": run_at, "target_date": target_date,
            "dataset_version": dataset["version"],
            "train_start": feature_start, "train_end": train_end,
            "test_start": test_start, "test_end": period_end,
            "model_detail": json.dumps({
                "features": FEATURE_NAMES, "warmup_days": WARMUP_DAYS,
                "test_days": TEST_DAYS, "clip_negative": True,
                "sklearn_version": sklearn.__version__,
            }, ensure_ascii=False),
        }
        committed = False
        try:
            check(target_date == period_end + timedelta(days=1),
                  f"只支持次日预测：数据集截止 {period_end}，目标应为 {period_end + timedelta(days=1)}")
            target_cal = target_calendar(cur, target_date)
            model_result = run_model(dataset, target_date, target_cal)
            run_id = save_success(cur, meta, model_result)
            verify_run(cur, run_id, meta, model_result)
            cn.commit()
            committed = True
        except Exception as exc:
            if not committed:
                try:
                    cn.rollback()
                except Exception:
                    pass
                write_failure(cur, meta, exc)
            raise
        # 提交后从数据库读回，确保文件与数据库一致；文件写入失败不再记作模型运行失败。
        outputs = read_outputs(cur, run_id)
        # 同一台机器上的不同验收库可能都从运行 1 开始。不要覆盖课程归档或前一次导出。
        out_dir = args.out_dir or (ROOT / "logs/predictions" / f"{args.database}_{run_id}")
        write_outputs(out_dir, run_id, meta, model_result, outputs, dataset)
        print(f"PASS  成功运行 {run_id} 写回 prediction_run / prediction_result / prediction_metric / replenishment_suggestion")
        print(f"PASS  目标日期 {target_date}  数据集 {dataset['version']}  "
              f"训练 {feature_start} 至 {train_end}  测试 {test_start} 至 {period_end}")
        for pid, r in model_result["products"].items():
            print(f"PASS  {pid}  预测 {r['predicted_qty']:.4f} 杯  "
                  f"向上取整 {r['rounded_qty']}  MAE {r['mae']:.4f}  RMSE {r['rmse']:.4f}")
        print(f"PASS  补货建议 {len(outputs[0])} 行，商品×原料需求 {len(outputs[1])} 行；输出目录 {out_dir}")


if __name__ == "__main__":
    main()
