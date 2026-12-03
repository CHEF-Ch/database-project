-- ④ 同序改进版，B 窗口。B0 建含 P、Q 两项的补货单，B1 调真实补货验收过程。
-- 过程内部 CURSOR ... ORDER BY material_id（sql/restock_transaction.sql:48-49），首个更新是 P，
-- 因此 B 在 P 上等 A 提交，而不是像死锁版那样先写 Q 再请求 P。
-- step: B0
IF DB_NAME() NOT LIKE 'MilkTeaShop[_]week11[_]week13%'
    THROW 51990, N'请使用第十三周专用验收库。', 1;
SET NOCOUNT ON;
SET QUOTED_IDENTIFIER ON;
SET XACT_ABORT ON;
DELETE dbo.inv_stock_log WHERE restock_id = 'R9913003';
DELETE dbo.inv_restock_item WHERE restock_id = 'R9913003';
DELETE dbo.inv_restock WHERE restock_id = 'R9913003';
INSERT dbo.inv_restock (restock_id, supplier_name, employee_id, created_at)
VALUES ('R9913003', N'同序演示供应商', 'E0000003', '2099-12-13');
INSERT dbo.inv_restock_item (restock_id, material_id, qty)
VALUES ('R9913003', 'M9900001', 2),
       ('R9913003', 'M9900002', 2);
SELECT @@SPID AS spid, COUNT(*) AS items
FROM dbo.inv_restock_item WHERE restock_id = 'R9913003';

-- step: B1
-- 真实补货验收过程：先在 P 上等 A 提交，A 提交后继续 Q，最后写单据状态并提交。
EXEC dbo.usp_receive_restock @restock_id = 'R9913003', @employee_id = 'E0000003';

-- step: B2
SELECT p.stock_qty AS p_qty, q.stock_qty AS q_qty, r.restock_status,
       (SELECT COUNT(*) FROM dbo.inv_stock_log
        WHERE restock_id = 'R9913003' AND log_type = 'IN') AS receipts,
       (SELECT COUNT(*) FROM dbo.inv_stock_audit
        WHERE material_id = 'M9900001' AND change_type = 'UPDATE') AS p_updates
FROM dbo.item_material AS p
CROSS JOIN dbo.item_material AS q
CROSS JOIN dbo.inv_restock AS r
WHERE p.material_id = 'M9900001' AND q.material_id = 'M9900002' AND r.restock_id = 'R9913003';

-- step: B3
-- 清理本实验自建的补货单，避免影响后续轮次与①基线计数。
DELETE dbo.inv_stock_log WHERE restock_id = 'R9913003';
DELETE dbo.inv_restock_item WHERE restock_id = 'R9913003';
DELETE dbo.inv_restock WHERE restock_id = 'R9913003';
