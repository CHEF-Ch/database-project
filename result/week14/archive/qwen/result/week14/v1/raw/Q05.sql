WITH EffectiveOrders AS (
    SELECT 
        o.order_id,
        o.channel,
        o.created_at,
        o.order_status,
        oi.item_line,
        ip.product_id,
        ip.name AS item_name,
        ip.size AS size,
        oi.qty AS cup_count
    FROM shop_order o
    JOIN order_item oi ON o.order_id = oi.order_id
    JOIN item_product ip ON oi.product_id = ip.product_id
    WHERE o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17'  -- 2026年9月16日中午12点起至14点前
      AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    AND oi.item_line > 0
)
SELECT 
    order_id,
    item_line,
    product_id,
    name,
    size,
    cup_count
FROM EffectiveOrders
ORDER BY order_id, item_line;