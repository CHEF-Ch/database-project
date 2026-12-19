SELECT 
    o.channel,
    COUNT(*) AS order_count,
    SUM(i.total_amount) AS total_revenue,
    SUM(i.qty) AS total_drinks,
    SUM(CASE WHEN p.name = '珍珠奶茶' THEN i.qty ELSE 0 END) AS pearl_milk_drinks
FROM 
    shop_order o
    JOIN order_item i ON o.order_id = i.order_id
    JOIN item_product p ON i.product_id = p.product_id
WHERE 
    o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17'
    AND o.sale_status IN ('ON_SALE')
    AND i.status IN ('PAID', 'MAKING', 'COMPLETED')
    AND p.name = '珍珠奶茶'
GROUP BY 
    o.channel
ORDER BY 
    o.channel;