-- ④ 死锁演示，A 窗口。重置基线后依次执行 A1 →（B 执行 B1、B2）→ A2 → A3。
-- A 的业务：一笔订单的支付扣料，按订单明细顺序逐行扣减 P、Q（未按原料编号排序的实现）。
-- 与 B（先 Q 后 P）交叉，A2 请求 Q 时与 B 的 P 请求形成环，SQL Server 选出 1205 受害方。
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
-- 暂停：B 执行 B1 扣 Q、B2 请求 P 后被阻塞，再回到 A 执行 A2。

-- step: A2
-- 请求 Q。B 已持有 Q 的写锁，本语句进入等待，两个会话形成环。
UPDATE dbo.item_material SET stock_qty = stock_qty - 2
WHERE material_id = 'M9900002' AND stock_qty - reserved_qty >= 2;
IF @@ROWCOUNT <> 1 THROW 51992, N'Q 可售量不足，无法扣料。', 1;
SELECT stock_qty FROM dbo.item_material WHERE material_id = 'M9900002';

-- step: A3_commit
COMMIT TRANSACTION;

-- step: A3_rollback
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
