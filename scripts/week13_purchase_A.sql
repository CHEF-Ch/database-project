-- ⑤ 改进后的并发业务回归，A 窗口。P=10，A 与 B 各买 P×6。
-- A1 预占 P×6 并建待支付单（持有 P 的行锁） → B1 并发购买被挡住 → A2 支付扣料 → A3 提交或回滚。
-- 提交轮：A 提交后 P=4，B 重新评估可售量不足而未成单；A4 重复支付不重复扣料。
-- 回滚轮：A 回滚后 P 恢复 10，订单、明细、预占与流水全部撤回，B 的请求得以继续。
-- step: A1
IF DB_NAME() NOT LIKE 'MilkTeaShop[_]week11[_]week13%'
    THROW 51990, N'请使用第十三周专用验收库。', 1;
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET QUOTED_IDENTIFIER ON;
SET TRANSACTION ISOLATION LEVEL READ COMMITTED;
BEGIN TRANSACTION;
UPDATE dbo.item_material SET reserved_qty = reserved_qty + 6
WHERE material_id = 'M9900001' AND stock_qty - reserved_qty >= 6;
IF @@ROWCOUNT <> 1 THROW 51993, N'P 可售量不足 6，无法下单。', 1;
INSERT dbo.shop_order
    (order_id, channel, order_mode, order_status, employee_id, item_subtotal,
     coupon_discount, total_amount, pay_method, created_at, paid_at)
VALUES ('209912130011', 'COUNTER', 'COUNTER_CASHIER', 'PENDING', 'E0000001',
        60, 0, 60, NULL, '2099-12-13', NULL);
INSERT dbo.order_item
    (order_id, item_line, product_id, size, sugar_level, ice_level, temp_level, qty, unit_price)
VALUES ('209912130011', 1, 'P0000001', 'MEDIUM', 'FULL', 'REGULAR', 'COLD', 6, 10);
INSERT dbo.order_material_usage (order_id, material_id, qty)
VALUES ('209912130011', 'M9900001', 6);
SELECT @@SPID AS spid, stock_qty, reserved_qty, @@TRANCOUNT AS trancount
FROM dbo.item_material WHERE material_id = 'M9900001';
-- 暂停：B 执行 B1 请求购 P×6 后被 A 的行锁挡住，再回到 A 执行 A2、A3。

-- step: A2
-- 现金支付：同一事务内扣现存量、释放预占、写 SALE 流水并把单据改为已支付/制作中。
UPDATE dbo.item_material SET stock_qty = stock_qty - 6, reserved_qty = reserved_qty - 6
WHERE material_id = 'M9900001' AND reserved_qty >= 6 AND stock_qty >= 6;
IF @@ROWCOUNT <> 1 THROW 51994, N'预占不足，无法支付。', 1;
INSERT dbo.inv_stock_log (material_id, log_type, qty, order_id, employee_id, created_at)
VALUES ('M9900001', 'SALE', 6, '209912130011', 'E0000001', '2099-12-13T10:00:00');
UPDATE dbo.shop_order
SET order_status = 'MAKING', pay_method = 'CASH', paid_at = '2099-12-13T10:00:00'
WHERE order_id = '209912130011' AND order_status = 'PENDING';
IF @@ROWCOUNT <> 1 THROW 51995, N'订单已离开待支付状态。', 1;
SELECT stock_qty, reserved_qty FROM dbo.item_material WHERE material_id = 'M9900001';

-- step: A3_commit
COMMIT TRANSACTION;

-- step: A3_rollback
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;

-- step: A4_repeat
-- 重复调用支付：以 SALE 流水做幂等键，已扣过就不再扣减。
BEGIN TRANSACTION;
UPDATE dbo.item_material SET stock_qty = stock_qty - 6, reserved_qty = reserved_qty - 6
WHERE material_id = 'M9900001' AND reserved_qty >= 6
  AND NOT EXISTS (SELECT 1 FROM dbo.inv_stock_log WITH (UPDLOCK, HOLDLOCK)
                  WHERE order_id = '209912130011' AND material_id = 'M9900001'
                    AND log_type = 'SALE');
DECLARE @again INT = @@ROWCOUNT;
COMMIT TRANSACTION;
SELECT @again AS affected, m.stock_qty, m.reserved_qty,
       (SELECT COUNT(*) FROM dbo.inv_stock_log
        WHERE order_id = '209912130011' AND log_type = 'SALE') AS sales
FROM dbo.item_material AS m WHERE m.material_id = 'M9900001';

-- step: A4_check
-- 回滚轮核对：订单、明细、预占、流水都应随事务回滚消失。
SELECT m.stock_qty, m.reserved_qty,
       (SELECT COUNT(*) FROM dbo.shop_order WHERE order_id = '209912130011') AS orders,
       (SELECT COUNT(*) FROM dbo.order_material_usage WHERE order_id = '209912130011') AS usages,
       (SELECT COUNT(*) FROM dbo.inv_stock_log WHERE order_id = '209912130011') AS logs
FROM dbo.item_material AS m WHERE m.material_id = 'M9900001';
