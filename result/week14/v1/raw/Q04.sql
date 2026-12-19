SELECT
    o.channel,
    COUNT(DISTINCT o.order_id) AS order_count,
    SUM(o.total_amount) AS revenue
FROM shop_order AS o
WHERE o.created_at >= '2026-09-16'
  AND o.created_at < '2026-09-17'
  AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
GROUP BY o.channel
ORDER BY o.channel ASC;