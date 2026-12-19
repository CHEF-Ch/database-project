WITH valid_orders AS (
    SELECT o.order_id, o.channel, o.total_amount
    FROM shop_order o
    WHERE o.created_at >= '2026-09-16'
      AND o.created_at < '2026-09-17'
      AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
),
orders_with_pearl AS (
    SELECT DISTINCT oi.order_id
    FROM order_item oi
    JOIN item_product p ON p.product_id = oi.product_id
    WHERE p.name = N'珍珠奶茶'
),
target_orders AS (
    SELECT vo.order_id, vo.channel, vo.total_amount
    FROM valid_orders vo
    JOIN orders_with_pearl op ON op.order_id = vo.order_id
)
SELECT
    t.channel AS 渠道,
    COUNT(DISTINCT t.order_id) AS 订单数,
    SUM(DISTINCT t.total_amount) AS 实收,
    SUM(oi.qty) AS 总杯数,
    SUM(CASE WHEN p.name = N'珍珠奶茶' THEN oi.qty ELSE 0 END) AS 珍珠奶茶杯数
FROM target_orders t
JOIN order_item oi ON oi.order_id = t.order_id
JOIN item_product p ON p.product_id = oi.product_id
GROUP BY t.channel
ORDER BY t.channel ASC;