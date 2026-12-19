WITH order_item_addon_cte AS (
    SELECT 
        order_id,
        item_line,
        material_id,
        qty AS addon_qty,
        SUM(qty) AS total_addon_qty
    FROM order_item_addon
    GROUP BY order_id, item_line, material_id
),
order_item_cte AS (
    SELECT 
        order_id,
        item_line,
        product_id,
        qty AS item_qty
    FROM order_item
),
order_cte AS (
    SELECT 
        order_id,
        channel,
        created_at,
        order_status,
        SUM(CASE WHEN order_status IN ('PAID', 'MAKING', 'COMPLETED') THEN item_qty ELSE 0 END) AS total_sales,
        SUM(CASE WHEN order_status IN ('PAID', 'MAKING', 'COMPLETED') THEN qty ELSE 0 END) AS total_item_qty
    FROM order_item
    GROUP BY order_id, channel, created_at, order_status
),
final_cte AS (
    SELECT 
        o.order_id,
        o.channel,
        o.created_at,
        o.order_status,
        oi.item_qty,
        oi.product_id,
        oi.qty,
        oia.material_id,
        oia.addon_qty
    FROM order_cte o
    JOIN order_item_addon_cte oia ON o.order_id = oia.order_id AND o.item_line = oia.item_line
    JOIN order_item oi ON o.order_id = oi.order_id AND oi.item_line = o.item_line
)
SELECT 
    item_material.material_id,
    SUM(CASE WHEN item_material.material_id IN (SELECT material_id FROM order_item_addon_cte) THEN oi.qty ELSE 0 END) AS base_usage,
    SUM(CASE WHEN item_material.material_id IN (SELECT material_id FROM order_item_addon_cte) THEN oia.addon_qty ELSE 0 END) AS extra_addon,
    item_material.material_id
FROM item_material
LEFT JOIN final_cte ON item_material.material_id = final_cte.material_id
ORDER BY item_material.material_id ASC;