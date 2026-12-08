-- ⑤ 并发业务回归，B 窗口。B0 先建自己的待支付单 209912130012（模拟「先下单、后支付」）。
-- 口径说明：真实应用在下单时就预占并写耗用快照（app/services/order_service.py），支付只确认耗用；
--   本脚本按任务讲解简化，把预占放到 B1「支付」步，用于构造「同一库存上两个会话各购 P×6」。
-- B1 与 A 同时购买 P×6：A 未提交时 B1 在 P 的行锁上等待；A 提交后 B1 重新评估可售量。
-- 只有预占到料（@reserved=1）才允许把订单转入制作中；0 行受影响即库存不足、支付失败，
-- 订单必须留在 PENDING、无 paid_at/pay_method、无耗用与 SALE 流水——本步的 moved 就是这个检查点。
-- B2 回滚 B 自身可能存在的预占，并核对库存、A 的订单与流水、B 的订单状态/支付痕迹与残留。
-- step: B0
IF DB_NAME() NOT LIKE 'MilkTeaShop[_]week11[_]week13%'
    THROW 51990, N'请使用第十三周专用验收库。', 1;
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET QUOTED_IDENTIFIER ON;
DELETE dbo.order_material_usage WHERE order_id = '209912130012';
DELETE dbo.inv_stock_log WHERE order_id = '209912130012';
DELETE dbo.shop_order WHERE order_id = '209912130012';
INSERT dbo.shop_order
    (order_id, channel, order_mode, order_status, employee_id, item_subtotal,
     coupon_discount, total_amount, pay_method, created_at, paid_at)
VALUES ('209912130012', 'COUNTER', 'COUNTER_CASHIER', 'PENDING', 'E0000001',
        60, 0, 60, NULL, '2099-12-13', NULL);
INSERT dbo.order_item
    (order_id, item_line, product_id, size, sugar_level, ice_level, temp_level, qty, unit_price)
VALUES ('209912130012', 1, 'P0000001', 'MEDIUM', 'FULL', 'REGULAR', 'COLD', 6, 10);
SELECT order_id, order_status FROM dbo.shop_order WHERE order_id = '209912130012';

-- step: B1
SET TRANSACTION ISOLATION LEVEL READ COMMITTED;
BEGIN TRANSACTION;
DECLARE @reserved INT, @moved INT = 0;
UPDATE dbo.item_material SET reserved_qty = reserved_qty + 6
WHERE material_id = 'M9900001' AND stock_qty - reserved_qty >= 6;
SET @reserved = @@ROWCOUNT;
IF @reserved = 1
BEGIN
    -- 对照 pay_order：先扣料、后改状态；没扣到料就绝不改状态。
    UPDATE dbo.shop_order
    SET order_status = 'MAKING', pay_method = 'CASH', paid_at = '2099-12-13T10:00:00'
    WHERE order_id = '209912130012' AND order_status = 'PENDING';
    SET @moved = @@ROWCOUNT;
END;
SELECT @reserved AS reserved, @moved AS moved, @@TRANCOUNT AS trancount;

-- step: B2
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
SELECT m.stock_qty, m.reserved_qty,
       (SELECT COUNT(*) FROM dbo.shop_order WHERE order_id = '209912130011') AS a_orders,
       (SELECT COUNT(*) FROM dbo.inv_stock_log
        WHERE order_id = '209912130011' AND log_type = 'SALE' AND qty = 6) AS a_sales,
       (SELECT COUNT(*) FROM dbo.order_material_usage WHERE order_id = '209912130011') AS a_usages,
       (SELECT COUNT(*) FROM dbo.shop_order WHERE order_id = '209912130012') AS b_orders,
       (SELECT order_status FROM dbo.shop_order WHERE order_id = '209912130012') AS b_status,
       (SELECT paid_at FROM dbo.shop_order WHERE order_id = '209912130012') AS b_paid_at,
       (SELECT pay_method FROM dbo.shop_order WHERE order_id = '209912130012') AS b_pay_method,
       (SELECT COUNT(*) FROM dbo.order_item WHERE order_id = '209912130012') AS b_items,
       (SELECT COUNT(*) FROM dbo.order_material_usage WHERE order_id = '209912130012') AS b_usages,
       (SELECT COUNT(*) FROM dbo.inv_stock_log WHERE order_id = '209912130012') AS b_logs,
       (SELECT COUNT(*) FROM dbo.shop_order WHERE order_id LIKE '20991213%') AS fixture_orders
FROM dbo.item_material AS m WHERE m.material_id = 'M9900001';
