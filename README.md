# 数据库大作业

> **v3.0 预测与补货**已完成第十六、十七周：数据库内保存销量数据集版本、线性回归预测、测试指标、按商品×原料展开的需求、按原料汇总的补货建议，以及预测驱动的补货单和回执反馈。见[预测与补货设计](docs/10-数据库编程/预测与补货设计.md)、[第十六周结果](result/week16/README.md)、[第十七周结果](result/week17/README.md)。
>
> **v2.7 扩展**已实现店长维护配方与加料、库存员分批验收与取消补货单、顾客行级安全。见[操作与迁移](docs/10-数据库编程/扩展功能验收.md)和[隔离库验收记录](result/v2.7-扩展验收-20261228.md)。第三阶段提交基线仍为 v2.5。

> 一个真实经营场景贯穿 17 周的关系数据库项目。第三阶段 v2.5 已验收。第四阶段已完成[第十四周自然语言转 SQL 实验](result/week14/README.md)、[第十五周商品每日销量数据集](result/week15/README.md)、[第十六周线性回归预测](result/week16/README.md)与[第十七周预测驱动补货闭环](result/week17/README.md)。

[直接运行 v3.0](#v30-run) · [提交入口](#提交入口) · [课程总结](docs/11-课程总结/README.md) · [最新验收](result/week17/复验-20270101/README.md)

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

第十五周使用[独立实验库和专用复现命令](sql/README.md#第十五周销量数据集)，无需执行下方的删库重建步骤。第十六、十七周使用 [v3.0 专用验收库脚本](scripts/create_v30_acceptance_db.ps1)，它从空库建到 v3.0 并导入第十五周数据集，见下方 [v3.0 预测与补货](#v30-run)。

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

<a id="v30-run"></a>

### 第十六、十七周 v3.0 预测与补货

**从空环境演示 v3.0，直接从这里开始。** 无需执行第一阶段的删库脚本。若已有 v2.7 副本，请改用[升级和导入步骤](sql/README.md#第十六十七周-v30-预测与补货)。

准备 SQL Server 实验实例、`sqlcmd`、ODBC Driver 18 或 17、Python 3.12 或 3.13。在项目根目录执行 `python -m pip install -r requirements.txt`。新库脚本需要 Windows 集成认证及建库、配置示例登录的权限。它拒绝覆盖已有库，默认导入[第十五周的 450 行销量](result/week15/full.csv)。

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
| 提交前复验 | [2027-01-01 复验](result/week17/复验-20270101/README.md) |
