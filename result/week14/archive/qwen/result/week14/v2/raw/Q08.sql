SELECT 
    channel,
    ROUND(AVG(i.qty) * 1.0 / COUNT(*) * 100, 2) AS avg_per_order
FROM 
    shop_order o
JOIN 
    order_item i ON o.order_id = i.order_id
WHERE 
    o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17'
    AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    AND i.product_id IN (
        SELECT product_id
        FROM item_product
        WHERE sale_status = 'ON_SALE'
    )
GROUP BY 
    o.channel
ORDER BY 
    channel ASC;