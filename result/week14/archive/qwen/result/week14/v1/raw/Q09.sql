WITH EffectiveOrders AS (
    SELECT 
        o.order_id,
        o.channel,
        o.created_at,
        o.order_status,
        o.item_subtotal,
        o.coupon_discount,
        o.total_amount,
        oi.product_id,
        oi.qty,
        oi.unit_price
    FROM shop_order o
    JOIN order_item oi ON o.order_id = oi.order_id
    WHERE o.created_at >= '2026-09-16' AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
)
SELECT 
    ROW_NUMBER() OVER (ORDER BY SUM(oi.qty) DESC, oi.product_id) AS rank,
    oi.product_id,
    SUM(oi.qty) AS sales
FROM EffectiveOrders oi
GROUP BY oi.product_id
ORDER BY rank, oi.product_id;