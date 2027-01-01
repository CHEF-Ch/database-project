# 奶茶店数据库 ER 图索引

v3.0 共 **31 张表、45 条外键**。下表按首次建表的版本归类，跨图出现的同名表只计一次。查看字段类型、约束与状态枚举时，可对照[数据字典](../02-数据字典.md)。

| 模型 | 新增表 | 新增外键 | 累计表数 | 图与实现 |
| --- | ---: | ---: | ---: | --- |
| v1.0 业务基础 | 17 | 25 | 17 | [可编辑源图](Chen/2.0/ER图2.0.mmd) · [分域拼图](Chen/2.0/ER图2.0-完整分域图.png) · [基础约束](../../sql/constraint.sql) |
| v2.1–v2.7 业务增量 | 5 | 4 | 22 | [耗用快照、审计、账号、会员会话与用券事件](2.x-业务增量ER.md) |
| v3.0 销量预测与补货 | 9 | 16 | 31 | [数据集、预测、原料建议与补货反馈](3.0-预测补货ER.md) · [建表与补货过程](../../sql/prediction_v3.sql) |

[Chen 的图稿 2.0](Chen/2.0/README.md)对应数据库 v1.0。v2.0、v2.4、v2.6 只增加或调整程序对象与权限。v2.7 的分批验收和 v3.0 的预测关联沿用原来的补货单和明细表，更新后的字段见[补货与验收图](3.0-预测补货ER.md#receipts)。

## 按业务查表

| 业务与图示 | 表名 |
| --- | --- |
| [商品、原料与配方](Chen/2.0/订单与商品原料.png) | `item_product`、`item_material`、`item_recipe`、`item_addon_option` |
| [订单与平台](Chen/2.0/订单结构与平台信息.png) | `shop_order`、`order_item`、`order_item_addon`、`order_platform` |
| [库存与经办人](Chen/2.0/库存与经办关系.png) | `inv_stock_log`、`inv_restock`、`inv_restock_item`、`staff_employee` |
| [会员、流水与优惠券](Chen/2.0/会员优惠券与流水.png) | `member_member`、`member_point_log`、`member_balance_log`、`mkt_coupon_rule`、`mkt_member_coupon` |
| [下单耗用与库存审计](2.x-业务增量ER.md#usage) | `order_material_usage`、`inv_stock_audit` |
| [登录与会员访问范围](2.x-业务增量ER.md#accounts) | `app_user`、`member_scope` |
| [用券历史](2.x-业务增量ER.md#coupons) | `mkt_coupon_order_event` |
| [数据集与运行](3.0-预测补货ER.md#dataset) | `prediction_dataset`、`prediction_calendar`、`prediction_sales_daily`、`prediction_run` |
| [预测结果与原料建议](3.0-预测补货ER.md#demand) | `prediction_result`、`prediction_metric`、`prediction_material_demand`、`replenishment_suggestion` |
| [补货与验收](3.0-预测补货ER.md#receipts) | `restock_feedback` |

## 图例

- **PK** 表示主键，**FK** 表示数据库外键，**UK** 表示唯一键。同表多个 PK 列共同构成一个主键。复合外键按一个约束计数。
- **实线**连接数据库外键两端。**虚线**表示按编号、日期等匹配的业务关系，由程序、触发器或查询处理，不计入外键数量。
- 线端的两条短线表示恰好一条，圆圈加短线表示零或一条，圆圈加三叉表示零到多条。例如，一张手工补货单可以没有预测运行，一次预测运行则可以保留多张已取消的补货单。
- 基数以数据库允许的记录数为准。外键能验证明细所引用的单据存在。下单时至少有一条明细等业务要求由相应流程另行检查。

## 设计过程

第 5 周原图可分别查看 [Chen](Chen/ER图.md)、[Yang](Yang/er-图-mermaid底稿.md)、[Zeng](Zeng/ER图.md) 的版本。基础模型的取舍与验证记录见[业务规则与映射清单](业务规则与映射清单.md)、[问题清单](v0.1-问题清单.md)和[重构方案](../08-规范化/重构方案.md)。
