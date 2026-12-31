# AI 使用与人工修改记录（按成员区分）

> 课程要求：允许用大模型，但须保留**提示词、候选答案、人工修改与验证证据**；AI 结果不能替代 SQL 测试、约束验证和答辩。
>
> 每位成员单独一个目录，避免记录混在一起、无法区分贡献。

| 成员 | 目录 |
| --- | --- |
| Chen | [`Chen的ai使用记录/`](Chen的ai使用记录/) |
| Yang | [`Yang的ai使用记录/`](Yang的ai使用记录/) |
| zeng | [`zeng的ai使用记录/`](zeng的ai使用记录/) |

## Chen 的应用交付与展示补记

[Chen 的记录](Chen的ai使用记录/README.md#chen-app)收录 v1.0 交付复测、输入边界检查、ER 展示稿、顾客账户和后续任务安排。

## 第十周

| 工具 | 使用范围 | 验证记录 |
| --- | --- | --- |
| Codex | 第十周 ②—⑦（Chen 执行，`bf9fa66`）：两过程三函数、v2.0/v2.1 迁移、对象测试、应用整合与回归；v2.2 账号与点单杯型归组（`9417766`） | 对象测试 PASS、页面 147/147 × 2；三代理复核后修迁移库守卫、原料编号截断、汇总容量等 3 个高优先级问题；详见 [Chen 的 AI 使用记录](Chen的ai使用记录/) |

## 第十一周

| 工具 | 使用范围 | 验证记录 |
| --- | --- | --- |
| Claude Code / Codex | 第十一周 ①—⑧ 触发器与窗口查询（zeng 主导）：审计触发器与完成规则、三类窗口函数、v2.3 迁移与三套测试 | 实跑 `result/第11周-⑤触发器测试.txt`（18 组）、`-⑥窗口查询验证.txt`（6 组）、`-⑦应用回归.txt`；详见 [zeng 的 AI 使用记录](zeng的ai使用记录/) |

Chen 在 `db12031` 中复核并修复订单完成校验、审计人员归属和窗口测试。见 [Chen 的复核记录](Chen的ai使用记录/README.md#chen-week11)。

## 第十二周

| 工具 | 使用范围 | 验证记录 |
| --- | --- | --- |
| Codex | 根据课程讲解编写分类递归 CTE、两个事务过程、v2.4 迁移、应用调用与验收脚本。沿用支付扣料职责、完成触发器与库存审计 | 在独立 SQL Server 库检查实际提交、失败回滚、重复调用和 SQL 登录应用回归；由 Chen 认领并提交（`11b4796`），证据 `result/第12周-递归与事务验收.txt` |

[Chen 的递归与事务记录](Chen的ai使用记录/README.md#chen-week12) · [第十二周实测](../../result/第12周-递归与事务验收.txt)

## v2.5 独立重构

Chen 在 Codex 辅助下完成跨表校验、用券历史、登录保护、经理报表和服务端报价（`c20e504`）。[方案与修订](Chen的ai使用记录/README.md#chen-v25) · [专项验收](../../result/v2.5-独立重构验收.txt)

## 第十三周（遗留改进，未升版本，仍为 v2.5）

| 工具 | 使用范围 | 验证记录 |
| --- | --- | --- |
| Codex（Chen 执行） | 第十三周②锁等待与③隔离级别：A/B 分步 SQL、ODBC 双会话验收与 DMV 等待断言 | 实跑 ② 两轮、③ 六轮通过；证据 `result/第13周-②锁等待-*.txt`、`-③隔离级别-*.txt`；详见 [Chen 的双会话记录](Chen的ai使用记录/README.md#chen-week13) |
| Claude Code | 第十三周① 双会话基线脚本、R02 耗用快照收尾、F02 券功能、F03 充值（Yang 主导，逐块停下确认口径，R07 顺延）；⑥ 第三阶段收口（从测试基线重放 ②③④⑤ + 阶段报告 / 结果索引 / README 汇总） | 基线脚本实跑 + `scripts/coupon_pages_test.py` 8/8 通过 + 权限矩阵静态收口通过；⑥ 重放 4 场景 12 轮 PASS（`result/第13周-⑥收口重放-20261203.txt`，历史件；现口径见 `-20261208.txt`）；详见 [Yang 的 AI 使用记录](Yang的ai使用记录/) 与 `result/` 证据 |
| Codex | 第十三周④ 死锁与同序改进、⑤ 并发业务回归（zeng 认领，提交 `ddf9756`）：A/B 分步 SQL、`week13_concurrency_test.py` 的 deadlock/ordered/purchase 场景与断言、夹具清理清单 | 两个独立 ODBC 会话实跑：捕获 `1205` 与受害方回滚、同序后仅普通等待；提交轮 P=4、回滚轮 P=10。证据 `result/第13周-④死锁-20261203.txt`、`result/第13周-⑤并发业务-20261203.txt`；详见 [zeng 的 AI 使用记录](zeng的ai使用记录/) |
| Claude Code（2026-12-07，Chen 执行） | 第十三周 ⑤ 失败订单检查点与 ② 重复调用检查点：B 先建待支付单 `209912130012`、B1 只有预占到料才改状态（返回 `moved`），断言 `moved=0`、`paid_at` 为空、仓内单据计数；② 新增 `A6_repeat`/`B4_repeat` 重复调用真实过程 | `week13_purchase_B.sql` 新增 B0 步与条件改状态、`week13_lock_wait_{A,B}.sql` 新增重复调用段、`week13_concurrency_test.py` 断言扩展；实跑 `MilkTeaShop_week11_week13_chen`，全量 `--write` 4 场景 12 轮 PASS，②③④⑤ 均有 12-07 原始日志（`result/第13周-②锁等待-20261207.txt` 等 4 份 12-07 日志、`-⑥收口重放-20261207.txt`）；详见 [Chen 的 AI 使用记录](Chen的ai使用记录/) |
| Claude Code（2026-12-08，Chen 执行） | 多代理复核后修复：收尾 RCSI/基线重置日志落盘、⑤ 耗用正向对照 `a_usages`、④ 锁快照非空前置断言；`week11_window_test.sql` 补窗口结果集 | 全量 `--write` 4 场景 12 轮 PASS，现口径 `result/第13周-*-20261208.txt`、`-⑥收口重放-20261208.txt`；窗口 6 组重跑含真实结果集（含并列跳号对照）（`result/第11周-⑥窗口查询验证.txt`）；详见 [Chen 的 AI 使用记录](Chen的ai使用记录/) |

## 第十五周

[Chen 工作区记录](Chen的ai使用记录/README.md#chen-week15)包含合成数据与查询的任务要求、生成方案、修订及[实测证据](../../result/week15/quality.txt)。

## 第十四周

[Chen 工作区记录](Chen的ai使用记录/README.md#chen-week14)包含 DeepSeek 在线 API 的发送范围、调用配置、模板修订与两轮实测。[实验材料](../../result/week14/README.md) · [逐题对照](../../result/week14/comparison.md)

## R07 订单写权限收窄（v2.6）

| 工具 | 使用范围 | 验证记录 |
| --- | --- | --- |
| Claude Code（Yang 执行，`b1e1822`） | 设计订单写过程 + 收窄 role_app：`docs/10-数据库编程/订单写权限设计.md`、`sql/order_write.sql`（5 过程）、`sql/migration_v2_6_order_permissions.sql`（撤销 role_app 订单直写 8 项、退款过程授 role_manager）、应用接线（order/order_service/connection/errors）、`scripts/r07_permission_test.sql` | 权限正反例 16/16 通过（`result/v2-R07-权限正反例-20261220.txt`）；详见 [Yang 的 AI 使用记录](Yang的ai使用记录/) |

## Chen 的 v2.6 回归与 v2.7 扩展

| 提交 | Codex 与 Pi 辅助内容 | 实测证据 |
| --- | --- | --- |
| 2026-12-23 · `f772503` | [R07 兼容性修复](Chen的ai使用记录/README.md#chen-v26)，补齐登录、报表和补货的版本判断，阻止缺耗用快照的订单流转 | [权限、回滚与回归](../../result/v2-R07-兼容性回归-20261223.md) |
| 2026-12-28 · `7508851` | [F01、F05、S03](Chen的ai使用记录/README.md#chen-v27)，配方与加料维护、分批补货、顾客行级安全 | [三项扩展验收](../../result/v2.7-扩展验收-20261228.md) |
| 2026-12-31 · 补证 | [Chen 的登录与限流复核](Chen的ai使用记录/README.md#chen-20261231)，区分历史输出和复跑结果 | [SQL 登录与进程限流](../../result/Chen-登录与限流复核-20261231.md) |

## 第十六、十七周（v3.0 预测与补货）

| 工具 | 使用范围 | 验证记录 |
| --- | --- | --- |
| DeepSeek Harness（2026-12-31，zeng 工作区） | 按第十六、十七周任务讲解设计 v3.0 预测/补货表与迁移，编写 `train_predict.py`、数据集导入、预测补货页与预测驱动补货过程，跑闭环与既有功能回归，整理 README/报告/分工/课程总结 | `MilkTeaShop_week11_v30_final_20261231`：运行 1 成功、运行 5 失败记录、鲜奶建议 9,850 毫升、R0000003 取消、R0000004 分两批入库、超收回滚后保留 FAILED 反馈、重复生成 409；`ALL PREDICTION RESTOCK TESTS PASSED`；详见 [zeng 的记录](zeng的ai使用记录/README.md#第十六十七周) 与 [第十七周结果](../../result/week17/README.md) |
