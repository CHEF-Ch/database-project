SELECT o.order_id, o.total_amount
FROM shop_order o
JOIN shop_order_item i ON o.order_id = i.order_id
JOIN shop_product p ON i.product_id = p.product_id
WHERE o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17'
AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
AND i.qty > 0
AND p.sale_status = 'ON_SALE'
AND i.product_name IS NOT NULL
AND i.item_subtotal > 0
AND i.coupon_discount > 0
AND i.total_amount > 0
GROUP BY o.order_id, o.total_amount
HAVING o.total_amount > (SELECT AVG(total_amount) FROM shop_order WHERE created_at >= '2026-09-16' AND created_at < '2026-09-17' AND order_status IN ('PAID', 'MAKING', 'COMPLETED'))
ORDER BY o.order_id ASC;