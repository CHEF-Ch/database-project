# 第十七周　预测驱动的补货闭环

2026-12-31 在独立验收库 `MilkTeaShop_week11_v30_final_20261231` 完成。环境为 SQL Server Express 16.0.1000.6、ODBC Driver 17、Python 3.12.5；应用使用 Windows 集成认证（`DB_AUTH=trusted`）。同一库先导入第十五周数据集并运行第十六周训练，再执行第十七周闭环测试。

## 一、最新有效预测

`fn_latest_valid_prediction` 的选择条件：运行状态 `SUCCESS`、无错误、数据集版本存在且明细行数等于元数据行数、目标日期等于数据集末日的次日、全部在售商品都有预测结果与测试指标、每个配方原料都有商品需求与原料建议；满足条件时取 `run_id` 最大者。

本次选中运行 1：目标日 2026-12-14，数据集 `week15-20261214`，5 个商品预测如下（原始/非负/向上取整）：

| 商品 | 非负预测（杯） | 向上取整 | 对应鲜奶需求（毫升） |
| --- | ---: | ---: | ---: |
| P0000001 珍珠奶茶中杯 | 24.2194 | 25 | 3,750.00 |
| P0000002 珍珠奶茶大杯 | 15.8773 | 16 | 3,200.00 |
| P0000003 四季春茶中杯 | 10.6722 | 11 | 0 |
| P0000004 椰果奶茶中杯 | 14.0613 | 15 | 2,250.00 |
| P0000005 布丁奶茶中杯 | 13.3707 | 14 | 2,100.00 |

按原料汇总后，只有鲜奶需要补货：汇总需求 11,300 毫升，可用 2,450 毫升，安全库存 1,000 毫升，建议 9,850 毫升；其余原料建议为 0。建议由 `replenishment_suggestion.suggested_qty` 持久化计算列保证公式，商品需求明细保留在 `prediction_material_demand`。

验收库还保留了运行 5 的 `FAILED` 记录（目标日 2026-12-15，故意传错次日日期）；它不参与最新有效预测选择。

## 二、补货闭环执行过程

使用库存员 `stock1` 登录应用，在 `/inventory/predictions` 查看最新有效预测，表单只填写供应商，页面不提供计划量输入。

| 步骤 | 操作 | 数据库结果 |
| --- | --- | --- |
| 1 | 按运行 1 生成第一张预测补货单 | `R0000003`，`PENDING`，`prediction_run_id=1`，1 行明细 M0000002 建议 9,850.00；写 PENDING 反馈；库存不变、无 IN 流水 |
| 2 | 取消 `R0000003` | 状态 `CANCELLED`，写 CANCELLED 反馈，库存不变 |
| 3 | 同一运行重新生成 | `R0000004`，`PENDING`，明细 M0000002 9,850.00；允许，因为旧单已取消 |
| 4 | 第一批部分验收 | 实收 4,925.00；单据 `PARTIAL`、`receipt_no=1`；库存 2,600.00 → 7,525.00；写一条 IN 流水；写 PARTIAL 反馈 |
| 5 | 故意提交超收（剩余 4,925.00 加 1.00） | `usp_receive_restock` 报 51503；事务回滚，库存仍 7,525.00，累计实收仍 4,925.00，单据仍 `PARTIAL`、`receipt_no=1`，IN 流水不增加；回滚后独立写一条 FAILED 反馈 |
| 6 | 第二批剩余验收 | 实收 4,925.00；单据 `RECEIVED`、`receipt_no=2`；库存 7,525.00 → 12,450.00；写第二条 IN 流水；写 RECEIVED 反馈 |
| 7 | 再次尝试按运行 1 生成补货单 | 页面 409，提示“该预测运行已有有效补货单，不能重复生成”；不新增补货单；应用层回滚后独立追加 FAILED 反馈 |

累计实收 9,850.00 = 建议量，库存从 2,600.00 增至 12,450.00（增量 9,850.00），与两条 IN 流水合计一致。反馈按原料记录建议量、本批实收、库存前后值和状态；`vw_restock_feedback_detail` 再按商品展开，可看到鲜奶需求来自 P0000001、P0000002、P0000004、P0000005 四款商品。

## 三、验证证据

- [closed_loop_test.txt](closed_loop_test.txt)：`python scripts/prediction_restock_test.py` 的完整输出，包含页面权限、生成、取消、重新生成、分批、超收回滚、失败反馈、重复运行保护和预测筛选条件；末尾 `ALL PREDICTION RESTOCK TESTS PASSED`。
- [db_state.txt](db_state.txt)：只读报表输出，含数据集版本、成功/失败运行、预测结果、7 条原料建议、23 条商品×原料需求、`R0000003/R0000004` 及全部反馈。
- [regression_summary.md](regression_summary.md)：v3.0 隔离库上的既有功能回归摘要（Windows 集成认证轮）；[regression_logs.txt](regression_logs.txt) 为 13 个脚本的完整原始输出。
- [run.json](../week16/run.json) 与 `result/week16/*.csv`：被本次补货引用的运行 1 的预测与测试结果。

复现步骤：

```powershell
.\scripts\create_v30_acceptance_db.ps1 -Database MilkTeaShop_week11_v30_demo
python -X utf8 scripts\train_predict.py --database MilkTeaShop_week11_v30_demo
$env:DB_NAME = 'MilkTeaShop_week11_v30_demo'
$env:DB_AUTH = 'trusted'
$env:USER_STORE = 'db'
python -X utf8 scripts\prediction_restock_test.py
python -X utf8 scripts\prediction_report.py --database MilkTeaShop_week11_v30_demo
```

测试脚本会真实写入专用库并保留补货单、流水和反馈；它要求测试开始时最新有效运行还没有有效预测补货单。若在同一个库重跑，请先重新运行 `train_predict.py` 生成新的运行，或重建验收库。

## 四、遗留与限制

- 预测只覆盖标准配方，额外加料、损耗和供应商最小起订量不在建议量内；建议是原料级，不是按供应商打包的采购单。
- 预测不会自动定时运行；当前由 `train_predict.py` 手工执行，失败反馈和运行记录可追溯。
- 本机 SQL Server 当前仅 Windows 认证（`windows_only=1`），受限 SQL 登录轮未实跑；`prediction_v3.sql` 已把预测表、视图和过程的读取/执行权限授予库存员和店长角色，换到混合认证实例后可按操作手册复跑。
- 2026-12-14 到 2026-12-31 的预测日期已经过去（相对本机实际执行日）；本次是课程实验数据的回放验收，不代表当天真实销量。生产使用应在每日更新历史数据后运行次日预测。
