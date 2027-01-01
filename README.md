# 数据库大作业

> **v3.0 预测与补货**已完成第十六、十七周：数据库内保存销量数据集版本、线性回归预测、测试指标、按商品×原料展开的需求、按原料汇总的补货建议，以及预测驱动的补货单和回执反馈。见[预测与补货设计](docs/10-数据库编程/预测与补货设计.md)、[第十六周结果](result/week16/README.md)、[第十七周结果](result/week17/README.md)。
>
> **v2.7 扩展**已实现店长维护配方与加料、库存员分批验收与取消补货单、顾客行级安全。见[操作与迁移](docs/10-数据库编程/扩展功能验收.md)和[隔离库验收记录](result/v2.7-扩展验收-20261228.md)。第三阶段提交基线仍为 v2.5。

> 一个真实经营场景贯穿 17 周的关系数据库项目。第三阶段 v2.5 已验收。第四阶段已完成[第十四周自然语言转 SQL 实验](result/week14/README.md)、[第十五周商品每日销量数据集](result/week15/README.md)、[第十六周线性回归预测](result/week16/README.md)与[第十七周预测驱动补货闭环](result/week17/README.md)。

[第四阶段复现](#stage4-replay) · [直接运行 v3.0](#v30-run) · [提交入口](#提交入口) · [课程总结](docs/11-课程总结/README.md) · [最新验收](result/week17/复验-20270101/README.md)

## 项目简介

- **场景**：奶茶店
- **一句话定位**：服务一家校园周边奶茶店，管理现制饮品的**到店点单**与**外卖平台订单**，并提供会员积分/优惠券/储值、原料级库存与加料定制。

## 阶段规划

> 共 17 周、四个阶段；阶段二跨 5 周，其余每阶段 4 周。

| 阶段 | 周次 | 主题 |
| --- | --- | --- |
| 第一阶段 v0.1 | 第 1—4 周 | 数据库初建与 CRUD（业务分析 → 数据字典 → 建库/CRUD → 查询/视图/约束/权限） |
| 第二阶段 v1.0 | 第 5—9 周 | ER 图与范式化 → Web 应用（v1.0） |
| 第三阶段 v2.0 | 第 10—13 周 | 存储过程 / 触发器 / 事务 |
| 第四阶段 v3.0 | 第 14—17 周 | 自然语言转 SQL / 预测 / 补货 |

> **版本口径**：第三阶段的任务版本是 v2.0；本仓库在 v2.0 上按结构增量一路升到 **v2.5**（v2.0→v2.1→v2.2→v2.3→v2.4→v2.5），提交形态为 v2.5，`/health` 报 `schema_version=2.5`、结构指纹 **281**；库内 **21 张表**（v1.0 的 17 张 + 耗用快照、账号表、审计表、用券事件表）。第三阶段后的 R07 兼容修复与 v2.7 扩展继续到 **v2.7**（22 张表、指纹 291）。第四阶段最终形态为 **v3.0**：在 v2.7 基础上新增 9 张预测与补货表，`inv_restock` 只增加一列 `prediction_run_id`；`/health` 报 `schema_version=3.0`、结构指纹 **412**、库内 **31 张表**。

## 目录结构

```
├── README.md                  # 项目范围、环境、整体链路与复现步骤
├── requirements.txt           # Web 应用依赖（Flask / pyodbc）+ 第十六周预测依赖（scikit-learn）
├── run.py                     # 第七至九周：应用启动入口
├── .env.example               # 环境变量示例（复制为 .env；.env 不入库）
├── docs/
│   ├── 01-业务流程与数据边界.md   # 第一周：角色、流程、进库/不进库清单
│   ├── 02-数据字典.md            # 第二周：关系模式、属性域、键、样例元组
│   ├── 03-阶段报告.md            # 阶段报告：设计思路、实验过程、总结
│   ├── 04-AI使用记录/            # AI 使用记录（按成员分子目录，如 Chen的ai使用记录/）
│   ├── 05-组内分工.md            # 成员分工与贡献
│   ├── 06-进度/                  # 按周记录任务流程与完成状态
│   ├── 07-ER模型/                # ER 图、映射清单及 v2.x 和 v3.0 增量图
│   ├── 08-规范化/                # 第六周：依赖与范式分析、重构方案
│   ├── 09-应用开发/              # 第七至九周：应用分层结构、运行与复现、操作手册、测试用例
│   ├── 10-数据库编程/            # 数据库编程、订单写权限、扩展与预测补货设计
│   └── 11-课程总结/              # 已收录 zeng、Yang、Chen 三人总结
├── app/                       # 第七至九周：Web 应用（分层）
│   ├── pages/                 #   页面层：蓝图/路由，只接参、校验、渲染
│   ├── services/              #   业务层：认证、权限矩阵、业务规则、事务边界
│   ├── csrf.py                #   安全：CSRF 同步令牌（POST 表单 + 请求头双通道）
│   ├── dao/                   #   数据访问层：连接/事务管理、参数化 SQL（唯一碰 SQL Server 的层）
│   ├── templates/             #   Jinja2 模板
│   └── static/                #   样式等静态资源
├── scripts/
│   ├── week3_review_b.sql     # 第三周③方向B复核：9条新增CHECK + unit 类型（DML 全部 ROLLBACK）
│   ├── week3_seed_check.sql   # 第三周④样例数据复核：17表行数/订单覆盖/快照一致性（只读）
│   ├── create_v01_copy.sql    # 由 v0.1 源库重建迁移副本（可重复执行，路径不写死）
│   ├── enable-mixed-auth.ps1  # 一次性开启 SQL Server 混合认证（使用受限登录时）
│   ├── dao_test.py            # ③ DAO 自检：37 项读写/回滚/幂等/约束分类（事务内回滚）
│   ├── dao_roles_test.py      # ③ DAO 角色自检：DB_AUTH=sql 下 7 条角色路径（含 role_app 两条）
│   ├── order_service_test.py  # ④ 订单业务层自检：29 项下单/支付/取消/退款/状态（事务回滚）
│   ├── order_pages_test.py    # ⑤ 订单页面自检：147 项（含 --sql-auth 受限登录轮）
│   ├── permission_matrix_test.py # ⑥ 权限矩阵：静态收口 4 项 + 行为收口 72 项（拒绝 48 / 放行 24）
│   ├── integration_test.py    # ⑦ 集成测试：132 条用例按 ID 逐条断言（A–J 十组）
│   ├── _csrf_client.py        # 测试侧：客户端自动补 CSRF 令牌（make_client / raw_client）
│   ├── create_test_db.sql     # ⑦ I 组并发沙箱 MilkTeaShop_test（COPY_ONLY 还原，源库只读）
│   ├── smoke_test.py          # ⑦的雏形：骨架用例 + 错误分类 + 真实启动，可写证据
│   ├── verify_db_logins.py    # ⑦的雏形：5 个业务登录（不含 login_app）的数据库级权限正/反例
│   ├── create_week10_acceptance_db.ps1 # 第十周：从种子建 v2.1 验收库
│   ├── week10_baseline_check.py        # 第十周①：基线核对
│   ├── week10_objects_test.sql         # 第十周④：四个对象正常/异常调用
│   ├── week10_app_test.py              # 第十周⑥：应用专项回归
│   ├── create_week11_acceptance_db.ps1 # 第十一周：从种子建 v2.3 验收库（可 -StopBeforeAudit）
│   ├── v2_migration_test.sql           # v2.0/v2.1 迁移框架回归
│   ├── v2_usage_test.py                # v2.1 耗用快照回归
│   ├── v2_app_user_test.py             # v2.2 账号表回归
│   ├── v2_5_integrity_test.sql / v2_5_app_test.py # v2.5 跨表规则、报表与报价
│   ├── coupon_pages_test.py / account_pages_test.py / account_db_check.py # v2.5 券、账户页与账号核对
│   ├── seed_app_users.py               # v2.2 演示账号导入
│   ├── week11_baseline_check.py        # 第十一周①：v2.2 基线与对象清单（只读）
│   ├── week11_trigger_test.sql         # 第十一周⑤：审计/完成触发器 18 组
│   ├── week11_window_test.sql          # 第十一周⑥：窗口查询 6 组（含并列跳号）
│   ├── week11_app_test.py              # 第十一周⑦：应用链路 + 触发器 + 窗口口径
│   ├── week12_transaction_test.sql     # 第十二周：递归 + 两事务提交/回滚/重复调用
│   ├── week12_app_test.py              # 第十二周：应用链条与事务边界
│   ├── week13_init.sql                 # 第十三周①：双会话基线与夹具（P=10、Q=8、2 单 2 补货单）
│   ├── week13_reset.sql / week13_cleanup.sql  # 第十三周：每轮重置与收尾清理
│   ├── week13_lock_wait_{A,B}.sql      # 第十三周②：同资源写入等待（含重复调用检查点）
│   ├── week13_dirty_read_{A,B}.sql     # 第十三周③：脏读 / 已提交读对照
│   ├── week13_repeatable_read_{A,B}.sql # 第十三周③：不可重复读 / 可重复读对照
│   ├── week13_deadlock_{A,B}.sql       # 第十三周④：交叉顺序死锁
│   ├── week13_ordered_{A,B}.sql        # 第十三周④：同序改进（走真实补货过程）
│   ├── week13_purchase_{A,B}.sql       # 第十三周⑤：并发购买（B 先建待支付单）
│   ├── week13_concurrency_test.py      # 第十三周②—⑤：双 ODBC 会话自动验收
│   ├── week14_prompt_run.py          # 第十四周：生成两轮提示与 SQL
│   ├── week14_check.py               # 固定批次 SQL 和对照查询回放
│   ├── week14_validate.py            # 离线核对归档
│   ├── week14_report.py              # 生成逐题对照及 HTML
│   ├── week14_precheck_page.py       # 生成 SQL 预检页
│   ├── week15_synth_data.sql          # 第十五周：合成日历、订单、明细与原料日库存
│   ├── week15_dataset.py              # 第十五周：独立建库、导出与核验
│   ├── import_prediction_dataset.py   # 第十六周：把第十五周 full.csv 导入数据库并校验
│   ├── train_predict.py               # 第十六周：读库训练线性回归、预测次日并写回
│   ├── prediction_restock_test.py     # 第十七周：预测补货闭环与失败回滚验收
│   ├── prediction_report.py           # 第十六/十七周：只读预测与补货反馈报表
│   └── create_v30_acceptance_db.ps1   # 第十七周：从空库建到 v3.0 并导入数据集
├── sql/
│   ├── README.md              # SQL 运行说明（建库链、迁移、验收命令）
│   ├── 00-create.sql          # 删库重建（先 DROP 后 CREATE），使脚本回到空库起点
│   ├── 01-schema.sql          # 建表（字段/非空/默认值）
│   ├── 02-seed.sql            # 样例数据
│   ├── 02-seed-v2-usage.sql   # v2.1：历史单耗用快照补齐
│   ├── account_read.sql       # v2.2：只读凭据查询过程
│   ├── coupon_grants.sql      # v2.5：券规则/发券授权
│   ├── constraint.sql         # 主码/候选码/外码/检查约束
│   ├── crud.sql               # 增删改查
│   ├── query.sql              # 多表连接查询
│   ├── view.sql               # 统计视图
│   ├── role.sql               # 角色与权限（v0.1）
│   ├── app_login.sql          # 第七至九周：v1.0 上的受限登录 + 顾客角色 + 授权补缺
│   ├── migration.sql          # 第六周：v0.1 → v1.0 结构迁移（副本上执行）
│   ├── procedure.sql          # 第十周：销售统计、库存调整两个过程
│   ├── function.sql           # 第十周：补货量、销售汇总、折扣三个函数
│   ├── trigger.sql            # 第十一周：库存审计、订单完成规则两个触发器
│   ├── window_query.sql       # 第十一周：排名 / 累计 / 3 日移动平均
│   ├── migration_v2_0.sql     # 第十周：v1.0 → v2.0（两过程三函数）
│   ├── migration_v2_1_usage.sql # 第十周：v2.0 → v2.1（耗用快照）
│   ├── migration_v2_2_app_user.sql # 第十周：v2.1 → v2.2（账号表与只读凭据过程）
│   ├── migration_v2_3_audit.sql # 第十一周：v2.2 → v2.3（审计表 + 触发器 + 窗口函数）
│   ├── recursive_query.sql    # 第十二周：分类层级递归查询
│   ├── order_transaction.sql  # 第十二周：订单完成事务过程
│   ├── restock_transaction.sql # 第十二周：模拟补货入库事务过程（内部按原料号排序）
│   ├── migration_v2_4_transactions.sql # 第十二周：v2.3 → v2.4（两个事务过程）
│   ├── migration_v2_5_integrity.sql    # v2.4 → v2.5：跨表规则、用券历史、报表与报价
│   ├── migration_v2_6_order_permissions.sql # v2.5 → v2.6：订单写权限收窄
│   ├── migration_v2_7_extensions.sql   # v2.6 → v2.7：配方维护、分批补货与行级安全
│   ├── prediction_v3.sql               # v3.0：预测/补货表、视图、过程与授权
│   ├── migration_v3_0_prediction.sql   # v2.7 → v3.0：调用 prediction_v3.sql 并更新版本
│   ├── regression.sql         # 第六周：迁移后回归测试
│   └── feature_dataset.sql    # 第十五周：按商品和日期汇总销量并补零
└── result/                    # 实际运行验证证据（sqlcmd 输出 / 自检输出 / 应用界面截图，索引见 result/README.md）
    ├── week14/                # 第十四周：问题、提示模板、模型原文、SQL、对照与截图
    ├── week15/                # 第十五周：合成源表、完整集、训练集、测试集及质检记录
    ├── week16/                # 第十六周：预测结果、测试指标、输入输出与运行记录
    └── week17/                # 第十七周：预测补货闭环、取消/分批/回滚/反馈证据
```

## 设计要点速览（第二阶段 v1.0）

> 本节由任务要求点名要写进 README 的五项缩到一页，详细论证在链接的文件里。数字均与 `result/` 里的证据一致。

| 项 | 结论 | 详见 |
| --- | --- | --- |
| **ER 模型** | 17 实体 / 20 条业务联系（覆盖 25 条外码）/ 4 处 M:N / 3 个弱实体 / 3 类审计流水；每条联系标两端 `min..max` 基数与「约束 / 代码 / 人工」三档实现方式 | `docs/07-ER模型/`（三人各一份 ER 图 + 映射清单 + v0.1 问题清单） |
| **函数依赖与范式** | 1NF、2NF 均 **17/17**；3NF/BCNF **16/17**。唯一严格违例：`shop_order` 的 `{item_subtotal, coupon_discount} → total_amount`（派生列经非主属性传递）；其余“冗余”全是写入时点快照或跨表聚合，不是表内 FD 违例 | `docs/08-规范化/依赖与范式分析.md` §1–§2 |
| **更新异常** | 三类各一例（均用 `02-seed.sql` 真实行）：插入——`item_subtotal=10, total_amount=999` 不报错；修改——`item_subtotal` 34→30 而 `total_amount` 仍 34；删除——删 `PENDING` 单会级联删明细，但 `reserved_qty` 不释放。另 1 处结构缺口 S1：`order_item_addon` 缺 `addon_price` 快照，历史加料金额会随现价漂移 | 同上 §2–§3 |
| **分解方案** | **0 拆 0 并（17 表全保留）**，判据 R1–R6：只有 FD 冗余才拆、快照不拆、1:1 不拆、拆分必须无损连接且依赖保持、能用约束消除异常就不拆。`shop_order` 保留 + 等式 CHECK P12（`total = subtotal − discount`）消除异常；另补 S1 快照列 | `docs/08-规范化/重构方案.md` §1.2–§5 |
| **迁移与回归** | 指纹 **219 → 236**（111 列 + 17 主码 + 3 UQ + 4 筛选唯一索引 + 25 外码 + 60 CHECK + 16 DEFAULT）；迁移 = **+1 列 + 15 CHECK + 1 筛选唯一索引**，只回填 3 行 `addon_price`、行数不变；`regression.sql` 六段核对全过，v0.1 源库保持 219 不动 | `sql/migration.sql`、`sql/regression.sql`、`result/第6周-*` |

应用侧（四层结构、两条调用链、三层权限矩阵、错误码表）见
[`docs/09-应用开发/结构与运行.md`](docs/09-应用开发/结构与运行.md)，逐角色操作步骤见
[`docs/09-应用开发/操作手册.md`](docs/09-应用开发/操作手册.md)。

## 环境与复现

复现第十四至十七周请直接跳到[第四阶段复现](#stage4-replay)。下方删库重建步骤只用于第一阶段。

- 数据库：Microsoft SQL Server（建议 2019+，可用 Express）
- 工具：SSMS 或 sqlcmd
- 脚本为 T-SQL（含 `GO`），不适用于 MySQL

复现步骤（从空库开始）：

**(1) 建库链：必备，按顺序执行（跳步会报错）**

```powershell
# 实例名按实际环境修改；这 6 步已由 ⑦ 的 REPRO-01 实测（在空实例上删库重建，6 步 exit=0，
# 结果：17 表 / 110 列 / 45 CHECK / 131 行，与 v0.1 基线一致）
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/00-create.sql        # 删库建库
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/01-schema.sql        # 17 张表（列/非空/默认值）
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/constraint.sql       # 主码/候选码/外码/CHECK
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/02-seed.sql          # 样例数据（17 表 131 行）
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/view.sql             # 4 个统计视图
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/role.sql             # v0.1 角色与权限
```

> 为什么顺序不能换：`constraint.sql` 依赖 `01-schema.sql` 的表，`02-seed.sql` 的数据要能过约束；
> `view.sql` 依赖三张表都已建好。`01-schema.sql` / `constraint.sql` / `02-seed.sql` / `role.sql` 开头均写死 `SET QUOTED_IDENTIFIER ON`
> （否则 sqlcmd 下带筛选唯一索引的三张表会报 Msg 1934，而 SSMS 默认 ON，很容易“在 SSMS 里能跑”但按 README 跑不过）。

**(2) 演示脚本：可选，建库链跑完后随时执行**

```powershell
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/crud.sql            # 增删改查（每个写操作 BEGIN TRAN…ROLLBACK，跑完不污染 seed）
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/query.sql           # 多表/统计查询（只读）
```

**(3) 第二阶段 v1.0 迁移复现（第六周）**：由 v0.1 源库重建副本 `MilkTeaShop_v01`，
再在副本上执行迁移与回归（**源库不动**，详见 `sql/README.md`）

```powershell
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i scripts/create_v01_copy.sql   # v0.1 → 副本
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/migration.sql            # 指纹 219 → 236
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/regression.sql           # 六段回归
```

> `scripts/create_v01_copy.sql` 用实例默认备份/数据目录，换机器不用改；副本已存在会先删除再重建。
> 若你手头已有 `MilkTeaShop_v01`（指纹 236），可跳过这一步直接启动应用。

### 第七至九周：Web 应用（v1.0）

应用连接 **`MilkTeaShop_v01`（v1.0，结构指纹 236）**；分层结构、调用链与权限矩阵见
[`docs/09-应用开发/结构与运行.md`](docs/09-应用开发/结构与运行.md)，逐角色操作步骤见
[`docs/09-应用开发/操作手册.md`](docs/09-应用开发/操作手册.md)。

```powershell
# 1) 可选：开启混合认证并使用受限 SQL 登录（DB_AUTH=trusted 时整步可跳过）
powershell -ExecutionPolicy Bypass -File scripts\enable-mixed-auth.ps1   # 需管理员
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/app_login.sql

# 2) 安装依赖并启动
python -m pip install -r requirements.txt
copy .env.example .env      # 按需修改 SECRET_KEY / DB_AUTH / DB_PWD_*
python run.py               # 默认 http://127.0.0.1:5000

# 3) 自检：应返回 fingerprint.total = 236、match = true
curl http://127.0.0.1:5000/health

# 4) 可复跑自检（写 result/ 证据；全部只读/可回滚，`--concurrency` 那步需先建沙箱库）
python scripts/smoke_test.py --write --real-server                      # 骨架 31 行用例 + 错误分类
python scripts/verify_db_logins.py --write                             # 受限登录 17 项（需 DB_AUTH=sql）
python scripts/dao_test.py                                             # DAO 37 项（事务内回滚）
python scripts/dao_roles_test.py                                       # DAO 角色路径 7/7（需 DB_AUTH=sql）
python scripts/order_service_test.py                                   # 订单业务层 29 项
python scripts/order_pages_test.py --write                             # 订单页面 147 项（另可加 --sql-auth）
python scripts/permission_matrix_test.py --write                       # 权限矩阵 静态 4 + 行为 72
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i scripts/create_test_db.sql   # ⑦ I 组并发沙箱（只需一次）
python scripts/integration_test.py --write --concurrency --real-server --repro   # 132 条用例
```

演示账号（clerk1 / customer1 / maker1 / stock1 / manager1）见结构文档 §7。

### 第十周 v2 对象与第十一周 v2.3 触发器

第十周在 v1.0 副本上部署两过程三函数（`sql/migration_v2_0.sql`）并继续 v2.1 耗用快照、
v2.2 账号表；第十一周在其上部署 v2.3 审计/触发器。一键建验收库（从种子建到 v2.3）：

```powershell
.\scripts\create_week11_acceptance_db.ps1 -Database MilkTeaShop_week11_acceptance
$env:DB_NAME = 'MilkTeaShop_week11_acceptance'
$env:DB_DRIVER = 'ODBC Driver 17 for SQL Server'   # 按本机已装驱动调整

# 第十一周测试（证据写入 result/）
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -d $env:DB_NAME -i scripts/week11_trigger_test.sql -o "result/第11周-⑤触发器测试.txt"
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -d $env:DB_NAME -i scripts/week11_window_test.sql  -o "result/第11周-⑥窗口查询验证.txt"
python scripts/week11_app_test.py --write
```

`/health` 应返回 `schema_version = 2.3`、`fingerprint.total = 271`、`match = true`。
库存审计写入 `inv_stock_audit`（与业务流水 `inv_stock_log` 分离）；订单完成只允许 `MAKING → COMPLETED`
且必须有 `SALE` 扣料证据，不会二次扣库。设计与规则见
[`docs/10-数据库编程/触发器与窗口查询设计.md`](docs/10-数据库编程/触发器与窗口查询设计.md)，
进度见 [`docs/06-进度/第十一周任务流程与状态.md`](docs/06-进度/第十一周任务流程与状态.md)。

> 本机若仍只有 Windows 认证（`LoginMode=1`），受限 SQL 登录分支无法复跑；请先以管理员运行
> `scripts/enable-mixed-auth.ps1` 并重启 SQL Server 服务，再执行 `--sql-auth` 轮。
> 触发器内 `THROW` 会使事务不可提交，应用会整体回滚；手工测试请按 `sql/README.md` 的说明为每个反例单独开事务。

### 第十二周递归查询与 v2.4 事务

从仓库根目录新建独立验收库，然后升级并运行专项脚本。

```powershell
.\scripts\create_week11_acceptance_db.ps1 -Database MilkTeaShop_week11_week12
$testDb = 'MilkTeaShop_week11_week12'
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -d $testDb -i sql/migration_v2_4_transactions.sql
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -W -d $testDb -i sql/recursive_query.sql
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -W -d $testDb -i scripts/week12_transaction_test.sql
```

将应用的 `DB_NAME` 指向 v2.4 库后，制作员完成订单和库管验收入库自动使用数据库过程。
健康检查应报告 v2.4、指纹 271 且匹配。回归步骤和事务职责见 [SQL 运行说明](sql/README.md)。

### v2.5 跨表规则、用券历史、报表与报价

在 v2.4 副本上从仓库根目录运行 `sql/migration_v2_5_integrity.sql`。健康检查应报告 v2.5、
结构指纹 281，且加料和用券触发器均启用。经理可从顶栏进入经营报表，店员和顾客可在点单页核算报价。
登录闲置 30 分钟会清除会话。登录限流按应用进程计数，持续 5 分钟的窗口内按来源地址及账号限制尝试次数。
多进程部署如需统一计数，应使用共享限流存储。

部署及验收命令见 [SQL 运行说明](sql/README.md)。

### 第十三周锁等待与隔离级别

在独立 v2.5 验收库中使用两个 SQL Server 会话。② 验证订单事务提交或回滚后补货如何继续，③ 对照脏读、锁式与版本化的已提交读、不可重复读和可重复读，
④ 用交叉顺序复现死锁并保存 `1205` 与受害方回滚证据、再按原料编号同序消除死锁，⑤ 则让两个会话在 P=10 时各购 P×6（B 先建自己的待支付单）：只有一单成单、P 最终为 4，另一单因库存不足停在 `PENDING`、未被标为完成；② 之后重复调用真实过程、⑤ 之后重放条件更新，均验证 `affected=0` 的幂等。
自动验收和手工分步命令见 [SQL 运行说明](sql/README.md#第十三周锁等待与隔离级别)，实测证据见 [结果索引](result/README.md#第十三周并发控制)。

<a id="stage4-replay"></a>

## 第四阶段复现

[自然语言转 SQL](#week14-replay) 和 [销量预测与补货](#week15-build) 可以独立复现。前者使用第十三周的 v2.5 数据快照，后者从 90 天合成数据开始。两条流程都无需运行第一阶段的删库脚本。只想查看结论，可直接看[展示材料与关键证据](result/week17/展示材料.md)。

| 目标 | 从哪里开始 | 核对结果 |
| --- | --- | --- |
| 只检查第十四周归档 | [离线核验](#week14-replay)，只需 Python | 两轮各 12 条 SQL，业务正确数 10 → 12 |
| 在 SQL Server 复跑两轮查询 | [配置环境](#stage4-env) → [数据库回放](#week14-db) | 同价订单反例中，第二轮柜台实收为 80 元 |
| 从头生成销量并完成补货 | [配置环境](#stage4-env) → [生成数据集](#week15-build) → [建库、训练与验收](#v30-run) | 450 个商品日，5 条预测，鲜奶建议补 9,850 毫升 |
| 用已归档的销量直接训练 | [第十六、十七周](#v30-run) | 训练脚本读取数据库，结果按运行号保存 |

<a id="stage4-env"></a>

**运行环境**　以下命令在项目根目录的 PowerShell 窗口执行。实测使用 Python 3.13、SQL Server Express、Windows 集成认证、`sqlcmd` 和 ODBC Driver 18。第十四周实库回放固定使用驱动 18，第十五至十七周也支持 17。使用其他实例时，请将下方及 v3.0 准备命令中的 `DB_SERVER` 设为同一实例。只做离线核验可跳过环境配置。

```powershell
$env:DB_SERVER = '.\SQLEXPRESS'
python -m pip install -r requirements.txt
```

**保留原始证据**　第十四周实库回放会更新 `result/week14` 中的执行记录与报告，第十五周导出会更新 `result/week15` 中的 CSV 与质检记录。要保留原件，请在项目副本中执行这两步。仅核验归档时可直接运行下面的只读命令。

<a id="week14-replay"></a>

### 第十四周　自然语言转 SQL

**离线核验**　[生成脚本](scripts/week14_prompt_run.py)把[六张表的结构与口径](result/week14/schema.md)及[同一组 12 题](result/week14/questions.txt)分别填入[初版](result/week14/v1/template.txt)和[优化版](result/week14/v2/template.txt)模板。每题的提示、模型原文和提取出的 SQL 保存在 [v1/raw](result/week14/v1/raw/) 和 [v2/raw](result/week14/v2/raw/)。以下命令只检查归档的一致性，不连接数据库或模型服务。

```powershell
python -B -X utf8 scripts/week14_validate.py
```

归档中 24 条均可执行，23 条与原样本匹配，22 条业务正确。首轮 Q11 混入无效订单，Q12 的原样本没有同价订单，补入反例才发现漏算。第二轮调整了有效订单筛选与按订单号去重的提示，两题均通过。详见[逐题对照](result/week14/comparison.md)和[独立参考 SQL](result/week14/reference.sql)。

<a id="week14-db"></a>

**数据库回放**　[回放脚本](scripts/week14_check.py)固定读取 `MilkTeaShop_week11_week13_chen`。已有该库时跳过建库，直接执行回放。脚本会检查 v2.5 版本、六表快照和对照结果。若不匹配，请改用独立实验实例，保留原库。

<details>
<summary>仅首次在没有该库的实例上执行　创建 v2.5 查询快照</summary>

需要建库和配置示例登录的权限。以下脚本先建到 v2.3，再依次升级到 v2.4、v2.5，最后装入第十三周的初始样例。初始化会重置指定测试编号的数据，只在新库执行。到这一步即可，无需运行并发或清理脚本。

```powershell
$sourceDb = 'MilkTeaShop_week11_week13_chen'
.\scripts\create_week11_acceptance_db.ps1 -Server $env:DB_SERVER -Database $sourceDb
if ($LASTEXITCODE -ne 0) { throw 'v2.3 建库失败' }
foreach ($script in @('sql/migration_v2_4_transactions.sql', 'sql/migration_v2_5_integrity.sql', 'scripts/week13_init.sql')) {
    sqlcmd -S $env:DB_SERVER -E -C -b -f 65001 -d $sourceDb -i $script
    if ($LASTEXITCODE -ne 0) { throw "执行失败 $script" }
}
```

</details>

用有源库读取权限、可在 `tempdb` 创建架构和用户并切换执行身份的实验账号运行。脚本逐题核对归档 SQL 的摘要和只读性，在临时副本中执行对照及两轮查询，并在反例测试后回滚。下列命令会重建[执行记录](result/week14/execution.json)、逐题报告及预检 HTML。

```powershell
python -B -X utf8 scripts/week14_check.py --server $env:DB_SERVER --batch
if ($LASTEXITCODE -ne 0) { throw 'SQL 回放失败，请检查源库版本和快照' }
python -B -X utf8 scripts/week14_validate.py
if ($LASTEXITCODE -ne 0) { throw '两轮结果校验失败' }
python -B -X utf8 scripts/week14_report.py
if ($LASTEXITCODE -ne 0) { throw '逐题对照生成失败' }
python -B -X utf8 scripts/week14_precheck_page.py
```

<details>
<summary>可选　重新调用 DeepSeek 生成两轮 SQL（会产生 API 费用）</summary>

先在本机配置 `DEEPSEEK_API_KEY` 或 Pi 的 DeepSeek 凭据。两轮使用相同问题、模式和模型参数，仅更换模板。脚本将脱敏模式、题目及提示发送到模型服务，每个输出目录必须是新目录。

```powershell
$out = Join-Path 'logs' ('week14_' + [guid]::NewGuid().ToString('N'))
python -B -X utf8 scripts/week14_prompt_run.py v1 --output "$out/v1"
if ($LASTEXITCODE -ne 0) { throw '首轮生成失败' }
python -B -X utf8 scripts/week14_prompt_run.py v2 --output "$out/v2"
```

检查 `$out/v1` 和 `$out/v2` 的原始回答与 SQL。重点看 Q11 是否先筛有效订单再汇总、Q12 是否按订单号去重。新生成的 SQL 可能不同，复核字段、连接键、日期、聚合和只读性后，在隔离数据副本上与参考结果比较。`--batch` 只执行仓库中已经审核的固定批次。详见[运行配置和分析](result/week14/README.md)。

</details>

<a id="week15-build"></a>

### 第十五周　生成销量数据集

**代码结构图 1　合成历史与导出**　[week15_dataset.py](scripts/week15_dataset.py) 负责建库、核对和导出。首次生成用同一种子执行两遍，第一遍回滚，第二遍结果一致后提交。已有表时只读取库内数据。

```mermaid
flowchart TD
    A["week15_dataset.py"] --> B{"库中已有表？"}
    B -->|否| C["build<br/>建表并载入基础数据"]
    C --> D["week15_synth_data.sql<br/>合成订单、明细和库存"]
    D --> E["audit<br/>feature_dataset.sql"]
    B -->|是| E
    E --> F["按商品日补零<br/>对账并按时间切分"]
    F --> G["full.csv<br/>450 行"]
    F --> H["train.csv 380 行<br/>test.csv 70 行"]
    F --> I["quality.txt<br/>质检记录"]
    E -->|--history| J["export_history<br/>六份历史明细"]
    classDef file fill:#e4f4ed,stroke:#398267,color:#103d32
    class G,H,I,J file
```

运行[合成脚本](scripts/week15_synth_data.sql)与[销量提取 SQL](sql/feature_dataset.sql)的统一入口如下。首次执行需建库权限，目标为独立库 `MilkTeaShop_week15_synthetic`。已有该库和 CSV 时，仅执行第二条 Python 命令即可只读核对。

```powershell
python -B -X utf8 scripts/week15_dataset.py --server $env:DB_SERVER --history
if ($LASTEXITCODE -ne 0) { throw '数据集生成失败' }
python -B -X utf8 scripts/week15_dataset.py --server $env:DB_SERVER --check
if ($LASTEXITCODE -ne 0) { throw '数据集核对失败' }
```

[完整集](result/week15/full.csv)覆盖 2026-09-15 至 12-13，5 款商品共 7,892 杯。仅统计已支付、制作中、已完成订单的明细杯数。前 76 天作[训练集](result/week15/train.csv)，后 14 天作[测试集](result/week15/test.csv)，同一天的商品不跨集合。应看到“三份 CSV 逐字节回读一致”。详见[字段与统计口径](result/week15/README.md)和[质检结果](result/week15/quality.txt)。

<a id="v30-run"></a>

### 第十六、十七周 v3.0 预测与补货

**使用已有的销量 CSV 时，直接从这里开始。** 无需执行第一阶段的删库脚本。若已有 v2.7 副本，请改用[升级和导入步骤](sql/README.md#第十六十七周-v30-预测与补货)。

准备 SQL Server 实验实例、`sqlcmd`、ODBC Driver 18 或 17、Python 3.12 或 3.13。在项目根目录执行 `python -m pip install -r requirements.txt`。新库脚本需要 Windows 集成认证及建库、配置示例登录的权限。它拒绝覆盖已有库，默认导入[第十五周的 450 行销量](result/week15/full.csv)。

**代码结构图 2　导入、训练与结果写回**　[导入脚本](scripts/import_prediction_dataset.py)读取 `full.csv` 并核对日历和商品。[训练脚本](scripts/train_predict.py)从数据库读取完整时间序列，按日期重新划分训练段和测试段。`train.csv`、`test.csv` 用于核对划分结果。

```mermaid
flowchart LR
    subgraph inputStage["① 导入销量"]
        direction TB
        A["full.csv<br/>450 个商品日"] --> B["read_csv<br/>校验商品和日历"]
        B --> C["prediction_dataset<br/>prediction_sales_daily"]
    end
    subgraph trainStage["② 分商品训练"]
        direction TB
        D["load_dataset<br/>读取销售历史"] --> E["run_model<br/>滞后及日期特征"]
        E --> F["evaluate<br/>训练 69 天<br/>测试 14 天"]
        F --> G["83 天重新拟合<br/>预测次日销量"]
    end
    subgraph outputStage["③ 写库与核对"]
        direction TB
        H["save_success<br/>写入预测与指标"] --> I["按原料汇总需求<br/>生成补货建议"]
        I --> J["verify_run<br/>核对后提交事务"]
        J --> K["write_outputs<br/>导出 CSV 和 JSON"]
    end
    inputStage --> trainStage --> outputStage
    classDef file fill:#e4f4ed,stroke:#398267,color:#103d32
    class A,C,G,K file
```

每个商品的前 7 天用于构造历史特征，评价时只用较早的 69 天拟合。`save_success` 调用 `usp_build_replenishment_suggestions` 汇总原料需求并生成建议。成功后用 `run_id` 关联 `prediction_run`、`prediction_result`、`prediction_metric` 和补货建议。查看[训练与测试明细](result/week16/README.md)、[补货事务实现](sql/prediction_v3.sql)及[收货反馈](result/week17/复验-20270101/db_state.txt)。

**每次演示或验收各执行一次以下准备命令**，两个流程使用不同的新库。仅安装驱动 17 时，将下方驱动名中的 18 改为 17。非默认实例请修改 `DB_SERVER`。

```powershell
$env:DB_SERVER = '.\SQLEXPRESS'
$env:DB_DRIVER = 'ODBC Driver 18 for SQL Server'
$env:DB_AUTH = 'trusted'
$env:USER_STORE = 'db'
$env:DB_NAME = 'MilkTeaShop_week11_v30_' + (Get-Date -Format 'yyyyMMdd_HHmmss_fff')
$outDir = Join-Path 'logs' $env:DB_NAME
.\scripts\create_v30_acceptance_db.ps1 -Server $env:DB_SERVER -Database $env:DB_NAME
if ($LASTEXITCODE -ne 0) { throw '建库失败' }
python -X utf8 scripts/train_predict.py --server $env:DB_SERVER --database $env:DB_NAME --out-dir $outDir
if ($LASTEXITCODE -ne 0) { throw '训练失败' }
```

训练应生成 5 条商品预测、23 条商品原料需求、7 条原料建议。鲜奶是唯一需补货的原料，应补 9,850 毫升。不传 `--out-dir` 时，训练脚本默认写入 `logs/predictions/<数据库名>_<运行号>/`，保留 `result/week16` 的历史证据。

**网页演示**　准备完成后在同一窗口执行 `python run.py`。检查 [健康页](http://127.0.0.1:5000/health) 的数据库名与 `$env:DB_NAME` 相同、`schema_version=3.0`、`fingerprint.total=412`、`match=true`。库存员登录后按[操作手册 §11](docs/09-应用开发/操作手册.md#11-v30-预测补货演示用)执行。切换库后须重启应用。

**自动验收**　另开 PowerShell 窗口，重新执行准备命令。确认库名与网页演示库不同后运行以下命令。脚本会生成和取消补货单、分批收货、检查回滚和重复提交，并保留业务记录。

```powershell
python -X utf8 scripts/prediction_restock_test.py
if ($LASTEXITCODE -ne 0) { throw '预测补货验收失败' }
python -X utf8 scripts/prediction_report.py --server $env:DB_SERVER --database $env:DB_NAME
```

验收通过时显示 `ALL PREDICTION RESTOCK TESTS PASSED`。本例收齐后，鲜奶可用量升至 12,300 毫升，恰好等于需求加安全库存。其余条件不变时，同库重训会得到七项零建议。再次演示正建议时请从新库开始。参见[最新验收记录](result/week17/复验-20270101/README.md)。

## 提交入口

作业按阶段统一提交。下表按周索引材料，第四阶段（第 14—17 周）已完成。

| 材料 | 文件 |
| --- | --- |
| README：范围、环境、链路、复现 | `README.md` |
| 第一周：角色、流程、数据边界 | `docs/01-业务流程与数据边界.md` |
| 第二周：关系模式、域、键、样例 | `docs/02-数据字典.md`、`sql/02-seed.sql` |
| 第三周：建库、CRUD | `sql/00-create.sql`、`sql/01-schema.sql`、`sql/crud.sql` |
| 第四周：查询、视图、约束、权限 | `sql/query.sql`、`sql/view.sql`、`sql/constraint.sql`、`sql/role.sql` |
| 第五周及后续增量 ER 模型 | [31 张表和 45 条外键的分域索引](docs/07-ER模型/README.md) · [业务映射](docs/07-ER模型/业务规则与映射清单.md) · [问题清单](docs/07-ER模型/v0.1-问题清单.md) |
| 第六周：范式化与迁移 / 回归 | `docs/08-规范化/`、`sql/migration.sql`、`sql/regression.sql` |
| 第七至九周：Web 应用（分层、登录、角色权限） | `app/`、`run.py`、`requirements.txt`、`scripts/`、`sql/app_login.sql`、`docs/09-应用开发/`（结构与运行、操作手册、测试用例） |
| 第十周：过程与函数 | `sql/procedure.sql`、`sql/function.sql`、`sql/migration_v2_0.sql`、`sql/migration_v2_1_usage.sql`、`sql/migration_v2_2_app_user.sql`、`sql/account_read.sql`、`sql/02-seed-v2-usage.sql`、`scripts/week10_*`、`scripts/create_week10_acceptance_db.ps1`、`docs/10-数据库编程/过程与函数设计.md`、`result/第10周-*` |
| 第十一周：触发器与窗口查询 | `sql/trigger.sql`、`sql/window_query.sql`、`sql/migration_v2_3_audit.sql`、`docs/10-数据库编程/触发器与窗口查询设计.md`、`scripts/week11_*`、`scripts/create_week11_acceptance_db.ps1`、`scripts/v2_*.py`、`scripts/v2_*.sql`、`result/第11周-*` |
| 第十二周：递归查询与业务事务 | `sql/recursive_query.sql`、`sql/order_transaction.sql`、`sql/restock_transaction.sql`、`sql/migration_v2_4_transactions.sql`、`scripts/week12_*`、`result/第12周-*` |
| 第十三周：并发控制（锁等待、隔离级别、死锁、并发业务） | `scripts/week13_*.sql`、`scripts/week13_concurrency_test.py`、`sql/README.md`（第十三周小节）、`result/第13周-*` |
| v2.5：跨表规则、用券历史、报表与报价 | `sql/migration_v2_5_integrity.sql`、`sql/coupon_grants.sql`、`scripts/v2_5_integrity_test.sql`、`scripts/v2_5_app_test.py`、`scripts/coupon_pages_test.py`、`scripts/account_pages_test.py`、`scripts/account_db_check.py`、`scripts/seed_app_users.py`、`docs/10-数据库编程/功能补全与重构设计.md`、`result/v2.5-独立重构验收.txt`、`result/v2-*.txt` |
| 第十四周：自然语言转 SQL | [任务流程](docs/06-进度/第十四周任务流程与状态.md) · [DeepSeek 在线 API 实验](result/week14/README.md) · [逐题结果](result/week14/comparison.md)（两轮均可执行 12/12，正确 10/12 → 12/12） |
| 第十五周：商品每日销量数据集 | [生成与验证](scripts/week15_dataset.py)、[合成 SQL](scripts/week15_synth_data.sql)、[提取 SQL](sql/feature_dataset.sql)、[数据与质检](result/week15/README.md)（已完成） |
| 第十六周：简单线性回归预测 | [数据导入](scripts/import_prediction_dataset.py)、[训练预测](scripts/train_predict.py)、[结果与指标](result/week16/README.md)、[v3.0 迁移](sql/migration_v3_0_prediction.sql)、[设计说明](docs/10-数据库编程/预测与补货设计.md) |
| 第十七周：预测驱动补货闭环 | [闭环验收](scripts/prediction_restock_test.py)、[回执与补货状态](result/week17/README.md)、[只读报表](scripts/prediction_report.py)、[v3.0 验收库脚本](scripts/create_v30_acceptance_db.ps1) |
| 进度记录（按周） | [周任务索引](docs/06-进度/README.md) |
| 结果目录（证据与截图） | `result/`（索引：`result/README.md`；界面截图 `result/fig/web-01 … web-15`） |
| 阶段报告 | [四阶段报告](docs/03-阶段报告.md) |
| AI 使用记录 | [三位成员的 AI 使用记录](docs/04-AI使用记录/README.md) |
| 组内分工表 | [分工与贡献](docs/05-组内分工.md) |
| 个人课程总结 | [zeng、Yang、Chen 三人总结](docs/11-课程总结/README.md) |
| 第四阶段流程回放 | [展示材料](result/week17/展示材料.md) · [复现步骤与代码结构图](#stage4-replay) |
| 提交前复验 | [2027-01-01 复验](result/week17/复验-20270101/README.md) |
