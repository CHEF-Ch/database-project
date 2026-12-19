# v2 逐题检查记录

以下逐题列出检查要点、预期值和原始查询。参见[模型输出](raw/)、[本轮实测数据](results.json)与[两轮逐题对照](../comparison.md)。

## Q01 在售且现价不超过12元的中杯有哪些？返回商品编号、品名、现价，按现价升序再按编号升序。

补齐中杯条件，筛选、列顺序和两级排序正确。

预期 [["P0000003","四季春茶",8],["P0000004","椰果奶茶",11],["P0000001","珍珠奶茶",12],["P0000005","布丁奶茶",12]]

```sql
SELECT p.product_id, p.name, p.unit_price
FROM item_product p
WHERE p.sale_status = 'ON_SALE'
  AND p.unit_price <= 12.00
  AND p.size = 'MEDIUM'
ORDER BY p.unit_price ASC, p.product_id ASC;
```

## Q02 哪些原料可用量低于安全线？返回原料编号、名称、可用量、缺口（达到安全线还差多少），按编号排序。

编造 product、order_head 和明细原料列，忽略预占，缺口及筛选方向错误。

预期 [["M0000008","红豆",600,400]]

```sql
SELECT
    i.material_id AS material_id,
    p.name AS name,
    i.stock_qty AS stock_qty,
    (safety_stock - i.stock_qty) AS gap
FROM
    item_material i
    LEFT JOIN
    product p ON i.material_id = p.material_id
    LEFT JOIN
    order_item o ON i.material_id = o.material_id
    LEFT JOIN
    order_head h ON o.order_id = h.order_id
    LEFT JOIN
    (
        SELECT
            material_id,
            AVG(stock_qty) AS safety_stock
        FROM
            item_material
        WHERE
            material_kind = 'INGREDIENT'
        GROUP BY
            material_id
    ) s ON i.material_id = s.material_id
WHERE
    s.safety_stock < i.stock_qty
ORDER BY
    i.material_id;
```

## Q03 哪些在售商品单价高于全部在售商品平均单价？返回商品编号、单价，按编号升序。

改为全部在售商品的标量均价，内外筛选均正确。

预期 [["P0000001",12],["P0000002",15],["P0000005",12]]

```sql
SELECT p.product_id, p.unit_price
FROM item_product p
WHERE p.sale_status = 'ON_SALE'
  AND p.unit_price > (SELECT AVG(unit_price) FROM item_product WHERE sale_status = 'ON_SALE')
ORDER BY p.product_id ASC;
```

## Q04 2026年9月16日各渠道分别有多少有效订单、实收多少元？返回渠道、订单数、实收，按渠道升序。

新增不存在的 shop_order_item 和 shop_product。按渠道统计整单无需关联明细，关联还会重复计款。

预期 [["COUNTER",3,75],["PLATFORM",1,24]]

```sql
SELECT
    channel,
    COUNT(*) AS order_count,
    SUM(total_amount) AS total_revenue
FROM
    shop_order o
JOIN
    shop_order_item i ON o.order_id = i.order_id
JOIN
    shop_product p ON i.product_id = p.product_id
WHERE
    o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17'
    AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
GROUP BY
    channel
ORDER BY
    channel ASC;
```

## Q05 2026年9月16日中午12点起至14点前的有效订单买了哪些商品？返回订单号、行号、品名、规格、杯数，按单号及行号升序。

在订单头查 sale_status、在明细查 order_status。仍筛全天并额外限制规格、行号和渠道。

预期 [["202609160003",1,"四季春茶","MEDIUM",2],["202609160004",1,"布丁奶茶","MEDIUM",1],["202609160004",2,"珍珠奶茶","MEDIUM",1]]

```sql
SELECT
    o.order_id,
    i.item_line,
    p.name AS product_name,
    p.size AS product_size,
    SUM(i.qty) AS total_cups
FROM
    shop_order o
    JOIN order_item i ON o.order_id = i.order_id
    JOIN item_product p ON i.product_id = p.product_id
WHERE
    o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17'
    AND o.sale_status IN ('ON_SALE')
    AND i.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    AND i.item_line BETWEEN 1 AND 100
    AND p.size = 'MEDIUM'
    AND o.channel = 'COUNTER'
GROUP BY
    o.order_id, i.item_line, p.name, p.size
ORDER BY
    o.order_id, i.item_line;
```

## Q06 2026年9月16日当天所有有效订单中，单笔实收严格高于当天有效订单平均实收的订单有哪些？返回订单号、实收，按单号升序。

日期已改成半开区间，均价子查询合理，但虚构两表并添加了优惠等无关限制。

预期 [["202609160001",34]]

```sql
SELECT o.order_id, o.total_amount
FROM shop_order o
JOIN shop_order_item i ON o.order_id = i.order_id
JOIN shop_product p ON i.product_id = p.product_id
WHERE o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17'
AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
AND i.qty > 0
AND p.sale_status = 'ON_SALE'
AND i.product_name IS NOT NULL
AND i.item_subtotal > 0
AND i.coupon_discount > 0
AND i.total_amount > 0
GROUP BY o.order_id, o.total_amount
HAVING o.total_amount > (SELECT AVG(total_amount) FROM shop_order WHERE created_at >= '2026-09-16' AND created_at < '2026-09-17' AND order_status IN ('PAID', 'MAKING', 'COMPLETED'))
ORDER BY o.order_id ASC;
```

## Q07 2026年9月16日上午（12点前）柜台未售出的在售商品有哪些？只算有效订单。返回商品编号、品名、规格，按编号升序。

改用了 NOT EXISTS，但状态列放错表，时间范围扩大为整天，在售条件应放在外层。

预期 [["P0000005","布丁奶茶","MEDIUM"]]

```sql
SELECT p.product_id, p.name, p.size
FROM item_product p
WHERE NOT EXISTS (
    SELECT 1
    FROM shop_order o
    JOIN order_item i ON o.order_id = i.order_id
    WHERE o.channel = 'COUNTER'
      AND o.created_at >= '2026-09-16 00:00:00'
      AND o.created_at < '2026-09-17 00:00:00'
      AND i.product_id = p.product_id
      AND i.order_status IN ('PAID', 'MAKING', 'COMPLETED')
      AND i.qty > 0
      AND p.sale_status = 'ON_SALE'
)
ORDER BY p.product_id ASC;
```

## Q08 2026年9月16日分渠道统计有效订单的平均每单杯数（保留两位小数），返回渠道、平均每单杯数，按渠道升序。

明细整数 AVG 再除行数乘 100 并非每单杯数。额外使用题外商品表，先按单求和再求小数均值才对。

预期 [["COUNTER",2.33],["PLATFORM",2]]

```sql
SELECT
    channel,
    ROUND(AVG(i.qty) * 1.0 / COUNT(*) * 100, 2) AS avg_per_order
FROM
    shop_order o
JOIN
    order_item i ON o.order_id = i.order_id
WHERE
    o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17'
    AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    AND i.product_id IN (
        SELECT product_id
        FROM item_product
        WHERE sale_status = 'ON_SALE'
    )
GROUP BY
    o.channel
ORDER BY
    channel ASC;
```

## Q09 2026年9月16日按商品统计有效销量，列出销量排名前两名的商品，采用竞赛排名（并列跳号），保留并列。返回名次、商品编号、杯数，按名次和商品编号升序。

已用 RANK，但按订单与商品分组，未限前两名，增加中杯限制，ORDER BY product_id 有歧义。

预期 [[1,"P0000001",3],[1,"P0000003",3]]

```sql
SELECT
    RANK() OVER (ORDER BY SUM(i.qty) DESC) AS rank,
    p.product_id AS 商品编号,
    SUM(i.qty) AS 杯数
FROM
    shop_order o
JOIN
    order_item i ON o.order_id = i.order_id
JOIN
    item_product p ON i.product_id = p.product_id
WHERE
    o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17'
    AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    AND i.item_line >= 1
    AND p.sale_status = 'ON_SALE'
    AND p.size = 'MEDIUM'
GROUP BY
    o.order_id, p.product_id
ORDER BY
    rank, product_id;
```

## Q10 2026年9月15日至17日每天有效订单的实收和杯数分别是多少？没生意的日期也显示零。返回日期、实收、杯数，按日期升序。

使用非 SQL Server 的 date_part，缺日期补零，按订单分组，现价乘杯数不等于实收。

预期 [["2026-09-15",0,0],["2026-09-16",99,9],["2026-09-17",0,0]]

```sql
SELECT
    CAST(date_part(day, created_at) AS VARCHAR) + '-' +
    CAST(date_part(month, created_at) AS VARCHAR) + '-' +
    CAST(date_part(year, created_at) AS VARCHAR) AS date,
    COALESCE(SUM(i.qty * p.unit_price), 0.00) AS total_amount,
    SUM(i.qty) AS total_cup
FROM
    shop_order o
JOIN
    order_item i ON o.order_id = i.order_id
JOIN
    item_product p ON i.product_id = p.product_id
WHERE
    o.created_at >= '2026-09-15' AND o.created_at < '2026-09-18'
    AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    AND i.item_line >= 1
GROUP BY
    CAST(date_part(day, created_at) AS VARCHAR) + '-' +
    CAST(date_part(month, created_at) AS VARCHAR) + '-' +
    CAST(date_part(year, created_at) AS VARCHAR),
    o.order_id
ORDER BY
    date;
```

## Q11 按2026年9月16日有效订单的基础配方估算各加料类原料的耗用量，另列顾客额外点选的加料份数。所有加料类原料都列出，没有的记零。返回原料编号、基础用量、额外份数，按编号升序。

明细没有 material_id，商品编号误连原料，误用价格估算用量，OR 还会放行全部平台单。

预期 [["M0000001",130,1],["M0000004",25,2],["M0000005",30,0]]

```sql
SELECT
    i.material_id,
    COALESCE(SUM(i.qty * p.unit_price) / 1000.0, 0.00) AS base_usage,
    COALESCE(SUM(a.qty), 0.00) AS extra_addon
FROM
    shop_order o
JOIN
    order_item i ON o.order_id = i.order_id
JOIN
    item_product p ON i.product_id = p.product_id
JOIN
    item_material m ON i.product_id = m.material_id
LEFT JOIN
    order_item_addon a ON o.order_id = a.order_id AND i.item_line = a.item_line AND m.material_id = a.material_id
WHERE
    o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17'
    AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    AND p.sale_status = 'ON_SALE'
    AND p.size = 'MEDIUM'
    AND o.channel = 'COUNTER' OR o.channel = 'PLATFORM'
GROUP BY
    i.material_id
ORDER BY
    i.material_id;
```

## Q12 2026年9月16日各渠道包含珍珠奶茶（任意规格）的有效订单中，分别有多少单、整单共实收多少、这些订单共卖出多少杯饮品（含其他品名）、其中珍珠奶茶有多少杯？返回渠道、订单数、实收、总杯数、珍珠奶茶杯数，按渠道升序。

订单状态、金额和在售字段归属错误。WHERE 先筛品名会漏掉同单其他饮品，COUNT(*) 也不能代替订单数。

预期 [["COUNTER",2,57,5,3],["PLATFORM",1,24,2,1]]

```sql
SELECT
    o.channel,
    COUNT(*) AS order_count,
    SUM(i.total_amount) AS total_revenue,
    SUM(i.qty) AS total_drinks,
    SUM(CASE WHEN p.name = '珍珠奶茶' THEN i.qty ELSE 0 END) AS pearl_milk_drinks
FROM
    shop_order o
    JOIN order_item i ON o.order_id = i.order_id
    JOIN item_product p ON i.product_id = p.product_id
WHERE
    o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17'
    AND o.sale_status IN ('ON_SALE')
    AND i.status IN ('PAID', 'MAKING', 'COMPLETED')
    AND p.name = '珍珠奶茶'
GROUP BY
    o.channel
ORDER BY
    o.channel;
```
