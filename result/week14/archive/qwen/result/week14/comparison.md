# 第十四周两轮查询结果对照报告

> 由 `scripts/week14_report.py` 自动生成。
> 数据来源：`result/week14/v1/results.json`（第一轮）与 `result/week14/v2/results.json`（第二轮）。
> 人工修改：无。两轮原始 SQL、结果、预期与复核说明均直接取自输入 JSON，未作人工改写。

## 一、两轮统计

| 指标 | 第一轮（v1） | 第二轮（v2） |
| --- | ---: | ---: |
| 题目总数（分母） | 12 | 12 |
| 原始可执行数 | 5 | 3 |
| 与样本预期一致 | 2 | 2 |
| 原始正确数 | 1 | 2 |
| 原始可执行率 | 41.7% | 25.0% |
| 原始正确率 | 8.3% | 16.7% |
| 可执行但不符合题意 | 4 | 1 |
| 不可执行数（error 非空） | 7 | 9 |
| 人工修改数 | 0 | 0 |

> 每轮以全部 12 道题为分母。执行成功要求原始查询无报错。正确要求样本结果相符且满足题目全部条件。首轮 Q01 漏筛中杯，样本恰好一致，未计入正确数。

## 二、关键变化题号

- 由对变错（第一轮正确 → 第二轮错误）：Q04
- 纠错（第一轮错误 → 第二轮正确）：Q01、Q03
- 两轮均正确：无
- 两轮均错误：Q02、Q05、Q06、Q07、Q08、Q09、Q10、Q11、Q12

## 三、逐题对照总览

| 题号 | 第一轮可执行 | 第一轮正确 | 第二轮可执行 | 第二轮正确 | 变化 |
| --- | --- | --- | --- | --- | --- |
| Q01 | 可执行 | 错误 | 可执行 | 正确 | 纠错 |
| Q02 | 不可执行 | 错误 | 不可执行 | 错误 | 两轮均错误 |
| Q03 | 不可执行 | 错误 | 可执行 | 正确 | 纠错 |
| Q04 | 可执行 | 正确 | 不可执行 | 错误 | 由对变错 |
| Q05 | 不可执行 | 错误 | 不可执行 | 错误 | 两轮均错误 |
| Q06 | 可执行 | 错误 | 不可执行 | 错误 | 两轮均错误 |
| Q07 | 可执行 | 错误 | 不可执行 | 错误 | 两轮均错误 |
| Q08 | 不可执行 | 错误 | 可执行 | 错误 | 两轮均错误 |
| Q09 | 可执行 | 错误 | 不可执行 | 错误 | 两轮均错误 |
| Q10 | 不可执行 | 错误 | 不可执行 | 错误 | 两轮均错误 |
| Q11 | 不可执行 | 错误 | 不可执行 | 错误 | 两轮均错误 |
| Q12 | 不可执行 | 错误 | 不可执行 | 错误 | 两轮均错误 |

## 四、逐题详情

### Q01

**题面：** 在售且现价不超过12元的中杯有哪些？返回商品编号、品名、现价，按现价升序再按编号升序。

**变化结论：** 纠错（第一轮：样本相符但遗漏条件；第二轮：正确）

#### 第一轮（v1）

- 可执行性：可执行
- 正确性：错误
- 错误信息：无
- 复核说明：漏筛 size='MEDIUM'。高价大杯被价格条件碰巧排除，样本一致仍判错。

查询 SQL：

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

查询结果：

| item_number | item_name | unit_price |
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
- 复核说明：补齐中杯条件，筛选、列顺序和两级排序正确。

查询 SQL：

```sql
SELECT p.product_id, p.name, p.unit_price
FROM item_product p
WHERE p.sale_status = 'ON_SALE'
  AND p.unit_price <= 12.00
  AND p.size = 'MEDIUM'
ORDER BY p.unit_price ASC, p.product_id ASC;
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

**变化结论：** 两轮均错误（第一轮：不可执行；第二轮：不可执行）

#### 第一轮（v1）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：列名 'SAFE_STOCK' 无效。 (207)
- 复核说明：误写 SAFE_STOCK，CTE 也未投影 safety_stock，还多输出实存和预占。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 原料编号 | 名称 | 可用量 | 缺口 |
| --- | --- | --- | --- |
| M0000008 | 红豆 | 600 | 400 |

#### 第二轮（v2）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：对象名 'product' 无效。 (208)
- 复核说明：编造 product、order_head 和明细原料列，忽略预占，缺口及筛选方向错误。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 原料编号 | 名称 | 可用量 | 缺口 |
| --- | --- | --- | --- |
| M0000008 | 红豆 | 600 | 400 |

### Q03

**题面：** 哪些在售商品单价高于全部在售商品平均单价？返回商品编号、单价，按编号升序。

**变化结论：** 纠错（第一轮：不可执行；第二轮：正确）

#### 第一轮（v1）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：子查询返回的值不止一个。当子查询跟随在 =、!=、<、<=、>、>= 之后，或子查询用作表达式时，这种情况是不允许的。 (512)
- 复核说明：按商品编号分组求均价导致标量子查询多行，应求全体在售商品的单一均价。

查询 SQL：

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

查询结果：

_（无结果行）_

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
- 复核说明：改为全部在售商品的标量均价，内外筛选均正确。

查询 SQL：

```sql
SELECT p.product_id, p.unit_price
FROM item_product p
WHERE p.sale_status = 'ON_SALE'
  AND p.unit_price > (SELECT AVG(unit_price) FROM item_product WHERE sale_status = 'ON_SALE')
ORDER BY p.product_id ASC;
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

**变化结论：** 由对变错（第一轮：正确；第二轮：不可执行）

#### 第一轮（v1）

- 可执行性：可执行
- 正确性：正确
- 错误信息：无
- 复核说明：订单头按渠道分组，状态、日期半开区间和整单金额正确。

查询 SQL：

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

查询结果：

| channel | order_count | total_revenue |
| --- | --- | --- |
| COUNTER | 3 | 75.0 |
| PLATFORM | 1 | 24.0 |

预期结果：

| 渠道 | 订单数 | 实收 |
| --- | --- | --- |
| COUNTER | 3 | 75 |
| PLATFORM | 1 | 24 |

#### 第二轮（v2）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：对象名 'shop_order_item' 无效。 (208)
- 复核说明：新增不存在的 shop_order_item 和 shop_product。按渠道统计整单无需关联明细，关联还会重复计款。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 渠道 | 订单数 | 实收 |
| --- | --- | --- |
| COUNTER | 3 | 75 |
| PLATFORM | 1 | 24 |

### Q05

**题面：** 2026年9月16日中午12点起至14点前的有效订单买了哪些商品？返回订单号、行号、品名、规格、杯数，按单号及行号升序。

**变化结论：** 两轮均错误（第一轮：不可执行；第二轮：不可执行）

#### 第一轮（v1）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：列名 'name' 无效。 (207)
- 复核说明：CTE 将 name 改名后外层仍引用 name，多选商品编号，实际日期筛了全天。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 订单号 | 行号 | 品名 | 规格 | 杯数 |
| --- | --- | --- | --- | --- |
| 202609160003 | 1 | 四季春茶 | MEDIUM | 2 |
| 202609160004 | 1 | 布丁奶茶 | MEDIUM | 1 |
| 202609160004 | 2 | 珍珠奶茶 | MEDIUM | 1 |

#### 第二轮（v2）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：列名 'sale_status' 无效。 (207)
- 复核说明：在订单头查 sale_status、在明细查 order_status。仍筛全天并额外限制规格、行号和渠道。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 订单号 | 行号 | 品名 | 规格 | 杯数 |
| --- | --- | --- | --- | --- |
| 202609160003 | 1 | 四季春茶 | MEDIUM | 2 |
| 202609160004 | 1 | 布丁奶茶 | MEDIUM | 1 |
| 202609160004 | 2 | 珍珠奶茶 | MEDIUM | 1 |

### Q06

**题面：** 2026年9月16日当天所有有效订单中，单笔实收严格高于当天有效订单平均实收的订单有哪些？返回订单号、实收，按单号升序。

**变化结论：** 两轮均错误（第一轮：可执行但结果不符；第二轮：不可执行）

#### 第一轮（v1）

- 可执行性：可执行
- 正确性：错误
- 错误信息：无
- 复核说明：datetime2 等于日期只命中零点，漏掉当天全部有效单。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 订单号 | 实收 |
| --- | --- |
| 202609160001 | 34 |

#### 第二轮（v2）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：对象名 'shop_order_item' 无效。 (208)
- 复核说明：日期已改成半开区间，均价子查询合理，但虚构两表并添加了优惠等无关限制。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 订单号 | 实收 |
| --- | --- |
| 202609160001 | 34 |

### Q07

**题面：** 2026年9月16日上午（12点前）柜台未售出的在售商品有哪些？只算有效订单。返回商品编号、品名、规格，按编号升序。

**变化结论：** 两轮均错误（第一轮：可执行但结果不符；第二轮：不可执行）

#### 第一轮（v1）

- 可执行性：可执行
- 正确性：错误
- 错误信息：无
- 复核说明：商品编号误连订单号，缺明细、在售、渠道和当日下限，IN 不能表达未售出。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 商品编号 | 品名 | 规格 |
| --- | --- | --- |
| P0000005 | 布丁奶茶 | MEDIUM |

#### 第二轮（v2）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：列名 'order_status' 无效。 (207)
- 复核说明：改用了 NOT EXISTS，但状态列放错表，时间范围扩大为整天，在售条件应放在外层。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 商品编号 | 品名 | 规格 |
| --- | --- | --- |
| P0000005 | 布丁奶茶 | MEDIUM |

### Q08

**题面：** 2026年9月16日分渠道统计有效订单的平均每单杯数（保留两位小数），返回渠道、平均每单杯数，按渠道升序。

**变化结论：** 两轮均错误（第一轮：不可执行；第二轮：可执行但结果不符）

#### 第一轮（v1）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：列名 'qty' 无效。 (207)
- 复核说明：未连接明细就访问 qty，缺订单级聚合、外层分组和小数转换。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 渠道 | 平均每单杯数 |
| --- | --- |
| COUNTER | 2.33 |
| PLATFORM | 2 |

#### 第二轮（v2）

- 可执行性：可执行
- 正确性：错误
- 错误信息：无
- 复核说明：明细整数 AVG 再除行数乘 100 并非每单杯数。额外使用题外商品表，先按单求和再求小数均值才对。

查询 SQL：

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

查询结果：

| channel | avg_per_order |
| --- | --- |
| COUNTER | 20.0 |
| PLATFORM | 50.0 |

预期结果：

| 渠道 | 平均每单杯数 |
| --- | --- |
| COUNTER | 2.33 |
| PLATFORM | 2 |

### Q09

**题面：** 2026年9月16日按商品统计有效销量，列出销量排名前两名的商品，采用竞赛排名（并列跳号），保留并列。返回名次、商品编号、杯数，按名次和商品编号升序。

**变化结论：** 两轮均错误（第一轮：可执行但结果不符；第二轮：不可执行）

#### 第一轮（v1）

- 可执行性：可执行
- 正确性：错误
- 错误信息：无
- 复核说明：ROW_NUMBER 拆散并列，缺日期上限和前两名过滤，跨入 2099 年测试单。

查询 SQL：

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

查询结果：

| rank | product_id | sales |
| --- | --- | --- |
| 1 | P0000001 | 5 |
| 2 | P0000003 | 5 |
| 3 | P0000002 | 1 |
| 4 | P0000004 | 1 |
| 5 | P0000005 | 1 |

预期结果：

| 名次 | 商品编号 | 杯数 |
| --- | --- | --- |
| 1 | P0000001 | 3 |
| 1 | P0000003 | 3 |

#### 第二轮（v2）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：列名 'product_id' 不明确。 (209)
- 复核说明：已用 RANK，但按订单与商品分组，未限前两名，增加中杯限制，ORDER BY product_id 有歧义。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 名次 | 商品编号 | 杯数 |
| --- | --- | --- |
| 1 | P0000001 | 3 |
| 1 | P0000003 | 3 |

### Q10

**题面：** 2026年9月15日至17日每天有效订单的实收和杯数分别是多少？没生意的日期也显示零。返回日期、实收、杯数，按日期升序。

**变化结论：** 两轮均错误（第一轮：不可执行；第二轮：不可执行）

#### 第一轮（v1）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：列名 'qty' 无效。 (207)
- 复核说明：订单头没有 qty，按时刻聚合且缺日期骨架，末日日间也被排除。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 日期 | 实收 | 杯数 |
| --- | --- | --- |
| 2026-09-15 | 0 | 0 |
| 2026-09-16 | 99 | 9 |
| 2026-09-17 | 0 | 0 |

#### 第二轮（v2）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：'date_part' 不是可以识别的 内置函数名称。 (195)
- 复核说明：使用非 SQL Server 的 date_part，缺日期补零，按订单分组，现价乘杯数不等于实收。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 日期 | 实收 | 杯数 |
| --- | --- | --- |
| 2026-09-15 | 0 | 0 |
| 2026-09-16 | 99 | 9 |
| 2026-09-17 | 0 | 0 |

### Q11

**题面：** 按2026年9月16日有效订单的基础配方估算各加料类原料的耗用量，另列顾客额外点选的加料份数。所有加料类原料都列出，没有的记零。返回原料编号、基础用量、额外份数，按编号升序。

**变化结论：** 两轮均错误（第一轮：不可执行；第二轮：不可执行）

#### 第一轮（v1）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：列名 'channel' 无效。 (207)
- 复核说明：加料 CTE 有非分组列，明细误取订单字段，缺配方、日期与正确的分组连接。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 原料编号 | 基础用量 | 额外份数 |
| --- | --- | --- |
| M0000001 | 130 | 1 |
| M0000004 | 25 | 2 |
| M0000005 | 30 | 0 |

#### 第二轮（v2）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：列名 'material_id' 无效。 (207)
- 复核说明：明细没有 material_id，商品编号误连原料，误用价格估算用量，OR 还会放行全部平台单。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 原料编号 | 基础用量 | 额外份数 |
| --- | --- | --- |
| M0000001 | 130 | 1 |
| M0000004 | 25 | 2 |
| M0000005 | 30 | 0 |

### Q12

**题面：** 2026年9月16日各渠道包含珍珠奶茶（任意规格）的有效订单中，分别有多少单、整单共实收多少、这些订单共卖出多少杯饮品（含其他品名）、其中珍珠奶茶有多少杯？返回渠道、订单数、实收、总杯数、珍珠奶茶杯数，按渠道升序。

**变化结论：** 两轮均错误（第一轮：不可执行；第二轮：不可执行）

#### 第一轮（v1）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：列名 'size' 无效。 (207)
- 复核说明：外层别名 i 越界，品名子查询可返回两个规格，连接明细后会重复累加整单金额且未筛目标订单。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 渠道 | 订单数 | 实收 | 总杯数 | 珍珠奶茶杯数 |
| --- | --- | --- | --- | --- |
| COUNTER | 2 | 57 | 5 | 3 |
| PLATFORM | 1 | 24 | 2 | 1 |

#### 第二轮（v2）

- 可执行性：不可执行
- 正确性：错误
- 错误信息：列名 'sale_status' 无效。 (207)
- 复核说明：订单状态、金额和在售字段归属错误。WHERE 先筛品名会漏掉同单其他饮品，COUNT(*) 也不能代替订单数。

查询 SQL：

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

查询结果：

_（无结果行）_

预期结果：

| 渠道 | 订单数 | 实收 | 总杯数 | 珍珠奶茶杯数 |
| --- | --- | --- | --- | --- |
| COUNTER | 2 | 57 | 5 | 3 |
| PLATFORM | 1 | 24 | 2 | 1 |

## 五、说明

- 本报告未进行人工修改：两轮均保持模型原始 SQL 与执行结果，未对 SQL 或结果做人工改写。
- 每题“查询结果”来自输入 JSON 的 `rows` 字段，“预期结果”来自 `expected` 字段，“复核说明”来自 `note` 字段；`error` 非空表示该轮查询不可执行。
- 本文件由脚本根据输入 JSON 自动生成；重新运行脚本会覆盖本文件及各题展示页。
