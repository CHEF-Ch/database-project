SELECT 
    RANK() OVER (ORDER BY SUM(i.qty) DESC) AS rank,
    p.product_id AS 商品编号,
    SUM(i.qty) AS 杯数
FROM 
    shop_order o
JOIN 
    order_item i ON o.order_id = i.order_id
JOIN 
    item_product p ON i.product_id = p.product_id
WHERE 
    o.created_at >= '2026-09-16' AND o.created_at < '2026-09-17'
    AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    AND i.item_line >= 1
    AND p.sale_status = 'ON_SALE'
    AND p.size = 'MEDIUM'
GROUP BY 
    o.order_id, p.product_id
ORDER BY 
    rank, product_id;