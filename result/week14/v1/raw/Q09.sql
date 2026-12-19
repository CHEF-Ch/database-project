WITH sales AS (
    SELECT
        oi.product_id,
        SUM(oi.qty) AS cups
    FROM shop_order AS o
    JOIN order_item AS oi
        ON oi.order_id = o.order_id
    WHERE o.created_at >= '2026-09-16'
      AND o.created_at < '2026-09-17'
      AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    GROUP BY oi.product_id
),
ranked AS (
    SELECT
        RANK() OVER (ORDER BY cups DESC) AS rnk,
        product_id,
        cups
    FROM sales
)
SELECT
    rnk AS 名次,
    product_id AS 商品编号,
    cups AS 杯数
FROM ranked
WHERE rnk <= 2
ORDER BY rnk, product_id;