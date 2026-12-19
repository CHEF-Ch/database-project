# 奶茶店业务模式（查询子集）

SQL Server 2025 Express 17.0.1000.7，数据库版本 2.5，兼容级别 170，排序规则 Chinese_PRC_CI_AS。以下是 dbo 中允许查询的六张表及投影。PK 为主键，FK 为外键，未标可空的列均非空。编号是定长文本。金额单位为元，decimal 简写为 dec。示例仅说明课程业务和字段格式。

- item_product 商品。product_id char(8) PK 如 P1234567，name nvarchar(100) 品名如珍珠奶茶，size varchar(10) 规格 SMALL/MEDIUM/LARGE，unit_price dec(10,2) 现价正数，sale_status varchar(10) 在售 ON_SALE 或下架 OFF_SHELF。同名可以有不同规格。
- item_material 原料。material_id char(8) PK 如 M1234567，name nvarchar(100) 名称如鲜奶，unit nvarchar(10) 计量单位（克、毫升、个），material_kind varchar(10) 类型 ADDON 加料或 INGREDIENT 常规原料。stock_qty 实存、reserved_qty 已预占、safety_stock 安全线均为非负 dec(10,2)。可用量为实存减预占。
- item_recipe 单杯基础配方。PK (product_id,material_id)，product_id char(8) FK → item_product.product_id，material_id char(8) FK → item_material.material_id，qty dec(10,2) 单杯用量，单位随原料。如珍珠奶茶中杯每杯鲜奶 150 毫升。
- shop_order 订单。order_id char(12) PK（订单号示例 200001010001），channel varchar(10) 柜台 COUNTER / 平台 PLATFORM，created_at datetime2(0) 下单时间，order_status varchar(20) 状态 PENDING 待支付、PAID 已支付、MAKING 制作中、COMPLETED 已完成、CANCELLED 已取消、REFUNDED 已退款。item_subtotal 商品小计含加料，coupon_discount 券优惠，total_amount 优惠后整单金额，三者均为非负 dec(10,2)。
- order_item 饮品明细。PK (order_id,item_line)，order_id char(12) FK → shop_order.order_id，item_line smallint 单内行号从 1 开始，product_id char(8) FK → item_product.product_id，qty int 购买杯数（正数），unit_price dec(10,2) 下单时每杯基础单价，不含额外加料。
- order_item_addon 额外加料。PK (order_id,item_line,material_id)，(order_id char(12),item_line smallint) 联合 FK → order_item(order_id,item_line)，material_id char(8) FK → item_material.material_id，qty int 该行加料总份数，addon_price dec(10,2) 每份价格。例如 2 份各 1 元合计 2 元。

除非题目另有说明，按下单时间取自然日，有效订单包括 PAID、MAKING、COMPLETED。销量按有效明细杯数统计，实收按有效整单金额统计。
