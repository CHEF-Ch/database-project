WITH sold AS (
    SELECT DISTINCT oi.product_id
    FROM shop_order o
    JOIN order_item oi ON oi.order_id = o.order_id
    WHERE o.channel = 'COUNTER'
      AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
      AND o.created_at >= '2026-09-16 00:00:00'
      AND o.created_at <  '2026-09-16 12:00:00'
)
SELECT p.product_id, p.name, p.size
FROM item_product p
WHERE p.sale_status = 'ON_SALE'
  AND NOT EXISTS (
      SELECT 1 FROM sold s WHERE s.product_id = p.product_id
  )
ORDER BY p.product_id;