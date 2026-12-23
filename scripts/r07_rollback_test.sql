:ON ERROR EXIT
-- 仅用于带初始待支付订单的独立验收库。每次故障均回滚夹具及过程内的写入。
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET QUOTED_IDENTIFIER ON;
IF @@TRANCOUNT <> 0 OR DB_NAME() NOT LIKE 'MilkTeaShop[_]week11[_]week13[_]r07[_]%'
   OR NOT EXISTS (SELECT 1 FROM sys.extended_properties WHERE class=0
                  AND name='milktea_schema_version' AND CONVERT(varchar(10),value)='2.6')
    THROW 51410, N'请在独立 R07 验收库的新会话中执行。', 1;

DECLARE @id char(12)='202609160005', @case int=1, @err int;
IF NOT EXISTS (SELECT 1 FROM dbo.shop_order WHERE order_id=@id AND order_status='PENDING')
   OR (SELECT COUNT(*) FROM dbo.order_material_usage WHERE order_id=@id) <> 6
    THROW 51411, N'缺少待支付种子订单及六条耗用快照。', 1;

SELECT material_id, stock_qty, reserved_qty INTO #before FROM dbo.item_material;
DECLARE @audits bigint=(SELECT COUNT_BIG(*) FROM dbo.inv_stock_audit);
WHILE @case <= 3
BEGIN
    BEGIN TRANSACTION;
    IF @case IN (1,2)
        DELETE dbo.order_material_usage WHERE order_id=@id;
    ELSE
        UPDATE dbo.item_material SET reserved_qty=0 WHERE material_id='M0000007';
    EXECUTE AS USER='login_app';
    SET @err=0;
    BEGIN TRY
        IF @case=2
            EXEC dbo.usp_order_cancel @order_id=@id;
        ELSE
            EXEC dbo.usp_order_pay @order_id=@id, @pay_method='ONLINE',
                 @pay_txn_no='R07-ROLLBACK', @paid_at='2026-12-23T10:00:00';
    END TRY
    BEGIN CATCH
        SET @err=ERROR_NUMBER();
    END CATCH;
    IF XACT_STATE() <> 0 ROLLBACK;
    REVERT;
    IF @err <> CASE WHEN @case=3 THEN 52002 ELSE 52006 END
        THROW 51412, N'未按预期拒绝缺快照或预占不足的订单。', 1;
    IF NOT EXISTS (SELECT 1 FROM dbo.shop_order WHERE order_id=@id AND order_status='PENDING'
                   AND paid_at IS NULL AND pay_txn_no IS NULL)
       OR EXISTS (SELECT 1 FROM dbo.inv_stock_log WHERE order_id=@id)
       OR (SELECT COUNT_BIG(*) FROM dbo.inv_stock_audit) <> @audits
       OR (SELECT COUNT(*) FROM dbo.order_material_usage WHERE order_id=@id) <> 6
       OR EXISTS (SELECT * FROM #before EXCEPT SELECT material_id, stock_qty, reserved_qty FROM dbo.item_material)
        THROW 51413, N'回滚后订单、库存、流水、耗用快照或审计发生变化。', 1;
    PRINT CONCAT(N'PASS R07 过程异常回滚 ',@case,N' 错误号 ',@err);
    SET @case+=1;
END;
DROP TABLE #before;
