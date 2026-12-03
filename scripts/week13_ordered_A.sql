-- ④ 同序改进版，A 窗口。与 B 一样按原料编号升序更新：先 P、再 Q。
-- 重置基线后执行 A1 →（B 执行 B0、B1）→ A2 → A3。
-- B 走真实补货验收过程，过程内按 material_id 升序更新，因此两者请求 P 的顺序一致，只出现普通等待。
-- step: A1
IF DB_NAME() NOT LIKE 'MilkTeaShop[_]week11[_]week13%'
    THROW 51990, N'请使用第十三周专用验收库。', 1;
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET QUOTED_IDENTIFIER ON;
SET TRANSACTION ISOLATION LEVEL READ COMMITTED;
BEGIN TRANSACTION;
UPDATE dbo.item_material SET stock_qty = stock_qty - 2
WHERE material_id = 'M9900001' AND stock_qty - reserved_qty >= 2;
IF @@ROWCOUNT <> 1 THROW 51991, N'P 可售量不足，无法扣料。', 1;
SELECT @@SPID AS spid, stock_qty, @@TRANCOUNT AS trancount
FROM dbo.item_material WHERE material_id = 'M9900001';
-- 暂停：B 执行 B0、B1，B1 在 P 上等待后回到 A 执行 A2。

-- step: A2
-- 同序的第二步：请求 Q。B 仍在等待 P，未持有 Q，因此本语句不阻塞。
UPDATE dbo.item_material SET stock_qty = stock_qty - 2
WHERE material_id = 'M9900002' AND stock_qty - reserved_qty >= 2;
IF @@ROWCOUNT <> 1 THROW 51992, N'Q 可售量不足，无法扣料。', 1;
SELECT stock_qty FROM dbo.item_material WHERE material_id = 'M9900002';

-- step: A3
COMMIT TRANSACTION;
