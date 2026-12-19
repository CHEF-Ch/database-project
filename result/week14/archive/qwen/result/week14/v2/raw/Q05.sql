SELECT 
    o.order_id,
    i.item_line,
    p.name AS product_name,
    p.size AS product_size,
    SUM(i.qty) AS total_cups
FROM 
    shop_order o
    JOIN order_item i ON o.order_id = i.order_id
    JOIN item_product p ON i.product_id = p.product_id
WHERE 
    o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17'
    AND o.sale_status IN ('ON_SALE')
    AND i.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    AND i.item_line BETWEEN 1 AND 100
    AND p.size = 'MEDIUM'
    AND o.channel = 'COUNTER'
GROUP BY 
    o.order_id, i.item_line, p.name, p.size
ORDER BY 
    o.order_id, i.item_line;