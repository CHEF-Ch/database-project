:ON ERROR EXIT
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;

-- 第十三周① 双会话基线：初始化脚本（首次执行，两个会话 A/B 各跑一次以确认 @@SPID）
-- 记录 SQL Server 版本、schema 版本、隔离级别、RCSI 与 @@SPID，再建立基线（P=10、Q=8 及订单、补货单）。
-- 前置：本库已按 README 建到 v2.4 或 v2.5。
IF DB_NAME() NOT LIKE 'MilkTeaShop[_]week11[_]week13%'
    THROW 51990, N'请在独立第十三周验收库执行（库名以 MilkTeaShop_week11_week13 开头）。', 1;
GO

PRINT N'==== 基线 1/4：SQL Server 版本 ====';
SELECT @@VERSION AS [sql_server_version];

PRINT N'==== 基线 2/4：库名与 schema 版本 ====';
SELECT DB_NAME() AS [db_name],
       CONVERT(nvarchar(20), value) AS [schema_version]
FROM sys.extended_properties
WHERE class = 0 AND name = N'milktea_schema_version';

PRINT N'==== 基线 3/4：RCSI 与快照隔离 ====';
SELECT name AS [db_name],
       is_read_committed_snapshot_on AS [rcsi_on],
       snapshot_isolation_state_desc AS [snapshot_isolation]
FROM sys.databases
WHERE name = DB_NAME();

PRINT N'==== 基线 4/4：当前会话与隔离级别 ====';
SELECT @@SPID AS [spid], DB_NAME() AS [db], SUSER_SNAME() AS [login];
DBCC USEROPTIONS;
GO

-- ============ 建立基线（先清理再重建，幂等） ============
DELETE dbo.inv_stock_log WHERE order_id IN ('209912130001','209912130002','209912130011','209912130012')
                         OR restock_id IN ('R9913001','R9913002','R9913003');
DELETE dbo.order_material_usage WHERE order_id IN ('209912130001','209912130002','209912130011','209912130012');
DELETE dbo.shop_order WHERE order_id IN ('209912130001','209912130002','209912130011','209912130012');
DELETE dbo.inv_restock_item WHERE restock_id IN ('R9913001','R9913002','R9913003');
DELETE dbo.inv_restock WHERE restock_id IN ('R9913001','R9913002','R9913003');
DELETE dbo.item_material WHERE material_id IN ('M9900001','M9900002');
DELETE dbo.inv_stock_audit WHERE material_id IN ('M9900001','M9900002');

INSERT dbo.item_material (material_id, name, material_kind, unit, stock_qty)
VALUES ('M9900001', N'第十三周 P', 'INGREDIENT', N'个', 10),
       ('M9900002', N'第十三周 Q', 'INGREDIENT', N'个', 8);

INSERT dbo.inv_restock (restock_id, supplier_name, employee_id, created_at)
VALUES ('R9913001', N'模拟供应商', 'E0000003', '2099-12-13'),
       ('R9913002', N'模拟供应商', 'E0000003', '2099-12-13');
INSERT dbo.inv_restock_item (restock_id, material_id, qty)
VALUES ('R9913001', 'M9900001', 5),
       ('R9913002', 'M9900002', 3);

INSERT dbo.shop_order
    (order_id, channel, order_mode, order_status, employee_id, item_subtotal,
     coupon_discount, total_amount, pay_method, created_at, paid_at)
VALUES ('209912130001', 'COUNTER', 'COUNTER_CASHIER', 'MAKING', 'E0000001', 20, 0, 20, 'CASH', '2099-12-13', '2099-12-13'),
       ('209912130002', 'COUNTER', 'COUNTER_CASHIER', 'MAKING', 'E0000001', 20, 0, 20, 'CASH', '2099-12-13', '2099-12-13');
INSERT dbo.order_item (order_id, item_line, product_id, size, sugar_level, ice_level, temp_level, qty, unit_price)
SELECT o.order_id, p.line, p.product_id, 'MEDIUM', 'FULL', 'REGULAR', 'COLD', 1, 10
FROM (VALUES ('209912130001'), ('209912130002')) AS o(order_id)
CROSS JOIN (VALUES (1, 'P0000001'), (2, 'P0000003')) AS p(line, product_id);
INSERT dbo.order_material_usage (order_id, material_id, qty)
SELECT o.order_id, m.material_id, 1
FROM (VALUES ('209912130001'), ('209912130002')) AS o(order_id)
CROSS JOIN (VALUES ('M9900001'), ('M9900002')) AS m(material_id);
INSERT dbo.inv_stock_log (material_id, log_type, qty, order_id, employee_id, created_at)
SELECT material_id, 'SALE', qty, order_id, 'E0000001', '2099-12-13'
FROM dbo.order_material_usage WHERE order_id IN ('209912130001','209912130002');
GO
PRINT N'PASS 第十三周基线已建立：P=10、Q=8，补货单与订单就绪';
