SELECT 
    CAST(date_part(day, created_at) AS VARCHAR) + '-' + 
    CAST(date_part(month, created_at) AS VARCHAR) + '-' + 
    CAST(date_part(year, created_at) AS VARCHAR) AS date,
    COALESCE(SUM(i.qty * p.unit_price), 0.00) AS total_amount,
    SUM(i.qty) AS total_cup
FROM 
    shop_order o
JOIN 
    order_item i ON o.order_id = i.order_id
JOIN 
    item_product p ON i.product_id = p.product_id
WHERE 
    o.created_at >= '2026-09-15' AND o.created_at < '2026-09-18'
    AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    AND i.item_line >= 1
GROUP BY 
    CAST(date_part(day, created_at) AS VARCHAR) + '-' + 
    CAST(date_part(month, created_at) AS VARCHAR) + '-' + 
    CAST(date_part(year, created_at) AS VARCHAR),
    o.order_id
ORDER BY 
    date;