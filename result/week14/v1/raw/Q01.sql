SELECT
    product_id,
    name,
    unit_price
FROM item_product
WHERE sale_status = 'ON_SALE'
  AND size = 'MEDIUM'
  AND unit_price <= 12
ORDER BY unit_price ASC, product_id ASC;