WITH valid_items AS (
    SELECT oi.product_id, SUM(oi.qty) AS cups
    FROM shop_order o
    JOIN order_item oi ON oi.order_id = o.order_id
    WHERE o.created_at >= '2026-09-16'
      AND o.created_at < '2026-09-17'
      AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    GROUP BY oi.product_id
),
ranked AS (
    SELECT RANK() OVER (ORDER BY cups DESC) AS rnk,
           product_id,
           cups
    FROM valid_items
)
SELECT rnk, product_id, cups
FROM ranked
WHERE rnk <= 2
ORDER BY rnk, product_id;