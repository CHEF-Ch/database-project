SELECT
    o.order_id,
    oi.item_line,
    p.name,
    p.size,
    oi.qty
FROM shop_order AS o
INNER JOIN order_item AS oi
    ON oi.order_id = o.order_id
INNER JOIN item_product AS p
    ON p.product_id = oi.product_id
WHERE o.created_at >= '2026-09-16 12:00:00'
  AND o.created_at < '2026-09-16 14:00:00'
  AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
ORDER BY o.order_id ASC, oi.item_line ASC;