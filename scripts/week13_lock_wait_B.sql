-- ② B 窗口。A3 后执行 B2。B2 等待期间在 A 窗口查看锁并结束 A 的事务。
-- step: B1
IF DB_NAME() NOT LIKE 'MilkTeaShop[_]week11[_]week13%'
    THROW 51990, N'请使用第十三周专用验收库。', 1;
SET NOCOUNT ON;
SET QUOTED_IDENTIFIER ON;
SET TRANSACTION ISOLATION LEVEL READ COMMITTED;
SELECT @@SPID AS spid, @@TRANCOUNT AS trancount;

-- step: B2
-- 过程自管事务。A 释放 P 后，过程完成库存、流水和补货状态并提交。
EXEC dbo.usp_receive_restock @restock_id = 'R9913001', @employee_id = 'E0000003';

-- step: B3
SELECT m.stock_qty, m.reserved_qty, o.order_status,
       CAST(CASE WHEN o.paid_at IS NOT NULL AND o.completed_at IS NOT NULL THEN 1 ELSE 0 END AS bit) AS paid_and_completed,
       r.restock_status,
       (SELECT COUNT(*) FROM dbo.inv_stock_log
        WHERE order_id = o.order_id AND material_id = m.material_id AND log_type = 'SALE' AND qty = 2) AS sales,
       (SELECT COUNT(*) FROM dbo.inv_stock_log
        WHERE restock_id = r.restock_id AND material_id = m.material_id AND log_type = 'IN' AND qty = 5) AS receipts,
       (SELECT COUNT(*) FROM dbo.inv_stock_audit
        WHERE material_id = m.material_id AND change_type = 'UPDATE') AS updates
FROM dbo.item_material AS m
CROSS JOIN dbo.shop_order AS o
CROSS JOIN dbo.inv_restock AS r
WHERE m.material_id = 'M9900001' AND o.order_id = '209912130001' AND r.restock_id = 'R9913001';

-- step: B4_repeat
-- 重复调用真实补货验收过程（第 12 周 usp_receive_restock）：
-- 单据已 RECEIVED，应返回 affected=0，库存与 IN 流水不再增加。
EXEC dbo.usp_receive_restock @restock_id = 'R9913001', @employee_id = 'E0000003';
