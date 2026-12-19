SELECT p.product_id, p.unit_price
FROM item_product p
WHERE p.sale_status = 'ON_SALE'
  AND p.unit_price > (SELECT AVG(unit_price) FROM item_product WHERE sale_status = 'ON_SALE')
ORDER BY p.product_id ASC;