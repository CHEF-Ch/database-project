# v3.0 回归摘要（2026-12-31）

在独立库 `MilkTeaShop_week11_v30_regress_20261231` 上执行。该库由 `create_v30_acceptance_db.ps1` 从 v1.0 种子建到 v3.0（`-SkipDataset`，不导入预测数据），保留种子业务数据。SQL Server Express 16.0.1000.6、ODBC Driver 17、Python 3.12.5，实例为仅 Windows 认证（`windows_only=1`）。13 个脚本的完整原始输出见 [regression_logs.txt](regression_logs.txt)。

| 检查 | 命令 / 范围 | 结果 |
| --- | --- | --- |
| 骨架与错误分类 | `scripts/smoke_test.py` | `ALL CHECKS PASSED`，`fingerprint total=412 schema=3.0 match=True` |
| DAO | `scripts/dao_test.py` | 37/37 OK |
| 订单业务层 | `scripts/order_service_test.py` | 29/29 OK |
| 订单页面 | `scripts/order_pages_test.py` | 147/147 PASS（该脚本单独重跑；首次与其他脚本连续跑时出现一次 15 秒查询超时，单独重跑通过） |
| 权限矩阵 | `scripts/permission_matrix_test.py` | 静态 4 项 + 行为拒绝 48 / 放行 24，`ALL CHECKS PASSED` |
| 第十一周应用回归 | `scripts/week11_app_test.py` | 应用链路、审计触发器、完成规则与窗口口径全部通过 |
| 账户页面 | `scripts/account_pages_test.py` | 6/6 OK |
| 券/充值页面 | `scripts/coupon_pages_test.py` | 8/8 OK |
| 第十周应用回归 | `scripts/week10_app_test.py` | 报表权限、库存调整、折扣与锁券通过 |
| 数据库账号 | `scripts/v2_app_user_test.py` | 五角色绑定、错误密码、停用与离职通过 |
| 快照兼容 | `scripts/v2_usage_test.py` | 改配方后的支付、取消、完成与库存隔离通过 |
| 配方维护 | `scripts/recipe_maintenance_test.py` | 7/7 OK（外层事务回滚） |
| 集成测试 | `scripts/integration_test.py` | 132 项：PASS 121 / FAIL 0 / SKIP 10 / REF 1；`REPRO-02` 指纹 412、17 表 131 行 |
| 预测补货闭环 | `scripts/prediction_restock_test.py`（在 `…_v30_final_20261231`） | `ALL PREDICTION RESTOCK TESTS PASSED`，见 [closed_loop_test.txt](closed_loop_test.txt) |

## 未在本机重跑的部分

- `scripts/verify_db_logins.py`、`scripts/dao_roles_test.py`、`scripts/v2_5_app_test.py`、`scripts/week12_app_test.py`、`scripts/permission_matrix_test.py --sql-auth` 需要混合认证的真实 SQL 登录；本机 `SERVERPROPERTY('IsIntegratedSecurityOnly')=1`，无法连接 `login_*`，因此未计入本次 Windows 轮。
- `scripts/extensions_test.py` 是 v2.7 专用扩展验收（要求 `MilkTeaShop_week11_week13_extensions_<数字>` 库），未在 v3.0 回归库运行；v2.7 原有验收证据仍保留在 `result/v2.7-扩展验收-20261228.md`。
- `scripts/week11_trigger_test.sql` 的 `7b` 段依赖 v2.3 的旧权限模型（`login_app` 直接写库存），v2.6/v2.7 收窄权限后不再适用；`scripts/week11_window_test.sql` 的 v2.3 夹具也会被 v2.5 的 `trg_order_item_catalog_snapshot` 拒绝。二者是版本特定的历史脚本，本次未将其算作 v3.0 回归失败。v3.0 的补货/订单与窗口口径由 `prediction_restock_test.py`、`week11_app_test.py`、`order_pages_test.py`、`integration_test.py` 覆盖。
