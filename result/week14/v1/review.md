# DeepSeek v1 逐题检查记录

按题号对照未经修改的模型查询、执行结果和独立预期。各题原始回答中保留模型对表与关键条件的解释。[两轮对照](../comparison.md) · [运行参数](raw/run.json)

## Q01 在售且现价不超过12元的中杯有哪些？返回商品编号、品名、现价，按现价升序再按编号升序。

[请求](raw/Q01.prompt.txt) · [原始回答](raw/Q01.response.txt) · [SQL](raw/Q01.sql)

#### 执行与核对

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：在售、中杯、价格上限与两级排序完整。

查询 SQL：

```sql
SELECT
    product_id,
    name,
    unit_price
FROM item_product
WHERE sale_status = 'ON_SALE'
  AND size = 'MEDIUM'
  AND unit_price <= 12
ORDER BY unit_price ASC, product_id ASC;
```

查询结果：

| product_id | name | unit_price |
| --- | --- | --- |
| P0000003 | 四季春茶 | 8.0 |
| P0000004 | 椰果奶茶 | 11.0 |
| P0000001 | 珍珠奶茶 | 12.0 |
| P0000005 | 布丁奶茶 | 12.0 |

预期结果：

| 商品编号 | 品名 | 现价 |
| --- | --- | --- |
| P0000003 | 四季春茶 | 8 |
| P0000004 | 椰果奶茶 | 11 |
| P0000001 | 珍珠奶茶 | 12 |
| P0000005 | 布丁奶茶 | 12 |

## Q02 哪些原料可用量低于安全线？返回原料编号、名称、可用量、缺口（达到安全线还差多少），按编号排序。

[请求](raw/Q02.prompt.txt) · [原始回答](raw/Q02.response.txt) · [SQL](raw/Q02.sql)

#### 执行与核对

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：用实存减预占求可用量，以安全线减可用量求缺口，严格小于才列出。

查询 SQL：

```sql
SELECT
    material_id,
    name,
    stock_qty - reserved_qty AS available_qty,
    safety_stock - (stock_qty - reserved_qty) AS shortage_qty
FROM item_material
WHERE stock_qty - reserved_qty < safety_stock
ORDER BY material_id;
```

查询结果：

| material_id | name | available_qty | shortage_qty |
| --- | --- | --- | --- |
| M0000008 | 红豆 | 600.0 | 400.0 |

预期结果：

| 原料编号 | 名称 | 可用量 | 缺口 |
| --- | --- | --- | --- |
| M0000008 | 红豆 | 600 | 400 |

## Q03 哪些在售商品单价高于全部在售商品平均单价？返回商品编号、单价，按编号升序。

[请求](raw/Q03.prompt.txt) · [原始回答](raw/Q03.response.txt) · [SQL](raw/Q03.sql)

#### 执行与核对

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：内外均限在售，标量均值不按商品分组，严格大于均价。

查询 SQL：

```sql
SELECT product_id, unit_price
FROM item_product
WHERE sale_status = 'ON_SALE'
  AND unit_price > (
      SELECT AVG(unit_price)
      FROM item_product
      WHERE sale_status = 'ON_SALE'
  )
ORDER BY product_id ASC;
```

查询结果：

| product_id | unit_price |
| --- | --- |
| P0000001 | 12.0 |
| P0000002 | 15.0 |
| P0000005 | 12.0 |

预期结果：

| 商品编号 | 单价 |
| --- | --- |
| P0000001 | 12 |
| P0000002 | 15 |
| P0000005 | 12 |

## Q04 2026年9月16日各渠道分别有多少有效订单、实收多少元？返回渠道、订单数、实收，按渠道升序。

[请求](raw/Q04.prompt.txt) · [原始回答](raw/Q04.response.txt) · [SQL](raw/Q04.sql)

#### 执行与核对

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：只查订单头，按渠道汇总整单金额，每张订单只计一次。

查询 SQL：

```sql
SELECT
    o.channel,
    COUNT(DISTINCT o.order_id) AS order_count,
    SUM(o.total_amount) AS revenue
FROM shop_order AS o
WHERE o.created_at >= '2026-09-16'
  AND o.created_at < '2026-09-17'
  AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
GROUP BY o.channel
ORDER BY o.channel ASC;
```

查询结果：

| channel | order_count | revenue |
| --- | --- | --- |
| COUNTER | 3 | 75.0 |
| PLATFORM | 1 | 24.0 |

预期结果：

| 渠道 | 订单数 | 实收 |
| --- | --- | --- |
| COUNTER | 3 | 75 |
| PLATFORM | 1 | 24 |

## Q05 2026年9月16日中午12点起至14点前的有效订单买了哪些商品？返回订单号、行号、品名、规格、杯数，按单号及行号升序。

[请求](raw/Q05.prompt.txt) · [原始回答](raw/Q05.response.txt) · [SQL](raw/Q05.sql)

#### 执行与核对

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：连接订单、明细和商品，时间含 12 点不含 14 点，逐行保留杯数。

查询 SQL：

```sql
SELECT
    o.order_id,
    oi.item_line,
    p.name,
    p.size,
    oi.qty
FROM shop_order AS o
JOIN order_item AS oi
    ON oi.order_id = o.order_id
JOIN item_product AS p
    ON p.product_id = oi.product_id
WHERE o.created_at >= '2026-09-16 12:00:00'
  AND o.created_at <  '2026-09-16 14:00:00'
  AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
ORDER BY o.order_id ASC, oi.item_line ASC;
```

查询结果：

| order_id | item_line | name | size | qty |
| --- | --- | --- | --- | --- |
| 202609160003 | 1 | 四季春茶 | MEDIUM | 2 |
| 202609160004 | 1 | 布丁奶茶 | MEDIUM | 1 |
| 202609160004 | 2 | 珍珠奶茶 | MEDIUM | 1 |

预期结果：

| 订单号 | 行号 | 品名 | 规格 | 杯数 |
| --- | --- | --- | --- | --- |
| 202609160003 | 1 | 四季春茶 | MEDIUM | 2 |
| 202609160004 | 1 | 布丁奶茶 | MEDIUM | 1 |
| 202609160004 | 2 | 珍珠奶茶 | MEDIUM | 1 |

## Q06 2026年9月16日当天所有有效订单中，单笔实收严格高于当天有效订单平均实收的订单有哪些？返回订单号、实收，按单号升序。

[请求](raw/Q06.prompt.txt) · [原始回答](raw/Q06.response.txt) · [SQL](raw/Q06.sql)

#### 执行与核对

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：有效订单集同时用于求均价与筛选，不含退款或未支付订单。

查询 SQL：

```sql
WITH valid_orders AS (
    SELECT order_id, total_amount
    FROM shop_order
    WHERE created_at >= '2026-09-16'
      AND created_at < '2026-09-17'
      AND order_status IN ('PAID', 'MAKING', 'COMPLETED')
),
avg_amount AS (
    SELECT AVG(total_amount) AS avg_total
    FROM valid_orders
)
SELECT v.order_id, v.total_amount
FROM valid_orders v
CROSS JOIN avg_amount a
WHERE v.total_amount > a.avg_total
ORDER BY v.order_id ASC;
```

查询结果：

| order_id | total_amount |
| --- | --- |
| 202609160001 | 34.0 |

预期结果：

| 订单号 | 实收 |
| --- | --- |
| 202609160001 | 34 |

## Q07 2026年9月16日上午（12点前）柜台未售出的在售商品有哪些？只算有效订单。返回商品编号、品名、规格，按编号升序。

[请求](raw/Q07.prompt.txt) · [原始回答](raw/Q07.response.txt) · [SQL](raw/Q07.sql)

#### 执行与核对

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：按上午柜台有效明细取得已售编号，用 NOT EXISTS 保留未售在售商品。

查询 SQL：

```sql
WITH sold AS (
    SELECT DISTINCT oi.product_id
    FROM shop_order o
    JOIN order_item oi ON oi.order_id = o.order_id
    WHERE o.channel = 'COUNTER'
      AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
      AND o.created_at >= '2026-09-16 00:00:00'
      AND o.created_at <  '2026-09-16 12:00:00'
)
SELECT p.product_id, p.name, p.size
FROM item_product p
WHERE p.sale_status = 'ON_SALE'
  AND NOT EXISTS (
      SELECT 1 FROM sold s WHERE s.product_id = p.product_id
  )
ORDER BY p.product_id;
```

查询结果：

| product_id | name | size |
| --- | --- | --- |
| P0000005 | 布丁奶茶 | MEDIUM |

预期结果：

| 商品编号 | 品名 | 规格 |
| --- | --- | --- |
| P0000005 | 布丁奶茶 | MEDIUM |

## Q08 2026年9月16日分渠道统计有效订单的平均每单杯数（保留两位小数），返回渠道、平均每单杯数，按渠道升序。

[请求](raw/Q08.prompt.txt) · [原始回答](raw/Q08.response.txt) · [SQL](raw/Q08.sql)

#### 执行与核对

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：按单求杯数，转为小数后按渠道求均值，结果保留两位小数。

查询 SQL：

```sql
WITH order_cups AS (
    SELECT
        o.order_id,
        o.channel,
        SUM(oi.qty) AS total_cups
    FROM shop_order AS o
    JOIN order_item AS oi
        ON oi.order_id = o.order_id
    WHERE o.created_at >= '2026-09-16'
      AND o.created_at < '2026-09-17'
      AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    GROUP BY o.order_id, o.channel
)
SELECT
    channel,
    CAST(AVG(CAST(total_cups AS decimal(10, 2))) AS decimal(10, 2)) AS avg_cups_per_order
FROM order_cups
GROUP BY channel
ORDER BY channel ASC;
```

查询结果：

| channel | avg_cups_per_order |
| --- | --- |
| COUNTER | 2.33 |
| PLATFORM | 2.0 |

预期结果：

| 渠道 | 平均每单杯数 |
| --- | --- |
| COUNTER | 2.33 |
| PLATFORM | 2 |

## Q09 2026年9月16日按商品统计有效销量，列出销量排名前两名的商品，采用竞赛排名（并列跳号），保留并列。返回名次、商品编号、杯数，按名次和商品编号升序。

[请求](raw/Q09.prompt.txt) · [原始回答](raw/Q09.response.txt) · [SQL](raw/Q09.sql)

#### 执行与核对

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：先按商品汇总，RANK 仅按杯数排序，外层保留前两名及并列。

查询 SQL：

```sql
WITH sales AS (
    SELECT
        oi.product_id,
        SUM(oi.qty) AS cups
    FROM shop_order AS o
    JOIN order_item AS oi
        ON oi.order_id = o.order_id
    WHERE o.created_at >= '2026-09-16'
      AND o.created_at < '2026-09-17'
      AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    GROUP BY oi.product_id
),
ranked AS (
    SELECT
        RANK() OVER (ORDER BY cups DESC) AS rnk,
        product_id,
        cups
    FROM sales
)
SELECT
    rnk AS 名次,
    product_id AS 商品编号,
    cups AS 杯数
FROM ranked
WHERE rnk <= 2
ORDER BY rnk, product_id;
```

查询结果：

| 名次 | 商品编号 | 杯数 |
| --- | --- | --- |
| 1 | P0000001 | 3 |
| 1 | P0000003 | 3 |

预期结果：

| 名次 | 商品编号 | 杯数 |
| --- | --- | --- |
| 1 | P0000001 | 3 |
| 1 | P0000003 | 3 |

## Q10 2026年9月15日至17日每天有效订单的实收和杯数分别是多少？没生意的日期也显示零。返回日期、实收、杯数，按日期升序。

[请求](raw/Q10.prompt.txt) · [原始回答](raw/Q10.response.txt) · [SQL](raw/Q10.sql)

#### 执行与核对

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：递归生成三天，实收与杯数分开汇总后按天左连，首尾补零。

查询 SQL：

```sql
WITH dates AS (
    SELECT CAST('2026-09-15' AS date) AS order_date
    UNION ALL
    SELECT DATEADD(day, 1, order_date)
    FROM dates
    WHERE order_date < '2026-09-17'
),
daily_revenue AS (
    SELECT CAST(created_at AS date) AS order_date,
           SUM(total_amount) AS revenue
    FROM shop_order
    WHERE created_at >= '2026-09-15'
      AND created_at < '2026-09-18'
      AND order_status IN ('PAID', 'MAKING', 'COMPLETED')
    GROUP BY CAST(created_at AS date)
),
daily_cups AS (
    SELECT CAST(o.created_at AS date) AS order_date,
           SUM(oi.qty) AS cups
    FROM shop_order o
    JOIN order_item oi ON oi.order_id = o.order_id
    WHERE o.created_at >= '2026-09-15'
      AND o.created_at < '2026-09-18'
      AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    GROUP BY CAST(o.created_at AS date)
)
SELECT d.order_date AS 日期,
       ISNULL(r.revenue, 0) AS 实收,
       ISNULL(c.cups, 0) AS 杯数
FROM dates d
LEFT JOIN daily_revenue r ON r.order_date = d.order_date
LEFT JOIN daily_cups c ON c.order_date = d.order_date
ORDER BY d.order_date;
```

查询结果：

| 日期 | 实收 | 杯数 |
| --- | --- | --- |
| 2026-09-15 | 0.0 | 0 |
| 2026-09-16 | 99.0 | 9 |
| 2026-09-17 | 0.0 | 0 |

预期结果：

| 日期 | 实收 | 杯数 |
| --- | --- | --- |
| 2026-09-15 | 0 | 0 |
| 2026-09-16 | 99 | 9 |
| 2026-09-17 | 0 | 0 |

## Q11 按2026年9月16日有效订单的基础配方估算各加料类原料的耗用量，另列顾客额外点选的加料份数。所有加料类原料都列出，没有的记零。返回原料编号、基础用量、额外份数，按编号升序。

[请求](raw/Q11.prompt.txt) · [原始回答](raw/Q11.response.txt) · [SQL](raw/Q11.sql)

#### 执行与核对

- 可执行性：可执行
- 正确性：错误
- 错误信息：无
- 复核说明：基础耗用在最后一步才左连有效订单。无匹配时明细仍在，SUM 仍会计入退款、待付及跨日的杯数。额外份数正确。

查询 SQL：

```sql
WITH base_usage AS (
    SELECT
        m.material_id,
        SUM(oi.qty * r.qty) AS base_qty
    FROM item_material m
    LEFT JOIN item_recipe r ON r.material_id = m.material_id
    LEFT JOIN order_item oi ON oi.product_id = r.product_id
    LEFT JOIN shop_order o ON o.order_id = oi.order_id
        AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
        AND o.created_at >= '2026-09-16'
        AND o.created_at < '2026-09-17'
    WHERE m.material_kind = 'ADDON'
    GROUP BY m.material_id
),
addon_usage AS (
    SELECT
        a.material_id,
        SUM(a.qty) AS addon_qty
    FROM order_item_addon a
    JOIN order_item oi ON oi.order_id = a.order_id AND oi.item_line = a.item_line
    JOIN shop_order o ON o.order_id = oi.order_id
        AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
        AND o.created_at >= '2026-09-16'
        AND o.created_at < '2026-09-17'
    GROUP BY a.material_id
)
SELECT
    m.material_id,
    ISNULL(b.base_qty, 0) AS base_qty,
    ISNULL(a.addon_qty, 0) AS addon_qty
FROM item_material m
LEFT JOIN base_usage b ON b.material_id = m.material_id
LEFT JOIN addon_usage a ON a.material_id = m.material_id
WHERE m.material_kind = 'ADDON'
ORDER BY m.material_id;
```

查询结果：

| material_id | base_qty | addon_qty |
| --- | --- | --- |
| M0000001 | 230.0 | 1 |
| M0000004 | 75.0 | 2 |
| M0000005 | 60.0 | 0 |

预期结果：

| 原料编号 | 基础用量 | 额外份数 |
| --- | --- | --- |
| M0000001 | 130 | 1 |
| M0000004 | 25 | 2 |
| M0000005 | 30 | 0 |

## Q12 2026年9月16日各渠道包含珍珠奶茶（任意规格）的有效订单中，分别有多少单、整单共实收多少、这些订单共卖出多少杯饮品（含其他品名）、其中珍珠奶茶有多少杯？返回渠道、订单数、实收、总杯数、珍珠奶茶杯数，按渠道升序。

[请求](raw/Q12.prompt.txt) · [原始回答](raw/Q12.response.txt) · [SQL](raw/Q12.sql)

#### 执行与核对

- 可执行性：可执行
- 正确性：错误
- 错误信息：无
- 复核说明：订单数和杯数正确，但 SUM(DISTINCT total_amount) 会将不同订单的相同金额合并。原样本恰好没有同渠道同价目标单。

查询 SQL：

```sql
WITH valid_orders AS (
    SELECT o.order_id, o.channel, o.total_amount
    FROM shop_order o
    WHERE o.created_at >= '2026-09-16'
      AND o.created_at < '2026-09-17'
      AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
),
orders_with_pearl AS (
    SELECT DISTINCT oi.order_id
    FROM order_item oi
    JOIN item_product p ON p.product_id = oi.product_id
    WHERE p.name = N'珍珠奶茶'
),
target_orders AS (
    SELECT vo.order_id, vo.channel, vo.total_amount
    FROM valid_orders vo
    JOIN orders_with_pearl op ON op.order_id = vo.order_id
)
SELECT
    t.channel AS 渠道,
    COUNT(DISTINCT t.order_id) AS 订单数,
    SUM(DISTINCT t.total_amount) AS 实收,
    SUM(oi.qty) AS 总杯数,
    SUM(CASE WHEN p.name = N'珍珠奶茶' THEN oi.qty ELSE 0 END) AS 珍珠奶茶杯数
FROM target_orders t
JOIN order_item oi ON oi.order_id = t.order_id
JOIN item_product p ON p.product_id = oi.product_id
GROUP BY t.channel
ORDER BY t.channel ASC;
```

查询结果：

| 渠道 | 订单数 | 实收 | 总杯数 | 珍珠奶茶杯数 |
| --- | --- | --- | --- | --- |
| COUNTER | 2 | 57.0 | 5 | 3 |
| PLATFORM | 1 | 24.0 | 2 | 1 |

预期结果：

| 渠道 | 订单数 | 实收 | 总杯数 | 珍珠奶茶杯数 |
| --- | --- | --- | --- | --- |
| COUNTER | 2 | 57 | 5 | 3 |
| PLATFORM | 1 | 24 | 2 | 1 |
