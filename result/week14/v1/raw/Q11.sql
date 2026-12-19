WITH base_usage AS (
    SELECT
        m.material_id,
        SUM(oi.qty * r.qty) AS base_qty
    FROM item_material m
    LEFT JOIN item_recipe r ON r.material_id = m.material_id
    LEFT JOIN order_item oi ON oi.product_id = r.product_id
    LEFT JOIN shop_order o ON o.order_id = oi.order_id
        AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
        AND o.created_at >= '2026-09-16'
        AND o.created_at < '2026-09-17'
    WHERE m.material_kind = 'ADDON'
    GROUP BY m.material_id
),
addon_usage AS (
    SELECT
        a.material_id,
        SUM(a.qty) AS addon_qty
    FROM order_item_addon a
    JOIN order_item oi ON oi.order_id = a.order_id AND oi.item_line = a.item_line
    JOIN shop_order o ON o.order_id = oi.order_id
        AND o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
        AND o.created_at >= '2026-09-16'
        AND o.created_at < '2026-09-17'
    GROUP BY a.material_id
)
SELECT
    m.material_id,
    ISNULL(b.base_qty, 0) AS base_qty,
    ISNULL(a.addon_qty, 0) AS addon_qty
FROM item_material m
LEFT JOIN base_usage b ON b.material_id = m.material_id
LEFT JOIN addon_usage a ON a.material_id = m.material_id
WHERE m.material_kind = 'ADDON'
ORDER BY m.material_id;