-- ③ 不可重复读/可重复读，B 窗口。B2 在 A 第一次读之后执行。
-- step: B1
IF DB_NAME() NOT LIKE 'MilkTeaShop[_]week11[_]week13%'
    THROW 51990, N'请使用第十三周专用验收库。', 1;
SET NOCOUNT ON;
SET QUOTED_IDENTIFIER ON;
SET TRANSACTION ISOLATION LEVEL READ COMMITTED;
SELECT @@SPID AS spid;

-- step: B2
EXEC dbo.usp_receive_restock @restock_id = 'R9913001', @employee_id = 'E0000003';

-- step: B3
SELECT m.stock_qty, r.restock_status,
       (SELECT COUNT(*) FROM dbo.inv_stock_log WHERE restock_id = r.restock_id AND log_type = 'IN' AND qty = 5) AS receipts
FROM dbo.item_material AS m
CROSS JOIN dbo.inv_restock AS r
WHERE m.material_id = 'M9900001' AND r.restock_id = 'R9913001';
