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