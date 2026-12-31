# 第十六周　简单线性回归预测

2026-12-31 在独立验收库 `MilkTeaShop_week11_v30_final_20261231` 完成。环境为 SQL Server Express 16.0.1000.6、ODBC Driver 17、Python 3.12.5、scikit-learn 1.9.1。输入数据来自第十五周 `result/week15/full.csv`，先导入数据库，再由 `scripts/train_predict.py` 读库训练，不直接读取 CSV。

## 一、输入与数据集版本

`prediction_dataset` 记录版本 `week15-20261214`：2026-09-15 至 2026-12-13，5 个在售商品 × 90 天 = 450 行；`prediction_sales_daily` 保存每日销量与星期、周末、节假日、上班日特征。CSV 与数据库逐行一致，SHA-256 为：

`e45cc9c8dae96f167a527719187de3fed78c7a91957884af47e0c9ed7928da36`

数据检查：无重复商品日、无缺失、销量非负；每个商品 90 个连续日期；`prediction_calendar` 与数据集日期特征 450 行一致；在售商品清单与数据集商品一致。

## 二、特征、切分与模型

- 每个商品单独训练 `sklearn.linear_model.LinearRegression`，没有对商品做池化。
- 特征：`weekday_no`、`is_weekend`、`is_holiday`、`is_workday`、`lag_1`、`lag_2`、`lag_3`、`rolling_7`。所有滞后和滚动均值只使用目标日之前的销量。
- 前 7 天只用于构造滞后特征，不进入拟合；训练窗口为 2026-09-22 至 2026-11-29（69 行/商品），测试窗口为 2026-11-30 至 2026-12-13（14 行/商品）。同一天所有商品同属一个窗口，测试段不随机打乱。
- 评价模型只在训练窗口拟合，再在测试窗口预测；最终预测次日时改用全部 90 天历史（83 个可建模日期/商品）重新拟合。
- 原始值、非负值、向上取整值分别保存：`raw_predicted_qty` 可为负，`predicted_qty = max(0, raw)`，`rounded_qty = CEILING(predicted_qty)`。本次 5 个商品原始预测均为正，没有发生截断。

## 三、次日预测与测试结果

目标日期为 2026-12-14（数据集截止日 2026-12-13 的次日）。`prediction_run` 运行 1 为 `SUCCESS`，`prediction_metric` 保存逐商品指标，`prediction_result` 保存目标日预测。

| 商品编号 | 名称与规格 | 原始预测（杯） | 非负预测（杯） | 向上取整 | MAE | RMSE | R² |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| P0000001 | 珍珠奶茶中杯 | 24.2194 | 24.2194 | 25 | 5.5959 | 7.9300 | 0.2234 |
| P0000002 | 珍珠奶茶大杯 | 15.8773 | 15.8773 | 16 | 3.1464 | 3.9007 | 0.2324 |
| P0000003 | 四季春茶中杯 | 10.6722 | 10.6722 | 11 | 5.8271 | 8.0156 | -0.3189 |
| P0000004 | 椰果奶茶中杯 | 14.0613 | 14.0613 | 15 | 4.8690 | 6.0675 | -0.1623 |
| P0000005 | 布丁奶茶中杯 | 13.3707 | 13.3707 | 14 | 5.8436 | 6.3918 | 0.2737 |

测试段共 14 天，保留真实值、预测值和误差在 [test_predictions.csv](test_predictions.csv)。P0000003、P0000004 的 R² 为负，说明这 14 天线性模型不如直接用测试段均值；数据只有 90 天且为合成数据，结果保留不修饰。

## 四、补货建议（写入数据库）

预测结果先按配方展开为商品×原料需求（`prediction_material_demand`，23 行），再按原料汇总（`replenishment_suggestion`，7 行）。公式由数据库 `suggested_qty` 计算列保证：

`建议量 = max(0, CEILING(向上取整预测杯数 × 单杯配方用量 + 安全库存 − (当前库存 − 预占量)))`

| 原料 | 汇总需求 | 可用库存 | 安全库存 | 建议补货 |
| --- | ---: | ---: | ---: | ---: |
| M0000001 珍珠（克） | 1,390.00 | 4,470.00 | 2,000.00 | 0.00 |
| M0000002 鲜奶（毫升） | 11,300.00 | 2,450.00 | 1,000.00 | **9,850.00** |
| M0000003 茶叶（克） | 454.00 | 1,895.00 | 500.00 | 0.00 |
| M0000004 椰果（克） | 375.00 | 2,875.00 | 1,000.00 | 0.00 |
| M0000005 布丁（克） | 420.00 | 1,900.00 | 800.00 | 0.00 |
| M0000006 蔗糖（克） | 1,645.00 | 9,780.00 | 3,000.00 | 0.00 |
| M0000007 杯具（个） | 81.00 | 4,899.00 | 1,000.00 | 0.00 |

只按标准配方计算；额外加料、损耗、供应商最小起订量不在本公式内。安全库存和当前库存都按运行当时的数据库状态保存到建议行，后续库存改变不会回写旧建议。

## 五、失败运行与追溯

- 成功运行写成 `prediction_run.status='SUCCESS'`、`error_message=NULL`；结果、指标、原料需求、建议与运行在同一个事务内提交，提交后脚本读回结果核对行数、原始/非负/取整值、建议公式和 `fn_latest_valid_prediction` 选中结果。
- 另以目标日期 2026-12-15 故意执行一次 `train_predict.py --target-date 2026-12-15`，业务事务回滚，独立写入 `prediction_run` 运行 5：`status='FAILED'`，错误为“只支持次日预测：数据集截止 2026-12-13，目标应为 2026-12-14”。运行 1 仍是 `fn_latest_valid_prediction(NULL)` 选中结果；失败运行不产生结果、指标或建议。原始输出见 [failure_attempt.txt](failure_attempt.txt)。
- 验收库运行编号 2—4 是闭环测试脚本为验证“失败、缺结果、错误目标日期都不被选中”临时插入后删除的无效运行，因此编号有跳跃；数据库没有这些运行的残留记录。
- 只读核对输出见 [db_state.txt](../week17/db_state.txt) 的第 1—5 节。

## 六、交付文件与复现

| 文件 | 说明 |
| --- | --- |
| [train_predict.py](../../scripts/train_predict.py) | 读库、构造特征、训练/评价、预测次日、写回数据库并导出文件 |
| [import_prediction_dataset.py](../../scripts/import_prediction_dataset.py) | 将第十五周 `full.csv` 校验后导入 `prediction_dataset` / `prediction_sales_daily` |
| [migration_v3_0_prediction.sql](../../sql/migration_v3_0_prediction.sql)、[prediction_v3.sql](../../sql/prediction_v3.sql) | v2.7 → v3.0 的表、视图、过程、授权与版本 |
| [create_v30_acceptance_db.ps1](../../scripts/create_v30_acceptance_db.ps1) | 从空库建到 v3.0 并导入数据集 |
| [run.json](run.json)、[run.txt](run.txt) | 运行 1 的完整元数据与文本记录 |
| [predictions.csv](predictions.csv)、[metrics.csv](metrics.csv) | 次日预测与测试指标 |
| [test_predictions.csv](test_predictions.csv) | 测试段实际值与预测值 |
| [product_material_demand.csv](product_material_demand.csv)、[replenishment_suggestions.csv](replenishment_suggestions.csv) | 商品×原料需求与按原料补货建议 |
| [train_stdout.txt](train_stdout.txt) | 成功运行的原始命令输出 |
| [failure_attempt.txt](failure_attempt.txt) | 故意失败运行的原始输出（退出码 1） |

复现命令（Windows 集成认证）：

```powershell
.\scripts\create_v30_acceptance_db.ps1 -Database MilkTeaShop_week11_v30_demo
python -X utf8 scripts\train_predict.py --database MilkTeaShop_week11_v30_demo
```

`requirements.txt` 已加入 `scikit-learn>=1.5,<2.0`；本机为 1.9.1。脚本拒绝 `MilkTeaShop`、`MilkTeaShop_v01` 等业务库，只接受 `MilkTeaShop_v30` / `MilkTeaShop_week11_v30` / `MilkTeaShop_week16` 前缀的隔离库。

## 七、局限

- 模型是分商品线性回归，特征和样本量都很小；测试段 R² 有正有负，不能把预测当作确定的真实销量。
- 数据是第十五周合成的历史数据，不能代表真实门店经营；只做了按商品预测，没有做节假日日历外推或自动改参。
- 当前机 SQL Server 为仅 Windows 认证（`windows_only=1`），本轮预测脚本使用 Windows 集成认证；`train_predict.py` 不依赖 SQL 登录。
