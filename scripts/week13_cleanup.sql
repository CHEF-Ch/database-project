:ON ERROR EXIT
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;

-- 第十三周① 双会话基线：清理脚本（实验全部结束后删除第十三周夹具）
IF DB_NAME() NOT LIKE 'MilkTeaShop[_]week11[_]week13%'
    THROW 51990, N'请在独立第十三周验收库执行（库名以 MilkTeaShop_week11_week13 开头）。', 1;
GO

DELETE dbo.inv_stock_log WHERE order_id IN ('209912130001','209912130002','209912130011','209912130012')
                         OR restock_id IN ('R9913001','R9913002','R9913003');
DELETE dbo.order_material_usage WHERE order_id IN ('209912130001','209912130002','209912130011','209912130012');
DELETE dbo.shop_order WHERE order_id IN ('209912130001','209912130002','209912130011','209912130012');
DELETE dbo.inv_restock_item WHERE restock_id IN ('R9913001','R9913002','R9913003');
DELETE dbo.inv_restock WHERE restock_id IN ('R9913001','R9913002','R9913003');
DELETE dbo.item_material WHERE material_id IN ('M9900001','M9900002');
DELETE dbo.inv_stock_audit WHERE material_id IN ('M9900001','M9900002');
GO
PRINT N'PASS 第十三周夹具已清理';
