-- ② A 窗口。先重置基线，再选中并分步执行 A1、A2、A3、A4/A5。
-- step: A1
IF DB_NAME() NOT LIKE 'MilkTeaShop[_]week11[_]week13%'
    THROW 51990, N'请使用第十三周专用验收库。', 1;
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET QUOTED_IDENTIFIER ON;
SET TRANSACTION ISOLATION LEVEL READ COMMITTED;
SELECT @@SPID AS spid, @@TRANCOUNT AS trancount;

-- step: A2
-- ①的订单已付。将订单 1 改为②专用的待支付现金单，耗用快照只含 P×2。
-- 此段须在业务事务开始前运行，回滚轮也应保留待支付基线。
BEGIN TRANSACTION;
DELETE dbo.inv_stock_log WHERE order_id = '209912130001' AND log_type = 'SALE';
DELETE dbo.order_material_usage WHERE order_id = '209912130001' AND material_id = 'M9900002';
UPDATE dbo.order_material_usage SET qty = 2
WHERE order_id = '209912130001' AND material_id = 'M9900001';
UPDATE dbo.shop_order SET order_status = 'PENDING', pay_method = NULL, paid_at = NULL
WHERE order_id = '209912130001';
COMMIT TRANSACTION;
SELECT o.order_status, u.qty, m.stock_qty, m.reserved_qty
FROM dbo.shop_order AS o
JOIN dbo.order_material_usage AS u ON u.order_id = o.order_id
JOIN dbo.item_material AS m ON m.material_id = u.material_id
WHERE o.order_id = '209912130001';

-- step: A3
BEGIN TRANSACTION;
UPDATE dbo.item_material SET stock_qty = stock_qty - 2
WHERE material_id = 'M9900001' AND stock_qty - reserved_qty >= 2;
IF @@ROWCOUNT <> 1 THROW 51991, N'期初库存不符合扣料条件。', 1;
SELECT stock_qty, @@TRANCOUNT AS trancount
FROM dbo.item_material WHERE material_id = 'M9900001';
-- 暂停。B 执行 B2，确认等待以后回到 A 窗口。

-- step: A4
-- 写入模拟现金销售的 SALE 与支付信息，再调用真实订单完成过程。
INSERT dbo.inv_stock_log (material_id, log_type, qty, order_id, employee_id, created_at)
VALUES ('M9900001', 'SALE', 2, '209912130001', 'E0000001', '2099-12-13T10:00:00');
UPDATE dbo.shop_order
SET order_status = 'MAKING', pay_method = 'CASH', paid_at = '2099-12-13T10:00:00'
WHERE order_id = '209912130001' AND order_status = 'PENDING';
IF @@ROWCOUNT <> 1 THROW 51992, N'订单已离开待支付状态。', 1;
EXEC dbo.usp_complete_order @order_id = '209912130001', @completed_at = '2099-12-13T10:01:00';

-- step: A5_commit
COMMIT TRANSACTION;

-- step: A6_repeat
-- 重复调用真实订单完成过程（第 12 周 usp_complete_order）：
-- 提交轮单据已 COMPLETED、回滚轮单据仍 PENDING，两种情况都应 affected=0，不得重复完成或补写流水。
EXEC dbo.usp_complete_order @order_id = '209912130001', @completed_at = '2099-12-13T10:02:00';

-- step: A5_rollback
ROLLBACK TRANSACTION;
