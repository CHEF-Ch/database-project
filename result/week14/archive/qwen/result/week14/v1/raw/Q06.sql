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