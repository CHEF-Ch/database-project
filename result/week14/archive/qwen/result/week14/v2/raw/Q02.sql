SELECT 
    i.material_id AS material_id,
    p.name AS name,
    i.stock_qty AS stock_qty,
    (safety_stock - i.stock_qty) AS gap
FROM 
    item_material i
    LEFT JOIN 
    product p ON i.material_id = p.material_id
    LEFT JOIN 
    order_item o ON i.material_id = o.material_id
    LEFT JOIN 
    order_head h ON o.order_id = h.order_id
    LEFT JOIN 
    (
        SELECT 
            material_id,
            AVG(stock_qty) AS safety_stock
        FROM 
            item_material
        WHERE 
            material_kind = 'INGREDIENT'
        GROUP BY 
            material_id
    ) s ON i.material_id = s.material_id
WHERE 
    s.safety_stock < i.stock_qty
ORDER BY 
    i.material_id;