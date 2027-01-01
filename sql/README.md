# SQL 脚本说明

> 第一阶段从空库复现，`00-create.sql` 会删除同名数据库。[第十五周销量数据集](#第十五周销量数据集)使用独立库，请直接使用专用命令。
> 脚本用 T-SQL（含 `GO`），不适用于 MySQL。

| 文件 | 用途 | 可重跑？ |
| --- | --- | --- |
| `migration_v2_7_extensions.sql` | 在 v2.6 副本上部署分批补货与会员行级安全，先检查历史入库流水，见[部署与验证](../docs/10-数据库编程/扩展功能验收.md) | 是，v2.7 重跑保留实收数据 |
| `migration_v3_0_prediction.sql` | 在 v2.7 副本上升级到 v3.0：调用 `prediction_v3.sql`，建预测/补货表、视图、过程、授权并更新版本 | 是，v3.0 重跑保留预测、补货和反馈数据 |
| `prediction_v3.sql` | v3.0 预测与预测补货的表、函数、视图、过程、唯一索引和授权 | 是（`CREATE OR ALTER` / 条件建表） |
| `restock_v27.sql`、`member_security.sql` | v2.7 的补货过程、顾客访问策略与全局订单取号 | 由迁移入口统一调用 |
| `00-create.sql` | **删掉同名库再建**（先 `DROP` 后 `CREATE`），使整套脚本从一开始就是空库起点 | 是 |
| `01-schema.sql` | 建表（字段 + 非空 + 默认值） | **否**——要求空库；非空库会报"对象已存在" |
| `02-seed.sql` | 装载虚构样例数据 | **否**——重复插会撞主码 / 候选码 |
| `constraint.sql` | 主码 / 候选码 / 外码 / 检查约束（第 4 周从 `01-schema.sql` 抽出，`ALTER TABLE` 追加） | 否 |
| `view.sql` | 创建视图 | 是（`CREATE OR ALTER`） |
| `role.sql` | 创建角色与演示用户并授权 | 是（幂等） |
| `crud.sql` | 增删改查演示（写入后回滚） | 是 |
| `query.sql` | 多表连接 / 统计查询 | 是 |
| `migration.sql` | 第六周：v0.1 → v1.0 结构迁移（在副本 `MilkTeaShop_v01` 上执行，源库不动） | 否——对已迁移库重跑会报"对象已存在" |
| `regression.sql` | 第六周：迁移后回归（业务基准 / 口径 / 指纹 / 约束反例 / 角色权限） | 是 |
| `app_login.sql` | 第七至九周：在 **v1.0 副本**上建 5 个业务 SQL 登录 + `login_app` 写事务账户 + 新建 `role_customer`（可自助下单）与 `role_app` + 补齐授权缺口 + 统计视图授权 + **把 `role_cashier` 对 `shop_order` 的 UPDATE 收窄为 8 列**（退款列仅店长可写） | 是（幂等） |
| `procedure.sql` / `function.sql` | 第十周：两过程三函数（销售统计、库存调整、补货量、销售汇总、折扣） | 是（`CREATE OR ALTER`） |
| `migration_v2_3_audit.sql` | 第十一周：v2.2 → v2.3，建 `inv_stock_audit`、部署触发器与窗口函数、授权 | 是（幂等，需 v2.2） |
| `trigger.sql` | 第十一周：库存审计触发器 + 订单完成规则触发器 | 是（`CREATE OR ALTER`） |
| `window_query.sql` | 第十一周：三类窗口查询函数（排名 / 累计 / 3 日移动平均）+ 演示查询 | 是（`CREATE OR ALTER`） |
| `order_write.sql` | R07（v2.6）：订单写过程（下单 / 支付 / 取消 / 开始制作 / 退款） | 是（`CREATE OR ALTER`） |
| `migration_v2_6_order_permissions.sql` | R07（v2.6）：v2.5 → v2.6，引入订单写过程、撤销 role_app 订单直写、退款过程授 role_manager | 是（幂等，需 v2.5） |
| [feature_dataset.sql](feature_dataset.sql) | 第十五周：按日期和商品提取每日销量，保留无销量日 | 可在已装载的第十五周库中重复查询 |

> **`00-create.sql` 为什么必须先删再建**：`01-schema.sql`、`02-seed.sql`、`constraint.sql` **都只能在空库上跑**（表已存在会报错、数据重复会撞约束）。若 `00` 只在库不存在时创建，那么第二次复现就会失败——它必须**每次都把库恢复成空的**。这是"复现"与"重跑不报错"的区别。
> 阶段一（1—4 周）不涉及真实数据，删库重建没有损失；`DROP` 前会先 `SET SINGLE_USER WITH ROLLBACK IMMEDIATE` 断开占用连接。

## 第十五周销量数据集

在项目根目录使用 Windows 集成认证，默认连接 `.\SQLEXPRESS`。首次运行需有建库权限。无需运行 `00-create.sql`、原始种子脚本或 Web 应用迁移。

```powershell
python -X utf8 scripts/week15_dataset.py --history
python -X utf8 scripts/week15_dataset.py --check
```

[生成程序](../scripts/week15_dataset.py)在独立库 `MilkTeaShop_week15_synthetic` 为空时调用[合成脚本](../scripts/week15_synth_data.sql)，两轮结果一致才提交数据库事务。库中已有表时只查询和校验。第一条命令导出数据及源表，第二条命令只读比对数据库与三份 CSV。详见[数据说明与实测结果](../result/week15/README.md)。

## 第十六、十七周 v3.0 预测与补货

**全新验收库**　按[根目录 README](../README.md#v30-run)建库。脚本从种子数据升级到 v3.0，并默认导入第十五周销量。若指定了 `-SkipDataset`，后续再做预测时需单独导入。

**已有 v2.7 副本**　在独立且已备份的实验副本上暂停业务写入。迁移只建对象、初始化日历、授权和更新版本。第一次训练前必须将 [full.csv](../result/week15/full.csv) 导入数据库。以下命令在项目根目录运行，将示例库名替换为实际的 v2.7 副本名。请使用 `MilkTeaShop_week11_v30_` 前缀以兼容训练与闭环验收。只有 ODBC 17 的机器需修改驱动名。

```powershell
$env:DB_SERVER = '.\SQLEXPRESS'
$env:DB_NAME = 'MilkTeaShop_week11_v30_upgrade'
$env:DB_DRIVER = 'ODBC Driver 18 for SQL Server'
$env:DB_AUTH = 'trusted'
$env:USER_STORE = 'db'
$outDir = Join-Path 'logs' ($env:DB_NAME + '_' + (Get-Date -Format 'yyyyMMdd_HHmmss_fff'))
sqlcmd -S $env:DB_SERVER -E -C -b -f 65001 -d $env:DB_NAME -i sql/migration_v3_0_prediction.sql
if ($LASTEXITCODE -ne 0) { throw '迁移失败' }
python -X utf8 scripts/import_prediction_dataset.py --server $env:DB_SERVER --database $env:DB_NAME
if ($LASTEXITCODE -ne 0) { throw '导入失败' }
python -X utf8 scripts/train_predict.py --server $env:DB_SERVER --database $env:DB_NAME --out-dir $outDir
if ($LASTEXITCODE -ne 0) { throw '训练失败' }
python -X utf8 scripts/prediction_report.py --server $env:DB_SERVER --database $env:DB_NAME
```

迁移后结构指纹从 291 变为 **412**（31 张表）。应用重启后核对 `/health` 的库名、`schema_version=3.0` 和 `match=true`。若使用已有副本，实际建议会随配方、可用库存及安全库存改变。标准演示和自动验收应各用独立的新种子库，不能在已补货的库中靠重训恢复初值。详见[预测与补货设计](../docs/10-数据库编程/预测与补货设计.md)和[验收记录](../result/week17/复验-20270101/README.md)。

## 执行顺序（复现：空库起点）

```powershell
# ①—④ 建库→建表→约束→装载：每次复现都完整重跑
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/00-create.sql
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/01-schema.sql
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/constraint.sql
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/02-seed.sql
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/view.sql
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/role.sql
# 以下可重复执行验证：
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/crud.sql
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/query.sql
```

**复现验证 = 把上面整段从头再跑一次**（`00-create.sql` 会先删库，故无需手工清理），比对两次得到的表结构与数据是否一致。不要求"第二次也不报错地跳过建表"——要求"第二次得到同样的库"。

> `-f 65001` 指定 UTF-8 编码，避免中文乱码；实例名（`.\SQLEXPRESS`）按本机环境修改。

> **脚本自带上下文与 SET 选项，命令无需再加 `-d` 或 `-I`**：每个脚本都在开头自己 `USE [MilkTeaShop]`（各脚本是独立一次 sqlcmd 进程，上下文不继承），并显式 `SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;`。
> 后者不是可选项：`shop_order` / `member_member` / `member_balance_log` 三张表的候选码是**带筛选条件的唯一索引**（因为 `UNIQUE` 约束在 SQL Server 里只允许一个 NULL，与 `docs/02` §5.2"可空，多 NULL 不冲突"冲突），而 sqlcmd 默认 `QUOTED_IDENTIFIER = OFF`、SSMS 默认 `ON`——不写死就会"在 SSMS 里能跑、按上面的命令却报 `Msg 1934`"。
> 这一处与另外 4 处缺陷的排查经过见 `docs/06-进度/第三周任务流程与状态.md` §六。

## 阶段二迁移（第六周：v0.1 → v1.0）

迁移不在源库上做：先按上面的顺序从空库复现 v0.1，**备份为副本 `MilkTeaShop_v01`**，再在副本上跑迁移与回归。

```powershell
# 1) 从空库复现 v0.1（00→01→constraint→seed→view→role），再备份为副本 MilkTeaShop_v01
#    （SSMS「任务 → 备份」，或 BACKUP DATABASE [MilkTeaShop] TO DISK = '...bak' 后 RESTORE 为 MilkTeaShop_v01）
# 2) 在副本上迁移：
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/migration.sql -o result/第6周-④迁移结果-20261018.txt
# 3) 迁移后回归：
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/regression.sql -o result/第6周-⑤回归结果-20261018.txt
```

> `migration.sql` / `regression.sql` 各自开头 `USE [MilkTeaShop_v01]`，与 v0.1 的 8 个脚本（`USE [MilkTeaShop]`）分属两个库，互不影响。迁移把结构指纹从 **219 → 236**（+1 列 +15 CHECK +1 筛选唯一索引）。

## 第七至九周：应用库角色与登录

应用连 `MilkTeaShop_v01`（v1.0）。第 4 周的 `role.sql` 只作用于 v0.1（`USE [MilkTeaShop]`），
因此 v1.0 副本上的登录单独放在 `app_login.sql`；两者不互相覆盖。

```powershell
# 可选：开启混合认证（使用受限 SQL 登录时才需要；需管理员）
powershell -ExecutionPolicy Bypass -File scripts\enable-mixed-auth.ps1
# 建登录 / 顾客角色 / 补授权 / 店员 UPDATE 收窄（幂等，可重跑）
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -i sql/app_login.sql
```

对应关系：`login_clerk→role_cashier`、`login_customer→role_customer`（新建）、`login_maker→role_maker`、`login_stock→role_stock_keeper`、`login_manager→role_manager`。
示例密码只在脚本里作为演示值；真实环境请改密码并通过 `DB_PWD_LOGIN_*` 环境变量注入。

## 第十周 v2.1 验收库

从仓库根目录运行。该脚本只接受 `MilkTeaShop_week10_` 前缀的新库名，使用种子脚本构建，同步部署 v2.0、v2.1 和待支付示例单的耗用快照。需要本机 SQL Server 上的建库和样例角色配置权限，SQL 认证回归还需启用混合认证。

```powershell
.\scripts\create_week10_acceptance_db.ps1 -Database MilkTeaShop_week10_review
$env:DB_NAME = 'MilkTeaShop_week10_review'
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -d $env:DB_NAME -i scripts/week10_objects_test.sql
python scripts/v2_usage_test.py
python scripts/week10_app_test.py
python scripts/week10_app_test.py --sql-roles
python scripts/permission_matrix_test.py --sql-auth
python scripts/order_pages_test.py
python scripts/order_pages_test.py --sql-auth
```

部署选项、对象职责与历史待支付单的处理见 [功能补全与重构设计](../docs/10-数据库编程/功能补全与重构设计.md)。

更新已有的 v2.1 **副本**时，可重新运行 `sql/migration_v2_0.sql` 更新过程、函数和对象授权，版本仍为 2.1。两个迁移入口均拒绝默认原应用库。

## v2.2 数据库账号

在隔离的 v2.1 副本上执行。迁移创建账号表和只读凭据查询过程，并保留 v2.1 订单快照能力。

```powershell
$env:DB_NAME = 'MilkTeaShop_week10_review'
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -d $env:DB_NAME -i sql/migration_v2_2_app_user.sql
python scripts/seed_app_users.py
python scripts/v2_app_user_test.py
$env:USER_STORE = 'db'
python run.py
```

演示账号导入可选。脚本只复制现有密码哈希，保留已存在账号的密码、角色和停用状态；请用具备写账号表权限的管理连接执行。SQL 认证模式下，服务器使用已配置的 `login_manager` 调用凭据查询过程，普通业务角色无权查询账号表。用户停用后再次登录会被拒绝；已有会话的失效策略由 S02 处理。

## 第十一周 v2.3 审计触发器与窗口查询

在 v2.2 副本上执行 `sql/migration_v2_3_audit.sql`：新建 `inv_stock_audit`（审计与业务流水分离）、部署
`trg_item_material_audit` / `trg_shop_order_complete`、三个窗口查询函数，并授予 `role_app` / `role_stock_keeper`
写审计、`role_manager` / `role_stock_keeper` 读审计。版本标记 **2.3**，健康检查指纹 **271**。

```powershell
$env:DB_NAME = 'MilkTeaShop_week11_acceptance'
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -d $env:DB_NAME -i sql/migration_v2_3_audit.sql
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -d $env:DB_NAME -i scripts/week11_trigger_test.sql -o result/第11周-⑤触发器测试.txt
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -d $env:DB_NAME -i scripts/week11_window_test.sql  -o result/第11周-⑥窗口查询验证.txt
python scripts/week11_app_test.py --write
```

验收库可从种子一键建到 2.3：

```powershell
.\scripts\create_week11_acceptance_db.ps1 -Database MilkTeaShop_week11_acceptance
```

加 `-StopBeforeAudit` 只建到 v2.2，用于复跑 ① 基线核对（`scripts/week11_baseline_check.py`）。

> **手动 DML 的 SET 选项**：`inv_stock_audit` 含 `PERSISTED` 计算列 `change_qty`，`shop_order` 等表含筛选唯一索引。
> 用 sqlcmd 手工改这些表前先 `SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;`，否则报 Msg 1934。
> 应用经 ODBC 连接默认满足该选项；项目内 SQL 脚本已在开头写死。

> **触发器报错的事务行为**：触发器内 `THROW` 会把当前事务标记为不可提交（`XACT_STATE=-1`），由调用方整体回滚。
> 应用 `db_cursor(commit=True)` 会走回滚分支；测试脚本对每个预期失败用例单独开事务并在捕获后 `ROLLBACK`。

## 第十二周递归查询与业务事务

从仓库根目录用 sqlcmd 执行 `sql/migration_v2_4_transactions.sql`，目标为 v2.3 或 v2.4 副本。迁移在同一事务内安装两个过程、授权并写入版本标记，表结构指纹仍为 271。部署失败时 sqlcmd 中止并释放连接，重跑前检查版本和对象。恢复至 v2.3 使用升级前备份。

| 对象 | 输入与结果 | 写入职责 |
| --- | --- | --- |
| `recursive_query.sql` | `@requested` 填分类编号，返回节点、相对层级和路径；不存在编号返回空节点 | 只使用脚本自带分类样例，路径中的编号用于阻断环，递归上限为 100 |
| `usp_complete_order` | 订单号、可选完成时间，返回 `affected` 0 或 1 | 支付已按耗用快照扣料，完成过程写入状态和完成时间。v2.3 触发器验证时间、明细、金额和 SALE 扣料证据 |
| `usp_receive_restock` | 补货单号、验收员工、可选验收时间，返回 `affected` 0 或 1 | 先锁单据并校验待入库明细，再按原料号更新库存、写 IN 流水和审计，最后更新单据状态。相同单据重复验收返回 0 |

独立 SQL 调用由过程提交或回滚。过程临时关闭隐式事务模式以避免重复开启事务，返回后恢复调用方设置。Web 应用传入已有事务时，过程参与调用方事务，异常上抛，由应用整体回滚。两条业务过程分别授权 `role_app` 和 `role_stock_keeper`。旧数据库版本仍使用对应版本原有的写入路径。

`scripts/week12_transaction_test.sql` 在 `MilkTeaShop_week11_week12*` 独立库准备并清理固定夹具。P、Q 初始库存为 10、8，正常补 P 五件。回滚用例先将 Q 置于库存上限，使补货第二笔溢出，核对第一笔库存、流水与审计一起恢复。订单回滚用例在完成状态已写入后抛错，验证调用方回滚。

应用回归使用独立测试库。配置 `DB_NAME` 后运行 `python scripts/order_pages_test.py --sql-auth`。页面回归会写入并消耗种子订单，重复运行前应重新建库。

应用专项另设 `DB_AUTH=sql` 与 `DB_PWD_LOGIN_STOCK`、`DB_PWD_LOGIN_APP`、`DB_PWD_LOGIN_MANAGER`，再运行 `python scripts/week12_app_test.py`。支付反例在独立库临时清除最后一种原料的预占，验证较早原料的扣料、流水和审计回滚，随后恢复预占并取消测试单。

## v2.5 跨表规则和用券历史

在 v2.4 副本执行 `sql/migration_v2_5_integrity.sql`。迁移可重复运行，安装事务中检查已有加料配置、
部署五个触发器、建立用券事件表并授予经理只读权限。若已有品类与加料引用冲突，迁移会整体退出，需核对主数据后重跑。
迁移前备份可用于恢复 v2.4。

- 加料选项必须引用加料类型原料，存在选项时不得反向改为普通原料。新增订单行或更改商品、杯型时校验当前规格，新增加料引用须属于该商品。主数据后续变更保留历史行的杯型和加料快照。
- `mkt_coupon_order_event` 随原业务事务记录锁定、核销和归还。迁移只为仍能确认的订单关联记 `BASELINE`，其时间是迁移采集时间。丢失的旧关联保持未知。历史可按旧订单号查询，券再次用于其他订单时仍保留。
- 经理报表读取统计过程、三个窗口函数和临期视图。报价和下单共用商品、加料及券金额校验，报价连接按只读结束，正式提交重新计算并校验库存和券。

在独立库按序部署 v2.3、v2.4、v2.5。以下命令以仓库根目录为工作目录。

```powershell
.\scripts\create_week11_acceptance_db.ps1 -Database MilkTeaShop_week11_refactor
$env:DB_NAME = 'MilkTeaShop_week11_refactor'
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -d $env:DB_NAME -i sql/migration_v2_4_transactions.sql
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -d $env:DB_NAME -i sql/migration_v2_5_integrity.sql
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -d $env:DB_NAME -i scripts/v2_5_integrity_test.sql
python scripts/order_pages_test.py --sql-auth
python scripts/v2_5_app_test.py
```

应用专项使用种子账号和有效券，会提交测试订单及用券事件。进行全量复现时使用新建副本。

## 第十三周锁等待与隔离级别

从仓库根目录执行。库名需以 `MilkTeaShop_week11_week13_` 开头。使用新库名创建专用 v2.5 验收库，已有专用库可直接复用。验收使用 Windows 认证，需要能查看锁 DMV 并修改该专用数据库的 RCSI 设置。运行期间关闭连接到该库的其他窗口。

```powershell
$week13Db = 'MilkTeaShop_week11_week13_chen'
.\scripts\create_week11_acceptance_db.ps1 -Database $week13Db
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -d $week13Db -i sql/migration_v2_4_transactions.sql
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -d $week13Db -i sql/migration_v2_5_integrity.sql
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -d $week13Db -i scripts/week13_init.sql
python scripts/week13_concurrency_test.py --database $week13Db --write
# 驱动 17/18 均可（默认 18）；只装了 17 时加 --driver "ODBC Driver 17 for SQL Server"
# 只跑某几项时：--only locks,isolation,deadlock,purchase
```

自动验收执行与手工实验相同的 A/B SQL 段落。B 发起阻塞语句后，A 从 `sys.dm_exec_requests` 和 `sys.dm_tran_locks` 采集等待关系与库存锁，再释放事务；死锁轮由两个会话在同一库存键上交叉请求，捕获 1205 并核对受害方的自动回滚。每轮核对两个会话的事务计数和隔离级别。验收结束恢复专用库原有的 RCSI 设置，并重置 P=10、Q=8。

手工复现时，在 SSMS 打开 A、B 两个窗口并连接同一个专用库。执行开头的步骤、记录不同的 `@@SPID`，再逐段选中执行。每轮开始前，在两边无活动事务时执行 `scripts/week13_reset.sql`。

| 实验 | A / B 脚本 | 执行顺序 |
| --- | --- | --- |
| ② 锁等待 | `week13_lock_wait_A.sql` / `week13_lock_wait_B.sql` | A1、B1 → A2 → A3 暂停 → B2 等待 → A4 完成订单 → A5 选提交或回滚 → B2 返回后 B3 核对状态 → A6/B4 重复调用真实过程（`affected=0`，验证幂等）。重置后跑另一种结束方式。 |
| ③ 脏读对照 | `week13_dirty_read_A.sql` / `week13_dirty_read_B.sql` | B0 → A1 暂停 → B1、B2 或 B3 三选一 → B 返回或进入等待后执行 A2 回滚 → B 返回后执行 B4。RCSI 关闭时分别跑 B1、B2；开启时分别跑 B2、B3。 |
| ③ 不可重复读与可重复读 | `week13_repeatable_read_A.sql` / `week13_repeatable_read_B.sql` | A0、B1 → A1 选 RC 或 RR → B2。RC 轮等 B2 提交后执行 A2、A3；RR 轮确认 B2 等待后执行 A2、A3。两轮均在 B2 返回后执行 B3。基线使用 RCSI OFF。 |
| ④ 死锁 | `week13_deadlock_A.sql` / `week13_deadlock_B.sql` | A1 扣 P、B1 扣 Q → B2 请求 P 进入等待 → A2 请求 Q 形成环 → 一方收到 1205 且事务自动回滚，另一方语句继续 → 幸存方 A3/B3 回滚 → 双方回到 P=10、Q=8。 |
| ④ 同序改进 | `week13_ordered_A.sql` / `week13_ordered_B.sql` | B0 建含 P、Q 两项的补货单 → A1 扣 P → B1 调真实补货过程（内部按 `material_id` 升序，先在 P 等待）→ A2 扣 Q → A3 提交 → B1 继续完成 → B2 核对（P=10、Q=8、单据 RECEIVED、2 条 IN）→ B3 清理夹具。 |
| ⑤ 并发购买 | `week13_purchase_A.sql` / `week13_purchase_B.sql` | B0 建 B 自己的待支付单 `209912130012`（尚未预占）→ A1 预占 P×6 并建 A 的待支付单 → B1 购 P×6 被行锁挡住 → A2 支付扣料 → A3 提交或回滚 → B1 重新评估 → B2 核对。提交轮 A 提交后 P=4，B 库存不足返回 `reserved=0`/`moved=0`（没扣到料就不改状态）即支付失败、订单仍为 `PENDING`、无 `paid_at`/`pay_method` 与耗用/流水残留（未被标为完成），再执行 A4 重复支付（0 行受影响）；回滚轮 P 恢复 10 且订单、明细、流水全撤，B 的预占得以继续后再自行回滚，其订单仍为 `PENDING`。 |

等待期间可在持锁窗口查询 `sys.dm_exec_requests` 的 `session_id`、`blocking_session_id`、`wait_type`、`wait_resource`。在 `sys.dm_tran_locks` 按两个会话号和当前数据库过滤，记录 `resource_type`、`request_mode`、`request_status`。在两边确认 `@@TRANCOUNT=0` 后再重置。手工切换 RCSI 时，先关闭专用库的 A/B 连接，从 `master` 只修改专用库，复现后恢复原设置。

死锁轮被终止的一方由 SQL Server 选择（`Deadlock = 1205`，可能是 A 也可能是 B），引用时按证据文件里记录的受害方 SPID 说明，不要预先写死一方。`week13_ordered_B.sql`、`week13_purchase_A.sql`、`week13_purchase_B.sql` 自建的补货单与订单会由 `week13_reset.sql` 一并清理，不影响①基线的 2 单 2 补货单计数。

## v2.6 订单写权限收窄（R07）

R07 把订单五个执行入口（下单 / 支付 / 取消 / 状态流转中的「开始制作」/ 退款）改为存储过程，撤销 `role_app` 对订单路径的直接整表写，退款改由 `role_manager` 独立身份执行。**表结构不变**（v2.6 与 v2.5 结构指纹相同，只加过程 + 权限）。

在 v2.5 副本执行（仓库根目录）：

```powershell
$env:DB_NAME = 'MilkTeaShop_v26_verify'
sqlcmd -S '.\SQLEXPRESS' -E -C -b -f 65001 -d $env:DB_NAME -i sql/migration_v2_6_order_permissions.sql
```

- 迁移用 `:r` 引入 `sql/order_write.sql`（`usp_order_create / usp_order_pay / usp_order_cancel / usp_order_making / usp_order_refund`），撤销 `role_app` 对 `shop_order / order_item / order_item_addon / order_platform / order_material_usage / item_material / inv_stock_log / mkt_member_coupon` 的直写（8 项），`usp_order_refund` 仅授 `role_manager`；F02（券）/ F03（充值）写保留。
- 应用侧 `order_service` 在 `schema_version == '2.6'` 时走过程，`refund_order` 切 `db_cursor("manager")`；`/health` 新增 `order_objects` 探针（5 个过程均存在）。
- 权限正反例 16/16 见 `scripts/r07_permission_test.sql` 与 `result/v2-R07-权限正反例-20261220.txt`；设计见 `docs/10-数据库编程/订单写权限设计.md`。
- 已经部署 12 月 20 日版本的 v2.6 副本也要重跑上述迁移。它会更新缺快照保护，并仅向经理授予另外四个过程的 `VIEW DEFINITION`，让 SQL 登录的健康检查能看到全部五个订单过程。随后用 `sqlcmd -b` 运行 `scripts/r07_permission_test.sql`。独立种子库的异常回滚和完整回归步骤见 [12 月 23 日复核记录](../result/v2-R07-兼容性回归-20261223.md)。

> 迁移脚本含 `:ON ERROR EXIT` 与 `:r`，属 sqlcmd 指令，**不能用 SSMS 直接执行**（会报 Msg 102）；在 SSMS 中需改用 SQLCMD 模式，或直接跑 `sql/order_write.sql`（纯 T-SQL）再单独执行撤销/授权/版本语句。
