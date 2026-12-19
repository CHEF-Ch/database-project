WITH valid_orders AS (
    SELECT order_id
    FROM shop_order
    WHERE created_at >= '2026-09-16'
      AND created_at < '2026-09-17'
      AND order_status IN ('PAID', 'MAKING', 'COMPLETED')
),
base_usage AS (
    SELECT r.material_id,
           SUM(oi.qty * r.qty) AS base_qty
    FROM valid_orders vo
    JOIN order_item oi ON oi.order_id = vo.order_id
    JOIN item_recipe r ON r.product_id = oi.product_id
    GROUP BY r.material_id
),
extra_addon AS (
    SELECT a.material_id,
           SUM(a.qty) AS addon_qty
    FROM valid_orders vo
    JOIN order_item_addon a ON a.order_id = vo.order_id
    GROUP BY a.material_id
)
SELECT m.material_id,
       ISNULL(b.base_qty, 0) AS base_qty,
       ISNULL(e.addon_qty, 0) AS addon_qty
FROM item_material m
LEFT JOIN base_usage b ON b.material_id = m.material_id
LEFT JOIN extra_addon e ON e.material_id = m.material_id
WHERE m.material_kind = 'ADDON'
ORDER BY m.material_id;