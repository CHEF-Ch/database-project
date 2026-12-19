WITH item_cte AS (
    SELECT 
        product_id AS item_number,
        name AS item_name,
        size,
        unit_price
    FROM item_product
    WHERE sale_status = 'ON_SALE'
        AND unit_price <= 12.00
)
SELECT 
    item_number,
    item_name,
    unit_price
FROM item_cte
ORDER BY unit_price ASC, item_number ASC;