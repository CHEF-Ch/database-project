SELECT p.product_id, p.name, p.size
FROM item_product p
WHERE NOT EXISTS (
    SELECT 1
    FROM shop_order o
    JOIN order_item i ON o.order_id = i.order_id
    WHERE o.channel = 'COUNTER'
      AND o.created_at >= '2026-09-16 00:00:00'
      AND o.created_at < '2026-09-17 00:00:00'
      AND i.product_id = p.product_id
      AND i.order_status IN ('PAID', 'MAKING', 'COMPLETED')
      AND i.qty > 0
      AND p.sale_status = 'ON_SALE'
)
ORDER BY p.product_id ASC;