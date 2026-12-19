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