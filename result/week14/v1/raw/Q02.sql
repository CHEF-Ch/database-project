SELECT
    material_id,
    name,
    stock_qty - reserved_qty AS available_qty,
    safety_stock - (stock_qty - reserved_qty) AS shortage_qty
FROM item_material
WHERE stock_qty - reserved_qty < safety_stock
ORDER BY material_id;