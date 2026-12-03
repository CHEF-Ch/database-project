-- ⑤ 并发业务回归，B 窗口。B1 与 A 同时购买 P×6。
-- A 未提交时 B1 在 P 的行锁上等待；A 提交后 B1 重新评估可售量，0 行受影响即未成单。
-- B2 回滚 B 自身可能存在的预占并核对库存、A 的订单与流水、B 是否留下残留。
-- step: B1
IF DB_NAME() NOT LIKE 'MilkTeaShop[_]week11[_]week13%'
    THROW 51990, N'请使用第十三周专用验收库。', 1;
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET QUOTED_IDENTIFIER ON;
SET TRANSACTION ISOLATION LEVEL READ COMMITTED;
BEGIN TRANSACTION;
UPDATE dbo.item_material SET reserved_qty = reserved_qty + 6
WHERE material_id = 'M9900001' AND stock_qty - reserved_qty >= 6;
SELECT @@ROWCOUNT AS reserved, @@TRANCOUNT AS trancount;

-- step: B2
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
SELECT m.stock_qty, m.reserved_qty,
       (SELECT COUNT(*) FROM dbo.shop_order WHERE order_id = '209912130011') AS a_orders,
       (SELECT COUNT(*) FROM dbo.inv_stock_log
        WHERE order_id = '209912130011' AND log_type = 'SALE' AND qty = 6) AS a_sales,
       (SELECT COUNT(*) FROM dbo.shop_order WHERE order_id = '209912130012') AS b_orders,
       (SELECT COUNT(*) FROM dbo.order_material_usage WHERE order_id = '209912130012') AS b_usages
FROM dbo.item_material AS m WHERE m.material_id = 'M9900001';
