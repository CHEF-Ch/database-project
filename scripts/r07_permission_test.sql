:ON ERROR EXIT
/* ============================================================================
   r07_permission_test.sql —— R07 订单写权限收窄：正反例权限矩阵（v2.6）
   ----------------------------------------------------------------------------
   运行（在 v2.6 验证库上，Windows 认证，需能 IMPERSONATE）：
     sqlcmd -S ".\SQLEXPRESS" -E -C -d MilkTeaShop_v26_verify -i scripts/r07_permission_test.sql
   说明：
     · 正例证明 role_app 靠所有权链仍能通过过程写订单、读表与充值（F03 残留）不受影响，
       且 role_manager 获得退款过程执行权；
     · 反例证明 role_app 直写订单表被拒（229）、退款过程被拒（229）、DDL/GRANT 被拒；
     · 所有写操作在事务里回滚，不污染数据。
   ============================================================================ */

IF @@TRANCOUNT <> 0 OR NOT EXISTS (
    SELECT 1 FROM sys.extended_properties WHERE class=0 AND name='milktea_schema_version'
    AND CONVERT(varchar(10),value)='2.6'
)
    THROW 51402, N'请在独立 v2.6 测试库的新会话中执行。', 1;
SET NOCOUNT ON;
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;
GO

CREATE TABLE #results (
    test_id     nvarchar(10)  NOT NULL,
    description nvarchar(250) NOT NULL,
    passed      bit           NOT NULL,
    detail      nvarchar(100) NULL
);
GO

/* --------------------------------------------------------------------------
   P1  role_app 能通过过程下单（PENDING，1 杯 P0000001，事务回滚）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int;
EXECUTE AS USER = 'login_app';
BEGIN TRY
    BEGIN TRAN;
    EXEC dbo.usp_order_create
        @order_id='202612209901', @channel='COUNTER', @order_mode='COUNTER_SELF',
        @order_status='PENDING', @member_id='C0000001', @employee_id='E0000001',
        @item_subtotal=12.00, @coupon_discount=0.00, @total_amount=12.00,
        @pay_method=NULL, @created_at='2026-12-20 10:00:00', @paid_at=NULL,
        @items_json=N'[{"item_line":1,"product_id":"P0000001","size":"MEDIUM","qty":1,"unit_price":"12.00","sugar_level":"FULL","ice_level":"REGULAR","temp_level":"COLD","addons":[]}]',
        @usages_json=N'[{"material_id":"M0000001","qty":"30.00"},{"material_id":"M0000002","qty":"150.00"},{"material_id":"M0000003","qty":"5.00"},{"material_id":"M0000006","qty":"20.00"},{"material_id":"M0000007","qty":"1.00"}]',
        @platform_json=NULL, @member_coupon_id=NULL;
    ROLLBACK TRAN;
    SET @ok = 1; SET @err = 0;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRAN;
    SET @ok = 0; SET @err = ERROR_NUMBER();
END CATCH;
REVERT;
INSERT #results VALUES (N'P1', N'role_app EXEC usp_order_create(PENDING) 应成功', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   P2  role_app 仍能读订单（SELECT 保留）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int, @dummy char(12);
EXECUTE AS USER = 'login_app';
BEGIN TRY
    SELECT @dummy = MIN(order_id) FROM dbo.shop_order;
    SET @ok = 1; SET @err = 0;
END TRY
BEGIN CATCH
    SET @ok = 0; SET @err = ERROR_NUMBER();
END CATCH;
REVERT;
INSERT #results VALUES (N'P2', N'role_app 读 shop_order 应成功（SELECT 保留）', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   P3  role_app 仍能写会员余额（F03 充值残留，非订单路径，应保留）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int;
EXECUTE AS USER = 'login_app';
BEGIN TRY
    BEGIN TRAN;
    UPDATE dbo.member_member SET balance = balance + 0 WHERE member_id = 'C0000001';
    ROLLBACK TRAN;
    SET @ok = 1; SET @err = 0;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRAN;
    SET @ok = 0; SET @err = ERROR_NUMBER();
END CATCH;
REVERT;
INSERT #results VALUES (N'P3', N'role_app 写 member_member（F03 残留）应成功', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   P4  role_manager 获得退款过程执行权（坏订单应报 52003，而非 229 无权限）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int;
EXECUTE AS USER = 'login_manager';
BEGIN TRY
    BEGIN TRANSACTION;
    EXEC dbo.usp_order_refund @order_id = '999912319999';
    SET @ok = 0; SET @err = 0;
END TRY
BEGIN CATCH
    SET @err = ERROR_NUMBER();
    SET @ok = CASE WHEN ERROR_NUMBER() = 52003 THEN 1 ELSE 0 END;
END CATCH;
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
REVERT;
INSERT #results VALUES (N'P4', N'role_manager EXEC usp_order_refund 应到达业务校验（52003）', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   N1  role_app 直插 shop_order 应被拒（229）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int;
EXECUTE AS USER = 'login_app';
BEGIN TRY
    BEGIN TRANSACTION;
    INSERT dbo.shop_order (order_id, channel, order_mode, order_status, member_id, employee_id, item_subtotal, coupon_discount, total_amount, created_at)
    VALUES ('202612209902', 'COUNTER', 'COUNTER_SELF', 'PENDING', NULL, 'E0000001', 12.00, 0.00, 12.00, SYSDATETIME());
    SET @ok = 0; SET @err = 0;
END TRY
BEGIN CATCH
    SET @err = ERROR_NUMBER();
    SET @ok = CASE WHEN ERROR_NUMBER() = 229 THEN 1 ELSE 0 END;
END CATCH;
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
REVERT;
INSERT #results VALUES (N'N1', N'role_app 直插 shop_order 应被拒（229）', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   N2  role_app 直改 shop_order 应被拒（229）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int;
EXECUTE AS USER = 'login_app';
BEGIN TRY
    BEGIN TRANSACTION;
    UPDATE dbo.shop_order SET order_status = 'PAID' WHERE order_id = '202609160005';
    SET @ok = 0; SET @err = 0;
END TRY
BEGIN CATCH
    SET @err = ERROR_NUMBER();
    SET @ok = CASE WHEN ERROR_NUMBER() = 229 THEN 1 ELSE 0 END;
END CATCH;
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
REVERT;
INSERT #results VALUES (N'N2', N'role_app 直改 shop_order 应被拒（229）', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   N3  role_app 直插 order_item 应被拒（229）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int;
EXECUTE AS USER = 'login_app';
BEGIN TRY
    BEGIN TRANSACTION;
    INSERT dbo.order_item (order_id, item_line, product_id, size, qty, unit_price)
    VALUES ('202609160005', 99, 'P0000001', 'MEDIUM', 1, 12.00);
    SET @ok = 0; SET @err = 0;
END TRY
BEGIN CATCH
    SET @err = ERROR_NUMBER();
    SET @ok = CASE WHEN ERROR_NUMBER() = 229 THEN 1 ELSE 0 END;
END CATCH;
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
REVERT;
INSERT #results VALUES (N'N3', N'role_app 直插 order_item 应被拒（229）', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   N4  role_app 直改 item_material 应被拒（229）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int;
EXECUTE AS USER = 'login_app';
BEGIN TRY
    BEGIN TRANSACTION;
    UPDATE dbo.item_material SET reserved_qty = reserved_qty + 0 WHERE material_id = 'M0000001';
    SET @ok = 0; SET @err = 0;
END TRY
BEGIN CATCH
    SET @err = ERROR_NUMBER();
    SET @ok = CASE WHEN ERROR_NUMBER() = 229 THEN 1 ELSE 0 END;
END CATCH;
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
REVERT;
INSERT #results VALUES (N'N4', N'role_app 直改 item_material 应被拒（229）', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   N5  role_app 直插 inv_stock_log 应被拒（229）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int;
EXECUTE AS USER = 'login_app';
BEGIN TRY
    BEGIN TRANSACTION;
    INSERT dbo.inv_stock_log (material_id, log_type, qty, employee_id, created_at)
    VALUES ('M0000001', 'LOSS', 1, 'E0000001', SYSDATETIME());
    SET @ok = 0; SET @err = 0;
END TRY
BEGIN CATCH
    SET @err = ERROR_NUMBER();
    SET @ok = CASE WHEN ERROR_NUMBER() = 229 THEN 1 ELSE 0 END;
END CATCH;
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
REVERT;
INSERT #results VALUES (N'N5', N'role_app 直插 inv_stock_log 应被拒（229）', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   N6  role_app 直改 mkt_member_coupon 应被拒（229）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int;
EXECUTE AS USER = 'login_app';
BEGIN TRY
    BEGIN TRANSACTION;
    UPDATE dbo.mkt_member_coupon SET coupon_status = 'USED' WHERE member_coupon_id = 1;
    SET @ok = 0; SET @err = 0;
END TRY
BEGIN CATCH
    SET @err = ERROR_NUMBER();
    SET @ok = CASE WHEN ERROR_NUMBER() = 229 THEN 1 ELSE 0 END;
END CATCH;
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
REVERT;
INSERT #results VALUES (N'N6', N'role_app 直改 mkt_member_coupon 应被拒（229）', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   N7  role_app 直插 order_material_usage 应被拒（229）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int;
EXECUTE AS USER = 'login_app';
BEGIN TRY
    BEGIN TRANSACTION;
    INSERT dbo.order_material_usage (order_id, material_id, qty)
    VALUES ('202609160005', 'M0000001', 1.00);
    SET @ok = 0; SET @err = 0;
END TRY
BEGIN CATCH
    SET @err = ERROR_NUMBER();
    SET @ok = CASE WHEN ERROR_NUMBER() = 229 THEN 1 ELSE 0 END;
END CATCH;
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
REVERT;
INSERT #results VALUES (N'N7', N'role_app 直插 order_material_usage 应被拒（229）', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   N8  role_app 调退款过程应被拒（229，无 EXECUTE）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int;
EXECUTE AS USER = 'login_app';
BEGIN TRY
    BEGIN TRANSACTION;
    EXEC dbo.usp_order_refund @order_id = '202609160005';
    SET @ok = 0; SET @err = 0;
END TRY
BEGIN CATCH
    SET @err = ERROR_NUMBER();
    SET @ok = CASE WHEN ERROR_NUMBER() = 229 THEN 1 ELSE 0 END;
END CATCH;
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
REVERT;
INSERT #results VALUES (N'N8', N'role_app EXEC usp_order_refund 应被拒（229）', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   N9  店员调退款过程应被拒（229）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int;
EXECUTE AS USER = 'login_clerk';
BEGIN TRY
    BEGIN TRANSACTION;
    EXEC dbo.usp_order_refund @order_id = '202609160005';
    SET @ok = 0; SET @err = 0;
END TRY
BEGIN CATCH
    SET @err = ERROR_NUMBER();
    SET @ok = CASE WHEN ERROR_NUMBER() = 229 THEN 1 ELSE 0 END;
END CATCH;
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
REVERT;
INSERT #results VALUES (N'N9', N'role_cashier EXEC usp_order_refund 应被拒（229）', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   N10 顾客调退款过程应被拒（229）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int;
EXECUTE AS USER = 'login_customer';
BEGIN TRY
    BEGIN TRANSACTION;
    EXEC dbo.usp_order_refund @order_id = '202609160005';
    SET @ok = 0; SET @err = 0;
END TRY
BEGIN CATCH
    SET @err = ERROR_NUMBER();
    SET @ok = CASE WHEN ERROR_NUMBER() = 229 THEN 1 ELSE 0 END;
END CATCH;
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
REVERT;
INSERT #results VALUES (N'N10', N'role_customer EXEC usp_order_refund 应被拒（229）', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   N11 role_app 建表（DDL）应被拒（262）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int;
EXECUTE AS USER = 'login_app';
BEGIN TRY
    BEGIN TRANSACTION;
    CREATE TABLE dbo.__r07_ddl_test (x int);
    DROP TABLE dbo.__r07_ddl_test;
    SET @ok = 0; SET @err = 0;
END TRY
BEGIN CATCH
    SET @err = ERROR_NUMBER();
    SET @ok = CASE WHEN ERROR_NUMBER() = 262 THEN 1 ELSE 0 END;
END CATCH;
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
REVERT;
INSERT #results VALUES (N'N11', N'role_app 建表（DDL）应被拒（262）', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   N12 role_app 授权（GRANT）应被拒（任意错误号，只要失败）
   -------------------------------------------------------------------------- */
DECLARE @ok bit, @err int;
EXECUTE AS USER = 'login_app';
BEGIN TRY
    BEGIN TRANSACTION;
    GRANT SELECT ON dbo.shop_order TO role_manager;
    SET @ok = 0; SET @err = 0;
END TRY
BEGIN CATCH
    SET @err = ERROR_NUMBER();
    SET @ok = 1;   -- 只要被拒即通过；具体错误号记入 detail
END CATCH;
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
REVERT;
INSERT #results VALUES (N'N12', N'role_app 授权（GRANT）应被拒', @ok, CAST(@err AS nvarchar(20)));
GO

/* --------------------------------------------------------------------------
   汇总
   -------------------------------------------------------------------------- */
SELECT
      COUNT(*)                                                        AS total
    , SUM(CASE WHEN passed = 1 THEN 1 ELSE 0 END)                     AS passed
    , SUM(CASE WHEN passed = 0 THEN 1 ELSE 0 END)                     AS failed
    , CASE WHEN SUM(CASE WHEN passed = 0 THEN 1 ELSE 0 END) = 0
             THEN N'ALL PASSED' ELSE N'HAS FAILURES' END              AS result
FROM #results;

SELECT test_id, description, passed, detail
FROM #results
ORDER BY test_id;

IF (SELECT COUNT(*) FROM #results) <> 16 OR EXISTS (SELECT 1 FROM #results WHERE passed = 0)
    THROW 51401, N'R07 权限矩阵失败或未完整执行。', 1;
DROP TABLE #results;
GO

-- 元数据可见不应扩大执行权限。检查全部八张表，发券的 INSERT 仍须保留。
EXECUTE AS USER = 'login_manager';
IF (SELECT COUNT(*) FROM sys.procedures
    WHERE schema_id = SCHEMA_ID('dbo') AND name IN
    ('usp_order_create','usp_order_pay','usp_order_cancel','usp_order_making','usp_order_refund')) <> 5
    THROW 51403, N'经理健康检查无法识别全部订单过程。', 1;
REVERT;
EXECUTE AS USER = 'login_app';
IF EXISTS (
    SELECT 1 FROM (VALUES
        ('shop_order'), ('order_item'), ('order_item_addon'), ('order_platform'),
        ('order_material_usage'), ('item_material'), ('inv_stock_log'), ('mkt_member_coupon')
    ) AS t(tbl)
    WHERE ISNULL(HAS_PERMS_BY_NAME('dbo.'+tbl, 'OBJECT', 'UPDATE'), 1) <> 0
       OR ISNULL(HAS_PERMS_BY_NAME('dbo.'+tbl, 'OBJECT', 'DELETE'), 1) <> 0
       OR ISNULL(HAS_PERMS_BY_NAME('dbo.'+tbl, 'OBJECT', 'INSERT'), -1)
          <> CASE WHEN tbl='mkt_member_coupon' THEN 1 ELSE 0 END
)
    THROW 51404, N'订单相关表直写权限不符合 R07。', 1;
REVERT;
PRINT N'PASS 经理可见五个过程，应用账户八张表权限符合预期';
GO
