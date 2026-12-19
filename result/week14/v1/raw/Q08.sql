WITH order_cups AS (
    SELECT
        o.order_id,
        o.channel,
        SUM(oi.qty) AS total_cups
    FROM shop_order AS o
    JOIN order_item AS oi
        ON oi.order_id = o.order_id
    WHERE o.created_at >= '2026-09-16'
      AND o.created_at < '2026-09-17'
      AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    GROUP BY o.order_id, o.channel
)
SELECT
    channel,
    CAST(AVG(CAST(total_cups AS decimal(10, 2))) AS decimal(10, 2)) AS avg_cups_per_order
FROM order_cups
GROUP BY channel
ORDER BY channel ASC;