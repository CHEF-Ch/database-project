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