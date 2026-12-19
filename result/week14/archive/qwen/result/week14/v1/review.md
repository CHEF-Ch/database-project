# v1 逐题检查记录

以下逐题列出检查要点、预期值和原始查询。参见[模型输出](raw/)、[本轮实测数据](results.json)与[两轮逐题对照](../comparison.md)。

## Q01 在售且现价不超过12元的中杯有哪些？返回商品编号、品名、现价，按现价升序再按编号升序。

漏筛 size='MEDIUM'。高价大杯被价格条件碰巧排除，样本一致仍判错。

预期 [["P0000003","四季春茶",8],["P0000004","椰果奶茶",11],["P0000001","珍珠奶茶",12],["P0000005","布丁奶茶",12]]

```sql
WITH item_cte AS (
    SELECT
        product_id AS item_number,
        name AS item_name,
        size,
        unit_price
    FROM item_product
    WHERE sale_status = 'ON_SALE'
        AND unit_price <= 12.00
)
SELECT
    item_number,
    item_name,
    unit_price
FROM item_cte
ORDER BY unit_price ASC, item_number ASC;
```

## Q02 哪些原料可用量低于安全线？返回原料编号、名称、可用量、缺口（达到安全线还差多少），按编号排序。

误写 SAFE_STOCK，CTE 也未投影 safety_stock，还多输出实存和预占。

预期 [["M0000008","红豆",600,400]]

```sql
WITH MaterialCTE AS (
    SELECT
        material_id,
        name,
        unit,
        material_kind,
        stock_qty,
        reserved_qty
    FROM item_material
)
SELECT
    material_id,
    name,
    stock_qty,
    reserved_qty,
    stock_qty - reserved_qty AS available_qty,
    (SAFE_STOCK - (stock_qty - reserved_qty)) AS gap
FROM MaterialCTE
WHERE (stock_qty - reserved_qty) < SAFE_STOCK
ORDER BY material_id;
```

## Q03 哪些在售商品单价高于全部在售商品平均单价？返回商品编号、单价，按编号升序。

按商品编号分组求均价导致标量子查询多行，应求全体在售商品的单一均价。

预期 [["P0000001",12],["P0000002",15],["P0000005",12]]

```sql
WITH AvgPriceCTE AS (
    SELECT
        product_id,
        AVG(unit_price) AS avg_unit_price
    FROM item_product
    WHERE sale_status = 'ON_SALE'
    GROUP BY product_id
)
SELECT
    ip.product_id,
    ip.unit_price
FROM item_product ip
JOIN AvgPriceCTE avg_cte ON ip.product_id = avg_cte.product_id
WHERE ip.unit_price > (SELECT avg_unit_price FROM AvgPriceCTE)
ORDER BY ip.product_id ASC;
```

## Q04 2026年9月16日各渠道分别有多少有效订单、实收多少元？返回渠道、订单数、实收，按渠道升序。

订单头按渠道分组，状态、日期半开区间和整单金额正确。

预期 [["COUNTER",3,75],["PLATFORM",1,24]]

```sql
WITH effective_orders AS (
    SELECT
        channel,
        COUNT(*) AS order_count,
        SUM(total_amount) AS total_revenue
    FROM shop_order
    WHERE created_at >= '2026-09-16' AND created_at < '2026-09-17'
    AND order_status IN ('PAID', 'MAKING', 'COMPLETED')
    GROUP BY channel
)
SELECT
    channel,
    order_count,
    total_revenue
FROM effective_orders
ORDER BY channel ASC;
```

## Q05 2026年9月16日中午12点起至14点前的有效订单买了哪些商品？返回订单号、行号、品名、规格、杯数，按单号及行号升序。

CTE 将 name 改名后外层仍引用 name，多选商品编号，实际日期筛了全天。

预期 [["202609160003",1,"四季春茶","MEDIUM",2],["202609160004",1,"布丁奶茶","MEDIUM",1],["202609160004",2,"珍珠奶茶","MEDIUM",1]]

```sql
WITH EffectiveOrders AS (
    SELECT
        o.order_id,
        o.channel,
        o.created_at,
        o.order_status,
        oi.item_line,
        ip.product_id,
        ip.name AS item_name,
        ip.size AS size,
        oi.qty AS cup_count
    FROM shop_order o
    JOIN order_item oi ON o.order_id = oi.order_id
    JOIN item_product ip ON oi.product_id = ip.product_id
    WHERE o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17'  -- 2026年9月16日中午12点起至14点前
      AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    AND oi.item_line > 0
)
SELECT
    order_id,
    item_line,
    product_id,
    name,
    size,
    cup_count
FROM EffectiveOrders
ORDER BY order_id, item_line;
```

## Q06 2026年9月16日当天所有有效订单中，单笔实收严格高于当天有效订单平均实收的订单有哪些？返回订单号、实收，按单号升序。

datetime2 等于日期只命中零点，漏掉当天全部有效单。

预期 [["202609160001",34]]

```sql
WITH EffectiveOrders AS (
    SELECT
        order_id,
        total_amount AS real_revenue,
        created_at
    FROM shop_order
    WHERE created_at = '2026-09-16' AND
          order_status IN ('PAID', 'MAKING', 'COMPLETED')
)
SELECT
    order_id,
    real_revenue
FROM EffectiveOrders
WHERE real_revenue > (
    SELECT AVG(real_revenue)
    FROM EffectiveOrders
)
ORDER BY order_id ASC
```

## Q07 2026年9月16日上午（12点前）柜台未售出的在售商品有哪些？只算有效订单。返回商品编号、品名、规格，按编号升序。

商品编号误连订单号，缺明细、在售、渠道和当日下限，IN 不能表达未售出。

预期 [["P0000005","布丁奶茶","MEDIUM"]]

```sql
WITH EffectiveOrders AS (
    SELECT
        o.order_id,
        o.channel,
        o.created_at,
        o.order_status,
        o.item_subtotal,
        o.coupon_discount,
        o.total_amount
    FROM shop_order o
    WHERE o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
        AND o.created_at < '2026-09-16T12:00:00'
)
SELECT
    ip.product_id AS 商品编号,
    ip.name AS 品名,
    ip.size AS 规格
FROM item_product ip
JOIN EffectiveOrders eo ON ip.product_id = eo.order_id
WHERE eo.order_id IN (
    SELECT order_id FROM EffectiveOrders
)
ORDER BY 商品编号 ASC
```

## Q08 2026年9月16日分渠道统计有效订单的平均每单杯数（保留两位小数），返回渠道、平均每单杯数，按渠道升序。

未连接明细就访问 qty，缺订单级聚合、外层分组和小数转换。

预期 [["COUNTER",2.33],["PLATFORM",2]]

```sql
WITH EffectiveOrders AS (
    SELECT
        shop_order.channel,
        shop_order.order_id,
        shop_order.order_status,
        shop_order.total_amount
    FROM shop_order
    WHERE shop_order.created_at >= '2026-09-16' AND shop_order.created_at < '2026-09-17'
      AND shop_order.order_status IN ('PAID', 'MAKING', 'COMPLETED')
)
SELECT
    channel,
    AVG(qty) AS avg_per_order
FROM (
    SELECT
        channel,
        SUM(qty) AS qty
    FROM EffectiveOrders
    GROUP BY channel
) AS grouped_orders
ORDER BY channel;
```

## Q09 2026年9月16日按商品统计有效销量，列出销量排名前两名的商品，采用竞赛排名（并列跳号），保留并列。返回名次、商品编号、杯数，按名次和商品编号升序。

ROW_NUMBER 拆散并列，缺日期上限和前两名过滤，跨入 2099 年测试单。

预期 [[1,"P0000001",3],[1,"P0000003",3]]

```sql
WITH EffectiveOrders AS (
    SELECT
        o.order_id,
        o.channel,
        o.created_at,
        o.order_status,
        o.item_subtotal,
        o.coupon_discount,
        o.total_amount,
        oi.product_id,
        oi.qty,
        oi.unit_price
    FROM shop_order o
    JOIN order_item oi ON o.order_id = oi.order_id
    WHERE o.created_at >= '2026-09-16' AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
)
SELECT
    ROW_NUMBER() OVER (ORDER BY SUM(oi.qty) DESC, oi.product_id) AS rank,
    oi.product_id,
    SUM(oi.qty) AS sales
FROM EffectiveOrders oi
GROUP BY oi.product_id
ORDER BY rank, oi.product_id;
```

## Q10 2026年9月15日至17日每天有效订单的实收和杯数分别是多少？没生意的日期也显示零。返回日期、实收、杯数，按日期升序。

订单头没有 qty，按时刻聚合且缺日期骨架，末日日间也被排除。

预期 [["2026-09-15",0,0],["2026-09-16",99,9],["2026-09-17",0,0]]

```sql
WITH EffectiveOrders AS (
    SELECT
        created_at,
        SUM(CASE WHEN order_status IN ('PAID', 'MAKING', 'COMPLETED') THEN qty ELSE 0 END) AS total_cup,
        SUM(CASE WHEN order_status IN ('PAID', 'MAKING', 'COMPLETED') THEN total_amount ELSE 0 END) AS total_revenue
    FROM shop_order
    WHERE created_at BETWEEN '2026-09-15' AND '2026-09-17'
    GROUP BY created_at
)
SELECT
    created_at,
    total_revenue,
    total_cup
FROM EffectiveOrders
ORDER BY created_at ASC;
```

## Q11 按2026年9月16日有效订单的基础配方估算各加料类原料的耗用量，另列顾客额外点选的加料份数。所有加料类原料都列出，没有的记零。返回原料编号、基础用量、额外份数，按编号升序。

加料 CTE 有非分组列，明细误取订单字段，缺配方、日期与正确的分组连接。

预期 [["M0000001",130,1],["M0000004",25,2],["M0000005",30,0]]

```sql
WITH order_item_addon_cte AS (
    SELECT
        order_id,
        item_line,
        material_id,
        qty AS addon_qty,
        SUM(qty) AS total_addon_qty
    FROM order_item_addon
    GROUP BY order_id, item_line, material_id
),
order_item_cte AS (
    SELECT
        order_id,
        item_line,
        product_id,
        qty AS item_qty
    FROM order_item
),
order_cte AS (
    SELECT
        order_id,
        channel,
        created_at,
        order_status,
        SUM(CASE WHEN order_status IN ('PAID', 'MAKING', 'COMPLETED') THEN item_qty ELSE 0 END) AS total_sales,
        SUM(CASE WHEN order_status IN ('PAID', 'MAKING', 'COMPLETED') THEN qty ELSE 0 END) AS total_item_qty
    FROM order_item
    GROUP BY order_id, channel, created_at, order_status
),
final_cte AS (
    SELECT
        o.order_id,
        o.channel,
        o.created_at,
        o.order_status,
        oi.item_qty,
        oi.product_id,
        oi.qty,
        oia.material_id,
        oia.addon_qty
    FROM order_cte o
    JOIN order_item_addon_cte oia ON o.order_id = oia.order_id AND o.item_line = oia.item_line
    JOIN order_item oi ON o.order_id = oi.order_id AND oi.item_line = o.item_line
)
SELECT
    item_material.material_id,
    SUM(CASE WHEN item_material.material_id IN (SELECT material_id FROM order_item_addon_cte) THEN oi.qty ELSE 0 END) AS base_usage,
    SUM(CASE WHEN item_material.material_id IN (SELECT material_id FROM order_item_addon_cte) THEN oia.addon_qty ELSE 0 END) AS extra_addon,
    item_material.material_id
FROM item_material
LEFT JOIN final_cte ON item_material.material_id = final_cte.material_id
ORDER BY item_material.material_id ASC;
```

## Q12 2026年9月16日各渠道包含珍珠奶茶（任意规格）的有效订单中，分别有多少单、整单共实收多少、这些订单共卖出多少杯饮品（含其他品名）、其中珍珠奶茶有多少杯？返回渠道、订单数、实收、总杯数、珍珠奶茶杯数，按渠道升序。

外层别名 i 越界，品名子查询可返回两个规格，连接明细后会重复累加整单金额且未筛目标订单。

预期 [["COUNTER",2,57,5,3],["PLATFORM",1,24,2,1]]

```sql
WITH effective_orders AS (
    SELECT
        o.channel,
        o.order_id,
        o.total_amount,
        o.item_subtotal,
        o.coupon_discount,
        o.order_status,
        o.created_at,
        i.product_id,
        i.size,
        i.unit_price,
        i.qty
    FROM shop_order o
    JOIN order_item i ON o.order_id = i.order_id
    WHERE o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
        AND o.created_at >= '2026-09-16'
        AND o.created_at < '2026-09-17'
)
SELECT
    channel,
    COUNT(*) AS order_count,
    SUM(total_amount) AS total_revenue,
    SUM(i.qty) AS total_cups,
    SUM(CASE WHEN i.product_id = (SELECT product_id FROM item_product WHERE name = '珍珠奶茶') THEN i.qty ELSE 0 END) AS pearl_milk_cups
FROM effective_orders
GROUP BY channel
ORDER BY channel;
```
