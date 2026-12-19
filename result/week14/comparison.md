# 第十四周 DeepSeek 在线 API 两轮查询结果对照

> 由 `scripts/week14_report.py` 自动生成。
> 数据来源：`result/week14/v1/results.json`（第一轮）与 `result/week14/v2/results.json`（第二轮）。
> 人工修改：无。两轮原始 SQL、结果、预期与复核说明均直接取自输入 JSON，未作人工改写。

## 一、两轮统计

| 指标 | 第一轮（v1） | 第二轮（v2） |
| --- | ---: | ---: |
| 题目总数（分母） | 12 | 12 |
| 原始可执行数 | 12 | 12 |
| 与样本预期一致 | 11 | 12 |
| 原始正确数 | 10 | 12 |
| 原始可执行率 | 100.0% | 100.0% |
| 原始正确率 | 83.3% | 100.0% |
| 可执行但不符合题意 | 2 | 0 |
| 不可执行数（error 非空） | 0 | 0 |
| 人工修改数 | 0 | 0 |

> 每轮以全部 12 道题为分母。执行成功要求原始查询无报错。正确要求样本结果相符且满足题目全部条件。首轮 Q12 在原样本中数值相符，但同价订单测试漏计 23 元，未计入正确数。

## 二、关键变化题号

- 由对变错（第一轮正确 → 第二轮错误）：无
- 纠错（第一轮错误 → 第二轮正确）：Q11、Q12
- 两轮均正确：Q01、Q02、Q03、Q04、Q05、Q06、Q07、Q08、Q09、Q10
- 两轮均错误：无

### Q11　左连接未排除无效明细

首轮把订单状态和日期限制放在最后一次左连接的 ON 中，未命中的订单明细仍被计入。第二轮先限定有效订单，分开计算基础配方用量和额外份数，再左连到原料清单。珍珠、椰果、布丁的基础用量从 230、75、60 克修正为 130、25、30 克。[两轮截图](Q11.png)

### Q12　同价订单反例

正式样本只有两笔符合条件的柜台订单，分别为 34 元与 23 元。另在临时副本中复制一笔 23 元的订单及其明细，使用新单号重跑原始 SQL。首轮按金额去重，第二轮按订单号汇总后再统计。[反例记录](execution.json) · [两轮截图](Q12.png)

**首轮**

| 渠道 | 订单数 | 实收 | 总杯数 | 珍珠奶茶杯数 |
| --- | --- | --- | --- | --- |
| COUNTER | 3 | 57.0 | 7 | 4 |
| PLATFORM | 1 | 24.0 | 2 | 1 |

**第二轮**

| 渠道 | 订单数 | 实收 | 总杯数 | 珍珠奶茶杯数 |
| --- | --- | --- | --- | --- |
| COUNTER | 3 | 80.0 | 7 | 4 |
| PLATFORM | 1 | 24.0 | 2 | 1 |

**独立对照**

| 渠道 | 订单数 | 实收 | 总杯数 | 珍珠奶茶杯数 |
| --- | --- | --- | --- | --- |
| COUNTER | 3 | 80.0 | 7 | 4 |
| PLATFORM | 1 | 24.0 | 2 | 1 |

## 三、逐题对照总览

| 题号 | 第一轮可执行 | 第一轮正确 | 第二轮可执行 | 第二轮正确 | 变化 |
| --- | --- | --- | --- | --- | --- |
| Q01 | 可执行 | 正确 | 可执行 | 正确 | 两轮均正确 |
| Q02 | 可执行 | 正确 | 可执行 | 正确 | 两轮均正确 |
| Q03 | 可执行 | 正确 | 可执行 | 正确 | 两轮均正确 |
| Q04 | 可执行 | 正确 | 可执行 | 正确 | 两轮均正确 |
| Q05 | 可执行 | 正确 | 可执行 | 正确 | 两轮均正确 |
| Q06 | 可执行 | 正确 | 可执行 | 正确 | 两轮均正确 |
| Q07 | 可执行 | 正确 | 可执行 | 正确 | 两轮均正确 |
| Q08 | 可执行 | 正确 | 可执行 | 正确 | 两轮均正确 |
| Q09 | 可执行 | 正确 | 可执行 | 正确 | 两轮均正确 |
| Q10 | 可执行 | 正确 | 可执行 | 正确 | 两轮均正确 |
| Q11 | 可执行 | 错误 | 可执行 | 正确 | 纠错 |
| Q12 | 可执行 | 错误 | 可执行 | 正确 | 纠错 |

## 四、逐题详情

### Q01

**题面：** 在售且现价不超过12元的中杯有哪些？返回商品编号、品名、现价，按现价升序再按编号升序。

**变化结论：** 两轮均正确（第一轮：正确；第二轮：正确）

#### 第一轮（v1）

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

#### 第二轮（v2）

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：筛选逻辑和排序与首轮一致，四款中杯符合条件。

查询 SQL：

```sql
SELECT product_id, name, unit_price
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

### Q02

**题面：** 哪些原料可用量低于安全线？返回原料编号、名称、可用量、缺口（达到安全线还差多少），按编号排序。

**变化结论：** 两轮均正确（第一轮：正确；第二轮：正确）

#### 第一轮（v1）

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

#### 第二轮（v2）

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：可用量与缺口公式正确。仅缺货量的别名变化，红豆缺 400 克。

查询 SQL：

```sql
SELECT
    material_id,
    name,
    stock_qty - reserved_qty AS available_qty,
    safety_stock - (stock_qty - reserved_qty) AS shortage
FROM item_material
WHERE stock_qty - reserved_qty < safety_stock
ORDER BY material_id;
```

查询结果：

| material_id | name | available_qty | shortage |
| --- | --- | --- | --- |
| M0000008 | 红豆 | 600.0 | 400.0 |

预期结果：

| 原料编号 | 名称 | 可用量 | 缺口 |
| --- | --- | --- | --- |
| M0000008 | 红豆 | 600 | 400 |

### Q03

**题面：** 哪些在售商品单价高于全部在售商品平均单价？返回商品编号、单价，按编号升序。

**变化结论：** 两轮均正确（第一轮：正确；第二轮：正确）

#### 第一轮（v1）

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

#### 第二轮（v2）

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：保留全体在售商品的标量均值，返回 3 款高于 11.60 元的商品。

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

### Q04

**题面：** 2026年9月16日各渠道分别有多少有效订单、实收多少元？返回渠道、订单数、实收，按渠道升序。

**变化结论：** 两轮均正确（第一轮：正确；第二轮：正确）

#### 第一轮（v1）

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

#### 第二轮（v2）

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：先筛有效订单再按渠道汇总，订单头一行一单，可以直接 COUNT(*)。

查询 SQL：

```sql
WITH valid_orders AS (
    SELECT order_id, channel, total_amount
    FROM shop_order
    WHERE order_status IN ('PAID', 'MAKING', 'COMPLETED')
      AND created_at >= '2026-09-16'
      AND created_at < '2026-09-17'
)
SELECT channel,
       COUNT(*) AS order_count,
       SUM(total_amount) AS revenue
FROM valid_orders
GROUP BY channel
ORDER BY channel ASC;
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

### Q05

**题面：** 2026年9月16日中午12点起至14点前的有效订单买了哪些商品？返回订单号、行号、品名、规格、杯数，按单号及行号升序。

**变化结论：** 两轮均正确（第一轮：正确；第二轮：正确）

#### 第一轮（v1）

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

#### 第二轮（v2）

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：按订单号、商品编号连接，时间为 12 点至 14 点的左闭右开区间，返回三行。

查询 SQL：

```sql
SELECT
    o.order_id,
    oi.item_line,
    p.name,
    p.size,
    oi.qty
FROM shop_order AS o
INNER JOIN order_item AS oi
    ON oi.order_id = o.order_id
INNER JOIN item_product AS p
    ON p.product_id = oi.product_id
WHERE o.created_at >= '2026-09-16 12:00:00'
  AND o.created_at < '2026-09-16 14:00:00'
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

### Q06

**题面：** 2026年9月16日当天所有有效订单中，单笔实收严格高于当天有效订单平均实收的订单有哪些？返回订单号、实收，按单号升序。

**变化结论：** 两轮均正确（第一轮：正确；第二轮：正确）

#### 第一轮（v1）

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

#### 第二轮（v2）

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：在同一批有效订单上求均值 24.75 元，只返回实收 34 元的订单。

查询 SQL：

```sql
WITH valid_orders AS (
    SELECT order_id, total_amount
    FROM shop_order
    WHERE order_status IN ('PAID', 'MAKING', 'COMPLETED')
      AND created_at >= '2026-09-16'
      AND created_at < '2026-09-17'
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

### Q07

**题面：** 2026年9月16日上午（12点前）柜台未售出的在售商品有哪些？只算有效订单。返回商品编号、品名、规格，按编号升序。

**变化结论：** 两轮均正确（第一轮：正确；第二轮：正确）

#### 第一轮（v1）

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

#### 第二轮（v2）

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：对已售集合左连后筛空键，等价于首轮反连接，保留布丁奶茶中杯。

查询 SQL：

```sql
WITH sold AS (
    SELECT DISTINCT oi.product_id
    FROM shop_order o
    JOIN order_item oi ON oi.order_id = o.order_id
    WHERE o.channel = 'COUNTER'
      AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
      AND o.created_at >= '2026-09-16 00:00:00'
      AND o.created_at < '2026-09-16 12:00:00'
)
SELECT p.product_id, p.name, p.size
FROM item_product p
LEFT JOIN sold s ON s.product_id = p.product_id
WHERE p.sale_status = 'ON_SALE'
  AND s.product_id IS NULL
ORDER BY p.product_id ASC;
```

查询结果：

| product_id | name | size |
| --- | --- | --- |
| P0000005 | 布丁奶茶 | MEDIUM |

预期结果：

| 商品编号 | 品名 | 规格 |
| --- | --- | --- |
| P0000005 | 布丁奶茶 | MEDIUM |

### Q08

**题面：** 2026年9月16日分渠道统计有效订单的平均每单杯数（保留两位小数），返回渠道、平均每单杯数，按渠道升序。

**变化结论：** 两轮均正确（第一轮：正确；第二轮：正确）

#### 第一轮（v1）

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

#### 第二轮（v2）

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：每单一行再按渠道求小数均值，保留两位小数。柜台 2.33 杯，平台 2.00 杯。

查询 SQL：

```sql
WITH valid_orders AS (
    SELECT order_id, channel
    FROM shop_order
    WHERE order_status IN ('PAID', 'MAKING', 'COMPLETED')
      AND created_at >= '2026-09-16'
      AND created_at < '2026-09-17'
),
order_cups AS (
    SELECT oi.order_id, SUM(oi.qty) AS cups
    FROM order_item oi
    JOIN valid_orders vo ON vo.order_id = oi.order_id
    GROUP BY oi.order_id
)
SELECT vo.channel,
       CAST(AVG(CAST(ISNULL(oc.cups, 0) AS decimal(10,2))) AS decimal(10,2)) AS avg_cups_per_order
FROM valid_orders vo
LEFT JOIN order_cups oc ON oc.order_id = vo.order_id
GROUP BY vo.channel
ORDER BY vo.channel ASC;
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

### Q09

**题面：** 2026年9月16日按商品统计有效销量，列出销量排名前两名的商品，采用竞赛排名（并列跳号），保留并列。返回名次、商品编号、杯数，按名次和商品编号升序。

**变化结论：** 两轮均正确（第一轮：正确；第二轮：正确）

#### 第一轮（v1）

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

#### 第二轮（v2）

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：RANK 只按杯数计算，编号仅用于最终排序。两款各 3 杯并列第一。

查询 SQL：

```sql
WITH valid_items AS (
    SELECT oi.product_id, SUM(oi.qty) AS cups
    FROM shop_order o
    JOIN order_item oi ON oi.order_id = o.order_id
    WHERE o.created_at >= '2026-09-16'
      AND o.created_at < '2026-09-17'
      AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    GROUP BY oi.product_id
),
ranked AS (
    SELECT RANK() OVER (ORDER BY cups DESC) AS rnk,
           product_id,
           cups
    FROM valid_items
)
SELECT rnk, product_id, cups
FROM ranked
WHERE rnk <= 2
ORDER BY rnk, product_id;
```

查询结果：

| rnk | product_id | cups |
| --- | --- | --- |
| 1 | P0000001 | 3 |
| 1 | P0000003 | 3 |

预期结果：

| 名次 | 商品编号 | 杯数 |
| --- | --- | --- |
| 1 | P0000001 | 3 |
| 1 | P0000003 | 3 |

### Q10

**题面：** 2026年9月15日至17日每天有效订单的实收和杯数分别是多少？没生意的日期也显示零。返回日期、实收、杯数，按日期升序。

**变化结论：** 两轮均正确（第一轮：正确；第二轮：正确）

#### 第一轮（v1）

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

#### 第二轮（v2）

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：显式列出三天，实收和杯数各自按日聚合，左连接后两端为零。

查询 SQL：

```sql
WITH dates AS (
    SELECT CAST('2026-09-15' AS date) AS biz_date
    UNION ALL SELECT CAST('2026-09-16' AS date)
    UNION ALL SELECT CAST('2026-09-17' AS date)
),
valid_orders AS (
    SELECT o.order_id, CAST(o.created_at AS date) AS biz_date, o.total_amount
    FROM shop_order o
    WHERE o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
      AND o.created_at >= '2026-09-15'
      AND o.created_at < '2026-09-18'
),
order_revenue AS (
    SELECT biz_date, SUM(total_amount) AS revenue
    FROM valid_orders
    GROUP BY biz_date
),
order_cups AS (
    SELECT CAST(o.created_at AS date) AS biz_date, SUM(oi.qty) AS cups
    FROM shop_order o
    JOIN order_item oi ON oi.order_id = o.order_id
    WHERE o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
      AND o.created_at >= '2026-09-15'
      AND o.created_at < '2026-09-18'
    GROUP BY CAST(o.created_at AS date)
)
SELECT d.biz_date AS 日期,
       ISNULL(r.revenue, 0) AS 实收,
       ISNULL(c.cups, 0) AS 杯数
FROM dates d
LEFT JOIN order_revenue r ON r.biz_date = d.biz_date
LEFT JOIN order_cups c ON c.biz_date = d.biz_date
ORDER BY d.biz_date;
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

### Q11

**题面：** 按2026年9月16日有效订单的基础配方估算各加料类原料的耗用量，另列顾客额外点选的加料份数。所有加料类原料都列出，没有的记零。返回原料编号、基础用量、额外份数，按编号升序。

**变化结论：** 纠错（第一轮：可执行但结果不符；第二轮：正确）

#### 第一轮（v1）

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

#### 第二轮（v2）

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：先筛有效订单，分别汇总基础用量和额外份数，再左连加料清单。珍珠、椰果、布丁分别为 130、25、30 克。

查询 SQL：

```sql
WITH valid_orders AS (
    SELECT order_id
    FROM shop_order
    WHERE created_at >= '2026-09-16'
      AND created_at < '2026-09-17'
      AND order_status IN ('PAID', 'MAKING', 'COMPLETED')
),
base_usage AS (
    SELECT r.material_id,
           SUM(oi.qty * r.qty) AS base_qty
    FROM valid_orders vo
    JOIN order_item oi ON oi.order_id = vo.order_id
    JOIN item_recipe r ON r.product_id = oi.product_id
    GROUP BY r.material_id
),
extra_addon AS (
    SELECT a.material_id,
           SUM(a.qty) AS addon_qty
    FROM valid_orders vo
    JOIN order_item_addon a ON a.order_id = vo.order_id
    GROUP BY a.material_id
)
SELECT m.material_id,
       ISNULL(b.base_qty, 0) AS base_qty,
       ISNULL(e.addon_qty, 0) AS addon_qty
FROM item_material m
LEFT JOIN base_usage b ON b.material_id = m.material_id
LEFT JOIN extra_addon e ON e.material_id = m.material_id
WHERE m.material_kind = 'ADDON'
ORDER BY m.material_id;
```

查询结果：

| material_id | base_qty | addon_qty |
| --- | --- | --- |
| M0000001 | 130.0 | 1 |
| M0000004 | 25.0 | 2 |
| M0000005 | 30.0 | 0 |

预期结果：

| 原料编号 | 基础用量 | 额外份数 |
| --- | --- | --- |
| M0000001 | 130 | 1 |
| M0000004 | 25 | 2 |
| M0000005 | 30 | 0 |

### Q12

**题面：** 2026年9月16日各渠道包含珍珠奶茶（任意规格）的有效订单中，分别有多少单、整单共实收多少、这些订单共卖出多少杯饮品（含其他品名）、其中珍珠奶茶有多少杯？返回渠道、订单数、实收、总杯数、珍珠奶茶杯数，按渠道升序。

**变化结论：** 纠错（第一轮：样本相符但同价订单测试失败；第二轮：正确）

#### 第一轮（v1）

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

#### 第二轮（v2）

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：按订单号分别汇总全部饮品和珍珠奶茶，再连接订单头。每单金额只加一次，同价订单也分别计入。

查询 SQL：

```sql
WITH valid_orders AS (
    SELECT order_id, channel, total_amount
    FROM shop_order
    WHERE created_at >= '2026-09-16'
      AND created_at < '2026-09-17'
      AND order_status IN ('PAID', 'MAKING', 'COMPLETED')
),
pearl_orders AS (
    SELECT DISTINCT oi.order_id
    FROM order_item oi
    JOIN item_product p ON p.product_id = oi.product_id
    JOIN valid_orders vo ON vo.order_id = oi.order_id
    WHERE p.name = N'珍珠奶茶'
),
order_cups AS (
    SELECT oi.order_id, SUM(oi.qty) AS total_cups
    FROM order_item oi
    JOIN pearl_orders po ON po.order_id = oi.order_id
    GROUP BY oi.order_id
),
pearl_cups AS (
    SELECT oi.order_id, SUM(oi.qty) AS pearl_cups
    FROM order_item oi
    JOIN item_product p ON p.product_id = oi.product_id
    JOIN pearl_orders po ON po.order_id = oi.order_id
    WHERE p.name = N'珍珠奶茶'
    GROUP BY oi.order_id
)
SELECT
    vo.channel,
    COUNT(DISTINCT vo.order_id) AS order_count,
    SUM(vo.total_amount) AS total_revenue,
    SUM(oc.total_cups) AS total_cups,
    SUM(pc.pearl_cups) AS pearl_cups
FROM valid_orders vo
JOIN pearl_orders po ON po.order_id = vo.order_id
JOIN order_cups oc ON oc.order_id = vo.order_id
JOIN pearl_cups pc ON pc.order_id = vo.order_id
GROUP BY vo.channel
ORDER BY vo.channel;
```

查询结果：

| channel | order_count | total_revenue | total_cups | pearl_cups |
| --- | --- | --- | --- | --- |
| COUNTER | 2 | 57.0 | 5 | 3 |
| PLATFORM | 1 | 24.0 | 2 | 1 |

预期结果：

| 渠道 | 订单数 | 实收 | 总杯数 | 珍珠奶茶杯数 |
| --- | --- | --- | --- | --- |
| COUNTER | 2 | 57 | 5 | 3 |
| PLATFORM | 1 | 24 | 2 | 1 |

## 五、说明

- 本报告未进行人工修改：两轮均保持模型原始 SQL 与执行结果，未对 SQL 或结果做人工改写。
- 每题“查询结果”来自输入 JSON 的 `rows` 字段，“预期结果”来自 `expected` 字段，“复核说明”来自 `note` 字段；`error` 非空表示该轮查询不可执行。
- 本文件由脚本根据输入 JSON 自动生成；重新运行脚本会覆盖本文件及各题展示页。
