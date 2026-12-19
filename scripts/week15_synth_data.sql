-- 第十五周 | scripts/week15_dataset.py 在空白实验库的单个事务中调用。
-- 预置员工、原料、商品、配方。SHA2_256 输入为固定种子、字段名和业务键。
SET NOCOUNT ON;
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;

IF DB_NAME() <> N'MilkTeaShop_week15_synthetic' OR @@TRANCOUNT = 0
    THROW 51101, N'仅允许在第十五周专用库的显式事务中装载。', 1;
IF EXISTS (SELECT 1 FROM dbo.shop_order) OR EXISTS (SELECT 1 FROM dbo.order_item)
    OR EXISTS (SELECT 1 FROM dbo.inv_stock_log) OR OBJECT_ID(N'dbo.week15_inventory') IS NOT NULL
    OR OBJECT_ID(N'dbo.week15_calendar') IS NOT NULL
    THROW 51102, N'实验库已有业务数据，拒绝覆盖。', 1;

-- 1. 用周一作锚点，计算结果不依赖会话 DATEFIRST。
CREATE TABLE dbo.week15_calendar (
    sales_date date NOT NULL PRIMARY KEY,
    weekday_no int NOT NULL,
    is_weekend bit NOT NULL,
    is_holiday bit NOT NULL,
    is_workday bit NOT NULL
);

;WITH seq AS (
    SELECT 0 AS i
    UNION ALL
    SELECT i + 1 FROM seq WHERE i < 89
),
day_base AS (
    SELECT
        DATEADD(day, s.i, CAST('2026-09-15' AS date)) AS sales_date,
        (DATEDIFF(day, CAST('1900-01-01' AS date),
                  DATEADD(day, s.i, CAST('2026-09-15' AS date))) % 7) + 1 AS weekday_no
    FROM seq AS s
),
day_flag AS (
    SELECT
        b.sales_date,
        b.weekday_no,
        CASE WHEN b.weekday_no IN (6, 7) THEN 1 ELSE 0 END AS is_weekend,
        CASE
            WHEN b.sales_date BETWEEN CAST('2026-09-25' AS date) AND CAST('2026-09-27' AS date) THEN 1
            WHEN b.sales_date BETWEEN CAST('2026-10-01' AS date) AND CAST('2026-10-07' AS date) THEN 1
            ELSE 0
        END AS is_holiday
    FROM day_base AS b
)
INSERT INTO dbo.week15_calendar (sales_date, weekday_no, is_weekend, is_holiday, is_workday)
SELECT
    f.sales_date,
    f.weekday_no,
    f.is_weekend,
    f.is_holiday,
    CASE
        WHEN f.is_holiday = 1 THEN 0
        WHEN f.sales_date IN (CAST('2026-09-20' AS date), CAST('2026-10-10' AS date)) THEN 1
        WHEN f.is_weekend = 1 THEN 0
        ELSE 1
    END
FROM day_flag AS f
OPTION (MAXRECURSION 0);

/* ---------------------------------------------------------------------------
   2. 订单单头 dbo.shop_order
   ----------------------------------------------------------------------------
   日订单量 = 20 + 趋势(0/1/2) + 普通周末(8) 或 节假日(15) + 噪声(-2..+2)。
   状态：非末日只出现 COMPLETED / REFUNDED / CANCELLED；
         末日 1—2 单 PENDING、3—4 单 MAKING、5—6 单 PAID，另含取消与退款各 1 单。
   金额先置 0，待明细写入后由第 5 节按明细汇总回填，保证单头与明细一致。
   --------------------------------------------------------------------------- */

;WITH nums AS (
    SELECT n FROM (VALUES
        (1),(2),(3),(4),(5),(6),(7),(8),(9),(10),
        (11),(12),(13),(14),(15),(16),(17),(18),(19),(20),
        (21),(22),(23),(24),(25),(26),(27),(28),(29),(30),
        (31),(32),(33),(34),(35),(36),(37),(38),(39),(40)
    ) AS v(n)
),
days_base AS (
    SELECT
        c.sales_date,
        c.is_weekend,
        c.is_holiday,
        c.is_workday,
        ROW_NUMBER() OVER (ORDER BY c.sales_date) AS day_no
    FROM dbo.week15_calendar AS c
),
days AS (
    SELECT
        b.sales_date,
        b.day_no,
        20
        + CASE WHEN b.day_no <= 30 THEN 0 WHEN b.day_no <= 60 THEN 1 ELSE 2 END
        + CASE WHEN b.is_holiday = 1 THEN 15 WHEN b.is_workday = 0 THEN 8 ELSE 0 END
        + (CAST(SUBSTRING(HASHBYTES('SHA2_256',
              CONCAT('20261214|count|', CONVERT(varchar(10), b.sales_date, 120))), 1, 3) AS int) % 5) - 2
        AS order_count
    FROM days_base AS b
),
slots AS (
    SELECT
        d.sales_date,
        d.order_count,
        n.n AS slot_no,
        CONVERT(char(8), d.sales_date, 112) + RIGHT('0000' + CONVERT(varchar(4), n.n), 4) AS order_id
    FROM days AS d
    JOIN nums AS n ON n.n <= d.order_count
),
rnd AS (
    SELECT
        s.*,
        CAST(SUBSTRING(HASHBYTES('SHA2_256',
             CONCAT('20261214|status|', s.order_id)), 1, 3) AS int) AS hs,
        CAST(SUBSTRING(HASHBYTES('SHA2_256',
             CONCAT('20261214|time|', s.order_id)), 1, 3) AS int) AS ht
    FROM slots AS s
),
stat AS (
    SELECT
        r.*,
        CASE
            WHEN r.sales_date = CAST('2026-12-13' AS date) AND r.slot_no <= 2 THEN 'PENDING'
            WHEN r.sales_date = CAST('2026-12-13' AS date) AND r.slot_no <= 4 THEN 'MAKING'
            WHEN r.sales_date = CAST('2026-12-13' AS date) AND r.slot_no <= 6 THEN 'PAID'
            WHEN r.sales_date = CAST('2026-12-13' AS date) AND r.slot_no = 7 THEN 'CANCELLED'
            WHEN r.sales_date = CAST('2026-12-13' AS date) AND r.slot_no = 8 THEN 'REFUNDED'
            WHEN r.sales_date = CAST('2026-12-13' AS date) THEN 'COMPLETED'
            WHEN r.hs % 100 < 94 THEN 'COMPLETED'
            WHEN r.hs % 100 < 97 THEN 'REFUNDED'
            ELSE 'CANCELLED'
        END AS order_status
    FROM rnd AS r
),
timed AS (
    SELECT
        s.*,
        DATEADD(minute, 480 + (s.ht % 720), CAST(s.sales_date AS datetime2(0))) AS created_at
    FROM stat AS s
),
paid AS (
    SELECT
        t.*,
        CASE
            WHEN t.order_status IN ('PAID', 'MAKING', 'COMPLETED', 'REFUNDED')
            THEN DATEADD(minute, 2 + ((t.ht / 720) % 6), t.created_at)
        END AS paid_at
    FROM timed AS t
),
finished AS (
    SELECT
        p.*,
        CASE
            WHEN p.order_status IN ('COMPLETED', 'REFUNDED')
            THEN DATEADD(minute, 5 + ((p.ht / 4320) % 16), p.paid_at)
        END AS completed_at
    FROM paid AS p
)
INSERT INTO dbo.shop_order
(
    order_id, channel, order_mode, order_status, member_id, employee_id,
    item_subtotal, coupon_discount, total_amount, pay_method, pay_txn_no,
    created_at, paid_at, completed_at, refund_amount, refund_at
)
SELECT
    f.order_id,
    'COUNTER',
    CASE WHEN f.order_status IN ('PENDING','CANCELLED') THEN 'COUNTER_SELF'
         ELSE 'COUNTER_CASHIER' END,
    f.order_status, NULL, 'E0000001', 0, 0, 0,
    CASE WHEN f.paid_at IS NOT NULL THEN 'ONLINE' END,
    CASE WHEN f.paid_at IS NOT NULL THEN CONCAT('W15TXN', f.order_id) END,
    f.created_at,
    f.paid_at,
    f.completed_at,
    NULL,
    NULL
FROM finished AS f;

/* ---------------------------------------------------------------------------
   3. 订单明细 dbo.order_item
   ----------------------------------------------------------------------------
   · 行数 1—3 行；PENDING 单固定 1 行 1 杯，使末日预留量很小。
   · 杯数 1—3 杯；同一商品可多杯，同一订单可多明细。
   · 商品按固定基线抽样：P1 28%、P2 20%、P3 15%、P4 18%、P5 19%。
   · 两个强制样例：
       2026-10-20 的 P0000005：原始抽中后改投 P0000001，全天完全无单。
       2026-11-10 的 P0000004：原始抽中后改投 P0000005，全天只有无效订单
       （第 4 节再补两笔 CANCELLED 单），有效销量为 0。
   · 单价取 item_product.unit_price；杯型取商品当前杯型快照。
   --------------------------------------------------------------------------- */

;WITH nums AS (
    SELECT n FROM (VALUES (1),(2),(3),(4),(5),(6)) AS v(n)
),
ord AS (
    SELECT
        o.order_id,
        o.order_status,
        CAST(o.created_at AS date) AS sales_date,
        CAST(SUBSTRING(HASHBYTES('SHA2_256',
             CONCAT('20261214|lines|', o.order_id)), 1, 3) AS int) AS hl
    FROM dbo.shop_order AS o
),
lines AS (
    SELECT
        x.order_id,
        x.order_status,
        x.sales_date,
        n.n AS item_line
    FROM ord AS x
    JOIN nums AS n
      ON n.n <= CASE WHEN x.order_status = 'PENDING' THEN 1 ELSE 1 + (x.hl % 3) END
),
rnd AS (
    SELECT
        l.*,
        CAST(SUBSTRING(HASHBYTES('SHA2_256',
             CONCAT('20261214|prod|', l.order_id, '|', l.item_line)), 1, 3) AS int) AS hp,
        CAST(SUBSTRING(HASHBYTES('SHA2_256',
             CONCAT('20261214|qty|', l.order_id, '|', l.item_line)), 1, 3) AS int) AS hq,
        CAST(SUBSTRING(HASHBYTES('SHA2_256',
             CONCAT('20261214|sugar|', l.order_id, '|', l.item_line)), 1, 3) AS int) AS hsu,
        CAST(SUBSTRING(HASHBYTES('SHA2_256',
             CONCAT('20261214|ice|', l.order_id, '|', l.item_line)), 1, 3) AS int) AS hi,
        CAST(SUBSTRING(HASHBYTES('SHA2_256',
             CONCAT('20261214|temp|', l.order_id, '|', l.item_line)), 1, 3) AS int) AS hte
    FROM lines AS l
),
picked AS (
    SELECT
        r.*,
        CASE
            WHEN (r.hp % 100) < 28 THEN 'P0000001'
            WHEN (r.hp % 100) < 48 THEN 'P0000002'
            WHEN (r.hp % 100) < 63 THEN 'P0000003'
            WHEN (r.hp % 100) < 81 THEN 'P0000004'
            ELSE 'P0000005'
        END AS raw_product
    FROM rnd AS r
),
mapped AS (
    SELECT
        p.*,
        CASE
            WHEN p.sales_date = CAST('2026-10-20' AS date) AND p.raw_product = 'P0000005' THEN 'P0000001'
            WHEN p.sales_date = CAST('2026-11-10' AS date) AND p.raw_product = 'P0000004' THEN 'P0000005'
            ELSE p.raw_product
        END AS product_id
    FROM picked AS p
)
INSERT INTO dbo.order_item
(
    order_id, item_line, product_id, size,
    sugar_level, ice_level, temp_level, qty, unit_price
)
SELECT
    m.order_id,
    CAST(m.item_line AS smallint),
    m.product_id,
    ip.size,
    CASE m.hsu % 5
        WHEN 0 THEN 'FULL'
        WHEN 1 THEN 'SEVENTY'
        WHEN 2 THEN 'HALF'
        WHEN 3 THEN 'THIRTY'
        ELSE 'NONE'
    END,
    CASE m.hi % 3
        WHEN 0 THEN 'REGULAR'
        WHEN 1 THEN 'LESS'
        ELSE 'NONE'
    END,
    CASE WHEN m.hte % 100 < 30 THEN 'HOT' ELSE 'COLD' END,
    CASE WHEN m.order_status = 'PENDING' THEN 1 ELSE 1 + (m.hq % 3) END,
    ip.unit_price
FROM mapped AS m
JOIN dbo.item_product AS ip ON ip.product_id = m.product_id;

/* ---------------------------------------------------------------------------
   4. 强制“只有无效订单”的商品日：2026-11-10 的 P0000004
   ----------------------------------------------------------------------------
   第 3 节已把所有原始 P0000004 明细改投，这里补两笔 CANCELLED 单，
   使该商品日存在订单但没有任何有效销量。两笔单不占用正常槽位（0090/0091）。
   --------------------------------------------------------------------------- */

INSERT INTO dbo.shop_order
(
    order_id, channel, order_mode, order_status, member_id, employee_id,
    item_subtotal, coupon_discount, total_amount, pay_method, pay_txn_no,
    created_at, paid_at, completed_at, refund_amount, refund_at
)
SELECT
    v.order_id,
    'COUNTER',
    'COUNTER_SELF',
    'CANCELLED',
    NULL,
    (SELECT MIN(employee_id) FROM dbo.staff_employee),
    0, 0, 0,
    NULL,
    NULL,
    v.created_at,
    NULL, NULL, NULL, NULL
FROM (VALUES
    ('202611100090', CONVERT(datetime2(0), '2026-11-10 12:15:00', 120)),
    ('202611100091', CONVERT(datetime2(0), '2026-11-10 16:40:00', 120))
) AS v(order_id, created_at);

INSERT INTO dbo.order_item
(
    order_id, item_line, product_id, size,
    sugar_level, ice_level, temp_level, qty, unit_price
)
SELECT
    v.order_id,
    CAST(1 AS smallint),
    'P0000004',
    ip.size,
    'HALF',
    'LESS',
    'COLD',
    v.qty,
    ip.unit_price
FROM (VALUES
    ('202611100090', 1),
    ('202611100091', 2)
) AS v(order_id, qty)
JOIN dbo.item_product AS ip ON ip.product_id = 'P0000004';

/* ---------------------------------------------------------------------------
   5. 回填单头金额
   ----------------------------------------------------------------------------
   item_subtotal = Σ(明细杯数 × 单杯成交价)
   coupon_discount = 0（本数据集不使用券）
   total_amount = item_subtotal - coupon_discount
   REFUNDED 单 refund_amount = total_amount，refund_at = completed_at + 20 分钟。
   --------------------------------------------------------------------------- */

;WITH agg AS (
    SELECT
        oi.order_id,
        CAST(SUM(CAST(oi.qty AS decimal(10,2)) * oi.unit_price) AS decimal(10,2)) AS subtotal
    FROM dbo.order_item AS oi
    GROUP BY oi.order_id
)
UPDATE o
SET
    o.item_subtotal  = a.subtotal,
    o.total_amount   = a.subtotal,
    o.refund_amount  = CASE WHEN o.order_status = 'REFUNDED' THEN a.subtotal END,
    o.refund_at      = CASE
                           WHEN o.order_status = 'REFUNDED'
                           THEN DATEADD(minute, 20,
                                ISNULL(o.completed_at, ISNULL(o.paid_at, o.created_at)))
                       END
FROM dbo.shop_order AS o
JOIN agg AS a ON a.order_id = o.order_id;

/* ---------------------------------------------------------------------------
   6. 库存流水 dbo.week15_inventory
   ----------------------------------------------------------------------------
   · 逐日、逐原料一行，组合主键 (sales_date, material_id)。
   · 用料口径：PAID / MAKING / COMPLETED / REFUNDED 均扣料（已支付含退款已制作）。
     PENDING 不扣料，只计入 item_material.reserved_qty；CANCELLED 不扣料。
   · 首日 opening_qty = item_material.stock_qty（种子库存）。
   · 每日先算 net = opening - used；若 net < safety_stock，则 inbound 补足到安全库存，
     closing = net + inbound。次日 opening = 前一日 closing，逐日期初衔接。
   · 因此任何一天 closing_qty 都不会为负，且库存不足时一定出现补货。
   --------------------------------------------------------------------------- */

IF OBJECT_ID(N'dbo.week15_inventory', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.week15_inventory
    (
        sales_date   DATE          NOT NULL,
        material_id  CHAR(8)       NOT NULL,
        opening_qty  DECIMAL(14,2) NOT NULL,
        inbound_qty  DECIMAL(14,2) NOT NULL,
        used_qty     DECIMAL(14,2) NOT NULL,
        closing_qty  DECIMAL(14,2) NOT NULL,
        CONSTRAINT PK_week15_inventory PRIMARY KEY (sales_date, material_id),
        CONSTRAINT FK_week15_inventory_item_material
            FOREIGN KEY (material_id) REFERENCES dbo.item_material (material_id)
    );
END;

;WITH usage_daily AS (
    SELECT
        CAST(o.created_at AS date) AS sales_date,
        r.material_id,
        CAST(SUM(CAST(oi.qty AS decimal(14,2)) * r.qty) AS decimal(14,2)) AS used_qty
    FROM dbo.shop_order AS o
    JOIN dbo.order_item AS oi ON oi.order_id = o.order_id
    JOIN dbo.item_recipe AS r ON r.product_id = oi.product_id
    WHERE o.order_status IN ('PAID', 'MAKING', 'COMPLETED', 'REFUNDED')
    GROUP BY CAST(o.created_at AS date), r.material_id
),
-- 每日补至安全库存。因耗用非负，可从累计耗用直接求每日结存。
balances AS (
    SELECT c.sales_date, m.material_id, m.stock_qty, m.safety_stock,
           ISNULL(u.used_qty, 0) AS used_qty,
           m.stock_qty - SUM(ISNULL(u.used_qty, 0)) OVER (
               PARTITION BY m.material_id ORDER BY c.sales_date ROWS UNBOUNDED PRECEDING
           ) AS without_supply
    FROM dbo.week15_calendar AS c CROSS JOIN dbo.item_material AS m
    LEFT JOIN usage_daily AS u ON u.sales_date = c.sales_date AND u.material_id = m.material_id
),
closing AS (
    SELECT sales_date, material_id, stock_qty, used_qty,
           CAST(CASE WHEN without_supply < safety_stock THEN safety_stock
                     ELSE without_supply END AS decimal(14,2)) AS closing_qty
    FROM balances
),
movement AS (
    SELECT *, LAG(closing_qty, 1, stock_qty) OVER (
                  PARTITION BY material_id ORDER BY sales_date
              ) AS opening_qty
    FROM closing
)
INSERT INTO dbo.week15_inventory
    (sales_date, material_id, opening_qty, inbound_qty, used_qty, closing_qty)
SELECT sales_date, material_id, opening_qty, closing_qty + used_qty - opening_qty,
       used_qty, closing_qty
FROM movement;

-- 7. 同步末日期末库存和待支付订单的预占量。
;WITH pending AS (
    SELECT
        r.material_id,
        CAST(SUM(CAST(oi.qty AS decimal(14,2)) * r.qty) AS decimal(14,2)) AS reserved_qty
    FROM dbo.shop_order AS o
    JOIN dbo.order_item AS oi ON oi.order_id = o.order_id
    JOIN dbo.item_recipe AS r ON r.product_id = oi.product_id
    WHERE o.order_status = 'PENDING'
    GROUP BY r.material_id
),
last_inv AS (
    SELECT material_id, closing_qty
    FROM dbo.week15_inventory
    WHERE sales_date = CAST('2026-12-13' AS date)
)
UPDATE m
SET
    m.stock_qty    = li.closing_qty,
    m.reserved_qty = ISNULL(p.reserved_qty, 0)
FROM dbo.item_material AS m
JOIN last_inv AS li ON li.material_id = m.material_id
LEFT JOIN pending AS p ON p.material_id = m.material_id;

/* ---------------------------------------------------------------------------
   8. 生成结果自检（全部通过才允许外部提交）
   --------------------------------------------------------------------------- */

-- 逐商品日、库存连续性、日历、状态分布及金额另由 Python 独立复核。
/* 8.1 金额、单价与时间一致性 */
IF EXISTS (
    SELECT 1
    FROM dbo.shop_order AS o
    WHERE o.item_subtotal <> ISNULL((
              SELECT SUM(CAST(oi.qty AS decimal(10,2)) * oi.unit_price)
              FROM dbo.order_item AS oi
              WHERE oi.order_id = o.order_id
          ), 0)
       OR o.total_amount <> o.item_subtotal - o.coupon_discount
)
BEGIN
    THROW 51133, N'订单单头金额与明细汇总不一致。', 1;
END;

IF EXISTS (
    SELECT 1
    FROM dbo.order_item AS oi
    JOIN dbo.item_product AS p ON p.product_id = oi.product_id
    WHERE oi.unit_price <> p.unit_price
       OR oi.size <> p.size
)
BEGIN
    THROW 51134, N'订单明细的单价或杯型快照与商品表不一致。', 1;
END;

IF EXISTS (
    SELECT 1
    FROM dbo.shop_order
    WHERE (paid_at IS NOT NULL AND paid_at < created_at)
       OR (completed_at IS NOT NULL AND completed_at < ISNULL(paid_at, created_at))
       OR (refund_at IS NOT NULL AND refund_at < ISNULL(completed_at, ISNULL(paid_at, created_at)))
)
BEGIN
    THROW 51135, N'订单时间顺序不一致（created_at / paid_at / completed_at / refund_at）。', 1;
END;

/* 8.2 状态与支付/退款字段的对应关系 */
IF EXISTS (
    SELECT 1
    FROM dbo.shop_order
    WHERE (order_status IN ('PENDING', 'CANCELLED')
           AND (pay_method IS NOT NULL OR paid_at IS NOT NULL OR pay_txn_no IS NOT NULL
                OR completed_at IS NOT NULL OR refund_amount IS NOT NULL OR refund_at IS NOT NULL))
       OR (order_status IN ('PAID', 'MAKING', 'COMPLETED', 'REFUNDED')
           AND (pay_method IS NULL OR paid_at IS NULL OR pay_txn_no IS NULL))
       OR (order_status IN ('PENDING', 'CANCELLED', 'PAID', 'MAKING')
           AND completed_at IS NOT NULL)
       OR (order_status IN ('COMPLETED', 'REFUNDED') AND completed_at IS NULL)
       OR (order_status = 'REFUNDED'
           AND (refund_amount IS NULL OR refund_at IS NULL OR refund_amount <> total_amount))
       OR (order_status <> 'REFUNDED'
           AND (refund_amount IS NOT NULL OR refund_at IS NOT NULL))
)
BEGIN
    THROW 51136, N'订单状态与支付/完成/退款字段不匹配。', 1;
END;

/* 8.3 两个强制样例 */
IF EXISTS (
    SELECT 1
    FROM dbo.shop_order AS o
    JOIN dbo.order_item AS oi ON oi.order_id = o.order_id
    WHERE CAST(o.created_at AS date) = CAST('2026-10-20' AS date)
      AND oi.product_id = 'P0000005'
)
BEGIN
    THROW 51137, N'2026-10-20 的 P0000005 应为完全无单商品日。', 1;
END;

IF NOT EXISTS (
    SELECT 1
    FROM dbo.shop_order AS o
    JOIN dbo.order_item AS oi ON oi.order_id = o.order_id
    WHERE CAST(o.created_at AS date) = CAST('2026-11-10' AS date)
      AND oi.product_id = 'P0000004'
)
BEGIN
    THROW 51138, N'2026-11-10 的 P0000004 应存在无效订单样例。', 1;
END;

IF EXISTS (
    SELECT 1
    FROM dbo.shop_order AS o
    JOIN dbo.order_item AS oi ON oi.order_id = o.order_id
    WHERE CAST(o.created_at AS date) = CAST('2026-11-10' AS date)
      AND oi.product_id = 'P0000004'
      AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
)
BEGIN
    THROW 51139, N'2026-11-10 的 P0000004 不应存在有效订单（应只有无效订单）。', 1;
END;
