SELECT product_id, unit_price
FROM item_product
WHERE sale_status = 'ON_SALE'
  AND unit_price > (
      SELECT AVG(unit_price)
      FROM item_product
      WHERE sale_status = 'ON_SALE'
  )
ORDER BY product_id ASC;