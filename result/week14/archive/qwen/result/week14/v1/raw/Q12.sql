WITH effective_orders AS (
    SELECT 
        o.channel,
        o.order_id,
        o.total_amount,
        o.item_subtotal,
        o.coupon_discount,
        o.order_status,
        o.created_at,
        i.product_id,
        i.size,
        i.unit_price,
        i.qty
    FROM shop_order o
    JOIN order_item i ON o.order_id = i.order_id
    WHERE o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
        AND o.created_at >= '2026-09-16'
        AND o.created_at < '2026-09-17'
)
SELECT 
    channel,
    COUNT(*) AS order_count,
    SUM(total_amount) AS total_revenue,
    SUM(i.qty) AS total_cups,
    SUM(CASE WHEN i.product_id = (SELECT product_id FROM item_product WHERE name = '珍珠奶茶') THEN i.qty ELSE 0 END) AS pearl_milk_cups
FROM effective_orders
GROUP BY channel
ORDER BY channel;