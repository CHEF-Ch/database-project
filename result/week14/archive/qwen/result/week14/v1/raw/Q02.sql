WITH MaterialCTE AS (
    SELECT 
        material_id,
        name,
        unit,
        material_kind,
        stock_qty,
        reserved_qty
    FROM item_material
)
SELECT 
    material_id,
    name,
    stock_qty,
    reserved_qty,
    stock_qty - reserved_qty AS available_qty,
    (SAFE_STOCK - (stock_qty - reserved_qty)) AS gap
FROM MaterialCTE
WHERE (stock_qty - reserved_qty) < SAFE_STOCK
ORDER BY material_id;