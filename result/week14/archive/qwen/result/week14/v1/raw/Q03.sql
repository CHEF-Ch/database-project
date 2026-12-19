WITH AvgPriceCTE AS (
    SELECT 
        product_id, 
        AVG(unit_price) AS avg_unit_price
    FROM item_product
    WHERE sale_status = 'ON_SALE'
    GROUP BY product_id
)
SELECT 
    ip.product_id, 
    ip.unit_price
FROM item_product ip
JOIN AvgPriceCTE avg_cte ON ip.product_id = avg_cte.product_id
WHERE ip.unit_price > (SELECT avg_unit_price FROM AvgPriceCTE)
ORDER BY ip.product_id ASC;