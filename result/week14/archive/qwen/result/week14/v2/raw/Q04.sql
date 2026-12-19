SELECT 
    channel,
    COUNT(*) AS order_count,
    SUM(total_amount) AS total_revenue
FROM 
    shop_order o
JOIN 
    shop_order_item i ON o.order_id = i.order_id
JOIN 
    shop_product p ON i.product_id = p.product_id
WHERE 
    o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17'
    AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
GROUP BY 
    channel
ORDER BY 
    channel ASC;