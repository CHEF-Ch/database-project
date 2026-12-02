-- ③ 脏读对照，B 窗口。每轮在 A1 后只选 B1、B2 或 B3 之一。
-- step: B0
IF DB_NAME() NOT LIKE 'MilkTeaShop[_]week11[_]week13%'
    THROW 51990, N'请使用第十三周专用验收库。', 1;
SET NOCOUNT ON;
SET QUOTED_IDENTIFIER ON;
SELECT @@SPID AS spid;

-- step: B1
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
SELECT stock_qty FROM dbo.item_material WHERE material_id = 'M9900001';

-- step: B2
SET TRANSACTION ISOLATION LEVEL READ COMMITTED;
SELECT stock_qty FROM dbo.item_material WHERE material_id = 'M9900001';

-- step: B3
-- RCSI 开启时仍要求锁式读，用作对照。
SET TRANSACTION ISOLATION LEVEL READ COMMITTED;
SELECT stock_qty FROM dbo.item_material WITH (READCOMMITTEDLOCK) WHERE material_id = 'M9900001';

-- step: B4
SET TRANSACTION ISOLATION LEVEL READ COMMITTED;
SELECT stock_qty FROM dbo.item_material WHERE material_id = 'M9900001';
