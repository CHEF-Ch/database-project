SELECT p.product_id, p.name, p.unit_price
FROM item_product p
WHERE p.sale_status = 'ON_SALE'
  AND p.unit_price <= 12.00
  AND p.size = 'MEDIUM'
ORDER BY p.unit_price ASC, p.product_id ASC;