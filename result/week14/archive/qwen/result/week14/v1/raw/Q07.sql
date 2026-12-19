WITH EffectiveOrders AS (
    SELECT 
        o.order_id,
        o.channel,
        o.created_at,
        o.order_status,
        o.item_subtotal,
        o.coupon_discount,
        o.total_amount
    FROM shop_order o
    WHERE o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
        AND o.created_at < '2026-09-16T12:00:00'
)
SELECT 
    ip.product_id AS 商品编号,
    ip.name AS 品名,
    ip.size AS 规格
FROM item_product ip
JOIN EffectiveOrders eo ON ip.product_id = eo.order_id
WHERE eo.order_id IN (
    SELECT order_id FROM EffectiveOrders
)
ORDER BY 商品编号 ASC