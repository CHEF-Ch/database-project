WITH valid_orders AS (
    SELECT order_id, channel, total_amount
    FROM shop_order
    WHERE created_at >= '2026-09-16'
      AND created_at < '2026-09-17'
      AND order_status IN ('PAID', 'MAKING', 'COMPLETED')
),
pearl_orders AS (
    SELECT DISTINCT oi.order_id
    FROM order_item oi
    JOIN item_product p ON p.product_id = oi.product_id
    JOIN valid_orders vo ON vo.order_id = oi.order_id
    WHERE p.name = N'珍珠奶茶'
),
order_cups AS (
    SELECT oi.order_id, SUM(oi.qty) AS total_cups
    FROM order_item oi
    JOIN pearl_orders po ON po.order_id = oi.order_id
    GROUP BY oi.order_id
),
pearl_cups AS (
    SELECT oi.order_id, SUM(oi.qty) AS pearl_cups
    FROM order_item oi
    JOIN item_product p ON p.product_id = oi.product_id
    JOIN pearl_orders po ON po.order_id = oi.order_id
    WHERE p.name = N'珍珠奶茶'
    GROUP BY oi.order_id
)
SELECT
    vo.channel,
    COUNT(DISTINCT vo.order_id) AS order_count,
    SUM(vo.total_amount) AS total_revenue,
    SUM(oc.total_cups) AS total_cups,
    SUM(pc.pearl_cups) AS pearl_cups
FROM valid_orders vo
JOIN pearl_orders po ON po.order_id = vo.order_id
JOIN order_cups oc ON oc.order_id = vo.order_id
JOIN pearl_cups pc ON pc.order_id = vo.order_id
GROUP BY vo.channel
ORDER BY vo.channel;