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