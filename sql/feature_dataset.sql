-- 第十五周 | 在 MilkTeaShop_week15_synthetic 上运行，结果按日期和商品排序。
-- 先按订单明细算杯数。不同杯型有独立商品编号，配方和原料库存仅参与独立对账。
;WITH sales AS (
    SELECT i.product_id, CAST(o.created_at AS date) AS sales_date,
           SUM(CAST(i.qty AS bigint)) AS sales_qty
    FROM dbo.shop_order AS o
    JOIN dbo.order_item AS i ON i.order_id = o.order_id
    WHERE o.order_status IN ('PAID', 'MAKING', 'COMPLETED')
    GROUP BY i.product_id, CAST(o.created_at AS date)
)
SELECT p.product_id, c.sales_date, COALESCE(s.sales_qty, 0) AS sales_qty,
       c.weekday_no, c.is_weekend, c.is_holiday, c.is_workday
FROM dbo.week15_calendar AS c
CROSS JOIN dbo.item_product AS p
LEFT JOIN sales AS s ON s.sales_date = c.sales_date AND s.product_id = p.product_id
WHERE p.sale_status = 'ON_SALE'
ORDER BY c.sales_date, p.product_id;
