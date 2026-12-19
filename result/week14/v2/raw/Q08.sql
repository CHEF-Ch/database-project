WITH valid_orders AS (
    SELECT order_id, channel
    FROM shop_order
    WHERE order_status IN ('PAID', 'MAKING', 'COMPLETED')
      AND created_at >= '2026-09-16'
      AND created_at < '2026-09-17'
),
order_cups AS (
    SELECT oi.order_id, SUM(oi.qty) AS cups
    FROM order_item oi
    JOIN valid_orders vo ON vo.order_id = oi.order_id
    GROUP BY oi.order_id
)
SELECT vo.channel,
       CAST(AVG(CAST(ISNULL(oc.cups, 0) AS decimal(10,2))) AS decimal(10,2)) AS avg_cups_per_order
FROM valid_orders vo
LEFT JOIN order_cups oc ON oc.order_id = vo.order_id
GROUP BY vo.channel
ORDER BY vo.channel ASC;