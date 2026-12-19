-- Q01
SELECT product_id,name,unit_price FROM item_product
WHERE sale_status='ON_SALE' AND size='MEDIUM' AND unit_price<=12 ORDER BY unit_price,product_id;
-- Q02
SELECT material_id,name,stock_qty-reserved_qty,safety_stock-stock_qty+reserved_qty
FROM item_material WHERE stock_qty-reserved_qty<safety_stock ORDER BY material_id;
-- Q03
WITH goods AS (SELECT product_id,unit_price,AVG(unit_price) OVER() AS mean_price
FROM item_product WHERE sale_status='ON_SALE')
SELECT product_id,unit_price FROM goods WHERE unit_price>mean_price ORDER BY product_id;
-- Q04
SELECT channel,COUNT(*),SUM(total_amount) FROM shop_order
WHERE created_at>='20260916' AND created_at<'20260917' AND order_status IN ('PAID','MAKING','COMPLETED')
GROUP BY channel ORDER BY channel;
-- Q05
SELECT o.order_id,i.item_line,p.name,p.size,i.qty
FROM shop_order o JOIN order_item i ON i.order_id=o.order_id JOIN item_product p ON p.product_id=i.product_id
WHERE o.created_at>='2026-09-16T12:00:00' AND o.created_at<'2026-09-16T14:00:00'
AND o.order_status IN ('PAID','MAKING','COMPLETED') ORDER BY o.order_id,i.item_line;
-- Q06
WITH sale AS (SELECT order_id,total_amount,AVG(total_amount) OVER() AS mean_amt FROM shop_order
WHERE created_at>='20260916' AND created_at<'20260917' AND order_status IN ('PAID','MAKING','COMPLETED'))
SELECT order_id,total_amount FROM sale WHERE total_amount>mean_amt ORDER BY order_id;
-- Q07
SELECT p.product_id,p.name,p.size FROM item_product p WHERE p.sale_status='ON_SALE'
AND NOT EXISTS (SELECT 1 FROM shop_order o JOIN order_item i ON i.order_id=o.order_id
WHERE i.product_id=p.product_id AND o.channel='COUNTER' AND o.order_status IN ('PAID','MAKING','COMPLETED')
AND o.created_at>='20260916' AND o.created_at<'2026-09-16T12:00:00') ORDER BY p.product_id;
-- Q08
SELECT o.channel, CAST(SUM(1.0*i.qty)/COUNT(DISTINCT o.order_id) AS decimal(10,2))
FROM shop_order o JOIN order_item i ON i.order_id=o.order_id
WHERE o.created_at>='20260916' AND o.created_at<'20260917' AND o.order_status IN ('PAID','MAKING','COMPLETED')
GROUP BY o.channel ORDER BY o.channel;
-- Q09
WITH sales AS (SELECT i.product_id,SUM(i.qty) AS cups,RANK() OVER(ORDER BY SUM(i.qty) DESC) AS pos
FROM shop_order o JOIN order_item i ON i.order_id=o.order_id
WHERE o.created_at>='20260916' AND o.created_at<'20260917' AND o.order_status IN ('PAID','MAKING','COMPLETED')
GROUP BY i.product_id)
SELECT pos,product_id,cups FROM sales WHERE pos<=2 ORDER BY pos,product_id;
-- Q10
WITH days AS (SELECT CAST(day_key AS date) AS d FROM (VALUES ('20260915'),('20260916'),('20260917')) t(day_key)),
cups AS (SELECT order_id,SUM(qty) AS n FROM order_item GROUP BY order_id)
SELECT d,COALESCE(SUM(o.total_amount),0),COALESCE(SUM(c.n),0)
FROM days LEFT JOIN shop_order o ON o.created_at>=d AND o.created_at<DATEADD(day,1,d)
AND o.order_status IN ('PAID','MAKING','COMPLETED') LEFT JOIN cups c ON o.order_id=c.order_id
GROUP BY d ORDER BY d;
-- Q11
WITH lines AS (SELECT i.* FROM order_item i JOIN shop_order o ON o.order_id=i.order_id
WHERE o.created_at>='20260916' AND o.created_at<'20260917' AND o.order_status IN ('PAID','MAKING','COMPLETED')),
base AS (SELECT r.material_id,SUM(i.qty*r.qty) AS used FROM lines i JOIN item_recipe r
ON i.product_id=r.product_id GROUP BY r.material_id),
extra AS (SELECT a.material_id,SUM(a.qty) AS portions FROM lines i JOIN order_item_addon a
ON i.order_id=a.order_id AND i.item_line=a.item_line GROUP BY a.material_id)
SELECT m.material_id,COALESCE(b.used,0),COALESCE(e.portions,0) FROM item_material m
LEFT JOIN base b ON m.material_id=b.material_id LEFT JOIN extra e ON m.material_id=e.material_id
WHERE m.material_kind='ADDON' ORDER BY m.material_id;
-- Q12
WITH cups AS (SELECT i.order_id,SUM(i.qty) AS n,SUM(CASE WHEN p.name=N'珍珠奶茶' THEN i.qty ELSE 0 END) AS pearl
FROM order_item i JOIN item_product p ON p.product_id=i.product_id GROUP BY i.order_id)
SELECT o.channel,COUNT(*),SUM(o.total_amount),SUM(c.n),SUM(c.pearl) FROM shop_order o JOIN cups c ON c.order_id=o.order_id
WHERE o.created_at>='20260916' AND o.created_at<'20260917' AND o.order_status IN ('PAID','MAKING','COMPLETED')
AND c.pearl>0 GROUP BY o.channel ORDER BY o.channel;
