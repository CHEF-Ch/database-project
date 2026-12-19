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