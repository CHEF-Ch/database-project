:ON ERROR EXIT
-- 从仓库根目录以 sqlcmd 部署。先确认旧单的入库流水和明细逐项相符。
SET XACT_ABORT ON;
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
IF DB_NAME() IN ('master','model','msdb','tempdb','MilkTeaShop','MilkTeaShop_v01')
    THROW 51500, N'请选择独立的迁移副本。', 1;
BEGIN TRANSACTION;
DECLARE @version varchar(10) = (SELECT CONVERT(varchar(10), value)
    FROM sys.extended_properties WHERE class=0 AND name=N'milktea_schema_version');
IF ISNULL(@version, '') NOT IN ('2.6','2.7')
    THROW 51500, N'请先部署 v2.6。', 1;

IF @version = '2.6'
BEGIN
    IF EXISTS (
        SELECT 1 FROM (
            SELECT i.restock_id, i.material_id, CASE WHEN r.restock_status='RECEIVED' THEN i.qty ELSE 0 END AS expected
            FROM dbo.inv_restock_item i WITH (HOLDLOCK)
            JOIN dbo.inv_restock r WITH (HOLDLOCK) ON r.restock_id=i.restock_id
        ) p FULL JOIN (
            SELECT restock_id,material_id,SUM(qty) AS actual FROM dbo.inv_stock_log WITH (HOLDLOCK)
            WHERE log_type='IN' GROUP BY restock_id,material_id
        ) a ON a.restock_id=p.restock_id AND a.material_id=p.material_id
        WHERE p.restock_id IS NULL OR p.expected <> ISNULL(a.actual,0)
    ) THROW 51501, N'旧补货单与入库流水不一致，请先核对。', 1;
    ALTER TABLE dbo.inv_restock DROP CONSTRAINT CK_inv_restock_restock_status;
    ALTER TABLE dbo.inv_restock ADD CONSTRAINT CK_inv_restock_restock_status
        CHECK (restock_status IN ('PENDING','PARTIAL','RECEIVED','CANCELLED'));
    ALTER TABLE dbo.inv_restock ADD receipt_no int NOT NULL
        CONSTRAINT DF_restock_receipt_no DEFAULT 0;
    ALTER TABLE dbo.inv_restock_item ADD received_qty decimal(10,2) NOT NULL
        CONSTRAINT DF_restock_received_qty DEFAULT 0;
    EXEC(N'UPDATE i SET received_qty=i.qty
           FROM dbo.inv_restock_item i JOIN dbo.inv_restock r ON r.restock_id=i.restock_id
           WHERE r.restock_status=''RECEIVED'';
           UPDATE dbo.inv_restock SET receipt_no=1 WHERE restock_status=''RECEIVED'';
           ALTER TABLE dbo.inv_restock_item ADD CONSTRAINT CK_restock_received_qty
               CHECK (received_qty BETWEEN 0 AND qty);');
END;
GO
:r sql/restock_v27.sql
:r sql/member_security.sql

EXEC sys.sp_updateextendedproperty @name=N'milktea_schema_version', @value=N'2.7';
COMMIT TRANSACTION;
GO
