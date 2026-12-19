SELECT 
    i.material_id,
    COALESCE(SUM(i.qty * p.unit_price) / 1000.0, 0.00) AS base_usage,
    COALESCE(SUM(a.qty), 0.00) AS extra_addon
FROM 
    shop_order o
JOIN 
    order_item i ON o.order_id = i.order_id
JOIN 
    item_product p ON i.product_id = p.product_id
JOIN 
    item_material m ON i.product_id = m.material_id
LEFT JOIN 
    order_item_addon a ON o.order_id = a.order_id AND i.item_line = a.item_line AND m.material_id = a.material_id
WHERE 
    o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17' 
    AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    AND p.sale_status = 'ON_SALE'
    AND p.size = 'MEDIUM'
    AND o.channel = 'COUNTER' OR o.channel = 'PLATFORM'
GROUP BY 
    i.material_id
ORDER BY 
    i.material_id;