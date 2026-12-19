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