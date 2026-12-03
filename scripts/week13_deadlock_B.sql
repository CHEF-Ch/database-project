-- ④ 死锁演示，B 窗口。先执行 B1 扣 Q，再执行 B2 请求 P；P 被 A 持有，B 等待。
-- A 随即请求 Q 形成环。被终止的一方自动回滚事务，另一方的语句继续执行。
-- B 的业务：另一笔订单的支付扣料，明细顺序相反（先 Q 后 P）。
-- step: B1
IF DB_NAME() NOT LIKE 'MilkTeaShop[_]week11[_]week13%'
    THROW 51990, N'请使用第十三周专用验收库。', 1;
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET QUOTED_IDENTIFIER ON;
SET TRANSACTION ISOLATION LEVEL READ COMMITTED;
BEGIN TRANSACTION;
UPDATE dbo.item_material SET stock_qty = stock_qty - 2
WHERE material_id = 'M9900002' AND stock_qty - reserved_qty >= 2;
IF @@ROWCOUNT <> 1 THROW 51991, N'Q 可售量不足，无法扣料。', 1;
SELECT @@SPID AS spid, stock_qty, @@TRANCOUNT AS trancount
FROM dbo.item_material WHERE material_id = 'M9900002';

-- step: B2
-- 请求 P：A 已持有 P 的写锁，本语句等待；A 再请求 Q 即形成死锁环。
UPDATE dbo.item_material SET stock_qty = stock_qty - 2
WHERE material_id = 'M9900001' AND stock_qty - reserved_qty >= 2;
IF @@ROWCOUNT <> 1 THROW 51992, N'P 可售量不足，无法扣料。', 1;
SELECT stock_qty FROM dbo.item_material WHERE material_id = 'M9900001';

-- step: B3_commit
COMMIT TRANSACTION;

-- step: B3_rollback
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
