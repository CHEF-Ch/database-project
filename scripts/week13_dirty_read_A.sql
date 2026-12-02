-- ③ 脏读对照，A 窗口。每轮重置后 A1；B 读取后执行 A2。
-- step: A1
IF DB_NAME() NOT LIKE 'MilkTeaShop[_]week11[_]week13%'
    THROW 51990, N'请使用第十三周专用验收库。', 1;
SET NOCOUNT ON;
SET QUOTED_IDENTIFIER ON;
SET TRANSACTION ISOLATION LEVEL READ COMMITTED;
BEGIN TRANSACTION;
EXEC dbo.usp_receive_restock @restock_id = 'R9913001', @employee_id = 'E0000003';
SELECT stock_qty, @@TRANCOUNT AS trancount
FROM dbo.item_material WHERE material_id = 'M9900001';
-- A 持有库存写锁。B 读取；锁式读到等待后回 A 执行 A2。

-- step: A2
ROLLBACK TRANSACTION;
SELECT m.stock_qty, r.restock_status,
       (SELECT COUNT(*) FROM dbo.inv_stock_log WHERE restock_id = r.restock_id AND log_type = 'IN') AS receipts,
       (SELECT COUNT(*) FROM dbo.inv_stock_audit
        WHERE material_id = m.material_id AND change_type = 'UPDATE') AS updates
FROM dbo.item_material AS m
CROSS JOIN dbo.inv_restock AS r
WHERE m.material_id = 'M9900001' AND r.restock_id = 'R9913001';
