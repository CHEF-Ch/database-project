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