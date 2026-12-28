-- 创建只接受计划量。库存登录没有单头、明细的直接写权限。
CREATE OR ALTER PROCEDURE dbo.usp_create_restock
    @restock_id char(8), @supplier_name nvarchar(100), @employee_id char(8),
    @created_at datetime2(0), @lines nvarchar(max)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    SET IMPLICIT_TRANSACTIONS OFF;
    DECLARE @own bit=IIF(@@TRANCOUNT=0,1,0);
    BEGIN TRY
        IF @own=1 BEGIN TRANSACTION;
        IF NULLIF(LTRIM(RTRIM(@supplier_name)),N'') IS NULL OR ISNULL(ISJSON(@lines),0)<>1
            THROW 51502, N'请提供供应商与补货明细。', 1;
        INSERT dbo.inv_restock(restock_id,supplier_name,restock_status,employee_id,created_at)
            VALUES(@restock_id,@supplier_name,'PENDING',@employee_id,@created_at);
        INSERT dbo.inv_restock_item(restock_id,material_id,qty)
            SELECT @restock_id,material_id,qty FROM OPENJSON(@lines)
            WITH (material_id varchar(100) 'strict $.material_id', qty decimal(10,2) 'strict $.qty');
        IF @@ROWCOUNT=0 THROW 51203, N'补货单不能没有明细。', 1;
        IF @own=1 COMMIT;
    END TRY
    BEGIN CATCH
        IF @own=1 AND XACT_STATE()<>0 ROLLBACK;
        THROW;
    END CATCH;
END;
GO
-- @quantities 例 {"M0000001":"1.50"}，只列本次到货的原料。
-- 旧调用可对待验收单整单收货。部分验收必须携带页面读取的批次号。
CREATE OR ALTER PROCEDURE dbo.usp_receive_restock
    @restock_id char(8), @employee_id char(8), @received_at datetime2(0)=NULL,
    @quantities nvarchar(max)=NULL, @expected_no int=0
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    SET IMPLICIT_TRANSACTIONS OFF;
    DECLARE @own bit=IIF(@@TRANCOUNT=0,1,0), @old sql_variant=SESSION_CONTEXT(N'employee_id');
    DECLARE @status varchar(20), @n int, @material_id char(8), @qty decimal(10,2);
    SET @received_at=ISNULL(@received_at,SYSDATETIME());
    BEGIN TRY
        IF @own=1 BEGIN TRANSACTION;
        SELECT @status=restock_status, @n=receipt_no
        FROM dbo.inv_restock WITH (UPDLOCK,HOLDLOCK) WHERE restock_id=@restock_id;
        IF @status IS NULL OR @status NOT IN ('PENDING','PARTIAL') OR @expected_no IS NULL OR @n<>@expected_no
        BEGIN
            IF @own=1 COMMIT;
            SELECT 0 AS affected;
            RETURN;
        END;
        IF NOT EXISTS (SELECT 1 FROM dbo.staff_employee WHERE employee_id=@employee_id AND employ_status='ACTIVE')
            THROW 51202, N'验收员工不存在或已停用。', 1;

        DECLARE @items TABLE (material_id char(8) PRIMARY KEY, qty decimal(10,2) NOT NULL);
        IF @quantities IS NULL
            INSERT @items SELECT material_id,qty-received_qty
            FROM dbo.inv_restock_item WITH (UPDLOCK,HOLDLOCK)
            WHERE restock_id=@restock_id AND qty>received_qty;
        ELSE
        BEGIN
            IF ISNULL(ISJSON(@quantities),0)<>1 OR LEFT(LTRIM(@quantities),1)<>'{'
                THROW 51502, N'实收明细格式无效。', 1;
            IF EXISTS (SELECT 1 FROM OPENJSON(@quantities)
                       WHERE LEN([key])<>8 OR [key] LIKE '%[^A-Z0-9]%' OR type NOT IN (1,2)
                       OR [value] LIKE '%[^0-9.]%' OR TRY_CONVERT(decimal(10,2),[value]) IS NULL
                       OR TRY_CONVERT(decimal(10,2),[value])<=0
                       OR (CHARINDEX('.', [value])>0 AND LEN([value])-CHARINDEX('.', [value])>2))
               OR EXISTS (SELECT 1 FROM OPENJSON(@quantities) GROUP BY [key] COLLATE DATABASE_DEFAULT HAVING COUNT(*)>1)
                THROW 51502, N'实收明细重复或数量无效。', 1;
            INSERT @items SELECT [key],CONVERT(decimal(10,2),[value]) FROM OPENJSON(@quantities);
        END;
        IF NOT EXISTS (SELECT 1 FROM @items)
            THROW 51203, N'补货单必须至少有一项正数入库明细。', 1;
        IF EXISTS (SELECT 1 FROM @items a LEFT JOIN dbo.inv_restock_item i WITH (UPDLOCK,HOLDLOCK)
                   ON i.restock_id=@restock_id AND i.material_id=a.material_id
                   WHERE i.material_id IS NULL OR a.qty>i.qty-i.received_qty)
            THROW 51503, N'实收原料不属于本单或超出未收数量。', 1;

        EXEC sys.sp_set_session_context @key=N'employee_id', @value=@employee_id;
        DECLARE receipts CURSOR LOCAL FAST_FORWARD FOR SELECT material_id,qty FROM @items ORDER BY material_id;
        OPEN receipts;
        FETCH NEXT FROM receipts INTO @material_id,@qty;
        WHILE @@FETCH_STATUS=0
        BEGIN
            UPDATE dbo.item_material SET stock_qty=stock_qty+@qty WHERE material_id=@material_id;
            IF @@ROWCOUNT<>1 THROW 51204, N'原料不存在。', 1;
            UPDATE dbo.inv_restock_item SET received_qty=received_qty+@qty
                WHERE restock_id=@restock_id AND material_id=@material_id;
            INSERT dbo.inv_stock_log(material_id,log_type,qty,restock_id,employee_id,created_at)
                VALUES(@material_id,'IN',@qty,@restock_id,@employee_id,@received_at);
            FETCH NEXT FROM receipts INTO @material_id,@qty;
        END;
        CLOSE receipts;
        DEALLOCATE receipts;
        EXEC sys.sp_set_session_context @key=N'employee_id', @value=@old;

        SET @status=CASE WHEN EXISTS (SELECT 1 FROM dbo.inv_restock_item
                    WHERE restock_id=@restock_id AND received_qty<qty) THEN 'PARTIAL' ELSE 'RECEIVED' END;
        UPDATE dbo.inv_restock SET restock_status=@status, receipt_no=receipt_no+1,
            received_at=CASE WHEN @status='RECEIVED' THEN @received_at END
            WHERE restock_id=@restock_id;
        IF @own=1 COMMIT;
        SELECT 1 AS affected;
    END TRY
    BEGIN CATCH
        IF @own=1 AND XACT_STATE()<>0 ROLLBACK;
        EXEC sys.sp_set_session_context @key=N'employee_id', @value=@old;
        THROW;
    END CATCH
END;
GO
CREATE OR ALTER PROCEDURE dbo.usp_cancel_restock @restock_id char(8)
AS
BEGIN
    SET NOCOUNT ON;
    UPDATE dbo.inv_restock SET restock_status='CANCELLED'
        WHERE restock_id=@restock_id AND restock_status='PENDING' AND receipt_no=0;
    SELECT @@ROWCOUNT AS affected;
END;
GO
GRANT EXECUTE ON dbo.usp_cancel_restock TO role_stock_keeper;
GRANT EXECUTE ON dbo.usp_create_restock TO role_stock_keeper;
GRANT VIEW DEFINITION ON dbo.usp_create_restock TO role_manager;
GRANT EXECUTE ON dbo.usp_receive_restock TO role_stock_keeper;
GRANT VIEW DEFINITION ON dbo.usp_cancel_restock TO role_manager;
REVOKE INSERT, UPDATE ON dbo.inv_restock FROM role_stock_keeper;
REVOKE INSERT, UPDATE ON dbo.inv_restock_item FROM role_stock_keeper;
GO
