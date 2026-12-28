-- 共享顾客登录不能自行指定会员。仅受信任的应用连接可建立短期绑定，
-- 业务连接必须同时具有匹配的 SQL 会话号和随机票据。票据不发给浏览器。
IF OBJECT_ID('dbo.member_scope','U') IS NULL
    CREATE TABLE dbo.member_scope(
        session_id int NOT NULL CONSTRAINT PK_member_scope PRIMARY KEY,
        ticket binary(32) NOT NULL,
        member_id char(8) NOT NULL,
        expires_at datetime2(0) NOT NULL
    );
IF USER_ID(N'order_number_reader') IS NULL CREATE USER order_number_reader WITHOUT LOGIN;
GRANT SELECT (order_id) ON dbo.shop_order TO order_number_reader;
GO
CREATE OR ALTER PROCEDURE dbo.usp_member_scope
    @sid int, @ticket binary(32), @username nvarchar(30)=NULL, @member_id char(8)=NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @member_id IS NULL
    BEGIN
        DELETE FROM dbo.member_scope WHERE session_id=@sid AND ticket=@ticket;
        RETURN;
    END;
    IF NOT EXISTS (SELECT 1 FROM sys.security_policies WHERE object_id=OBJECT_ID('dbo.member_policy')
                   AND is_enabled=1) OR
       (SELECT COUNT(*) FROM sys.security_predicates WHERE object_id=OBJECT_ID('dbo.member_policy'))<>15
        THROW 51505, N'会员访问策略未就绪。', 1;
    IF NOT EXISTS (SELECT 1 FROM dbo.app_user WHERE username=@username AND is_active=1
                   AND role_code='customer' AND member_id=@member_id)
        THROW 51504, N'会员身份失效，请重新登录。', 1;
    DELETE FROM dbo.member_scope WHERE session_id=@sid OR expires_at<=SYSUTCDATETIME();
    INSERT dbo.member_scope(session_id,ticket,member_id,expires_at)
        VALUES(@sid,@ticket,@member_id,DATEADD(minute,5,SYSUTCDATETIME()));
END;
GO
GRANT EXECUTE ON dbo.usp_member_scope TO role_app;
GRANT VIEW DEFINITION ON dbo.member_scope TO role_manager;
GRANT VIEW DEFINITION ON dbo.usp_member_scope TO role_manager;
-- 顾客写操作沿用 R07 过程。共享登录只允许读取，不能写入或改预占。
REVOKE INSERT ON dbo.shop_order FROM role_customer;
REVOKE INSERT ON dbo.order_item FROM role_customer;
REVOKE INSERT ON dbo.order_item_addon FROM role_customer;
REVOKE UPDATE ON dbo.item_material (reserved_qty) FROM role_customer;
GO
-- 重部署时在同一迁移事务内替换谓词，失败则整体回滚。
IF EXISTS (SELECT 1 FROM sys.security_policies WHERE object_id=OBJECT_ID(N'dbo.member_policy'))
    DROP SECURITY POLICY dbo.member_policy;
DROP FUNCTION IF EXISTS dbo.fn_order_visible;
GO
CREATE OR ALTER FUNCTION dbo.fn_member_visible(@id char(8))
RETURNS TABLE WITH SCHEMABINDING
AS RETURN
    SELECT 1 AS allowed
    WHERE USER_NAME()=N'order_number_reader'
       OR (IS_MEMBER(N'role_customer')=0 AND SESSION_CONTEXT(N'member_ticket') IS NULL)
       OR EXISTS (SELECT 1 FROM dbo.member_scope s
                  WHERE s.session_id=@@SPID AND s.member_id=@id
                    AND s.ticket=TRY_CONVERT(binary(32),SESSION_CONTEXT(N'member_ticket'))
                    AND s.expires_at>SYSUTCDATETIME());
GO
CREATE OR ALTER FUNCTION dbo.fn_order_visible(@id char(12))
RETURNS TABLE WITH SCHEMABINDING
AS RETURN
    SELECT 1 AS allowed
    WHERE (IS_MEMBER(N'role_customer')=0 AND SESSION_CONTEXT(N'member_ticket') IS NULL)
       OR EXISTS (SELECT 1 FROM dbo.shop_order o
                  CROSS APPLY dbo.fn_member_visible(o.member_id) v WHERE o.order_id=@id);
GO
CREATE SECURITY POLICY dbo.member_policy
    ADD FILTER PREDICATE dbo.fn_member_visible(member_id) ON dbo.member_member,
    ADD FILTER PREDICATE dbo.fn_member_visible(member_id) ON dbo.member_point_log,
    ADD FILTER PREDICATE dbo.fn_member_visible(member_id) ON dbo.member_balance_log,
    ADD FILTER PREDICATE dbo.fn_member_visible(member_id) ON dbo.mkt_member_coupon,
    ADD FILTER PREDICATE dbo.fn_member_visible(member_id) ON dbo.mkt_coupon_order_event,
    ADD FILTER PREDICATE dbo.fn_member_visible(member_id) ON dbo.shop_order,
    ADD FILTER PREDICATE dbo.fn_order_visible(order_id) ON dbo.order_item,
    ADD FILTER PREDICATE dbo.fn_order_visible(order_id) ON dbo.order_item_addon,
    ADD FILTER PREDICATE dbo.fn_order_visible(order_id) ON dbo.order_platform,
    ADD FILTER PREDICATE dbo.fn_order_visible(order_id) ON dbo.order_material_usage,
    ADD BLOCK PREDICATE dbo.fn_member_visible(member_id) ON dbo.shop_order AFTER INSERT,
    ADD BLOCK PREDICATE dbo.fn_member_visible(member_id) ON dbo.shop_order AFTER UPDATE,
    ADD BLOCK PREDICATE dbo.fn_member_visible(member_id) ON dbo.member_balance_log AFTER INSERT,
    ADD BLOCK PREDICATE dbo.fn_member_visible(member_id) ON dbo.member_point_log AFTER INSERT,
    ADD BLOCK PREDICATE dbo.fn_member_visible(member_id) ON dbo.mkt_member_coupon AFTER INSERT
    WITH (STATE=ON, SCHEMABINDING=ON);
GO
GRANT VIEW DEFINITION ON OBJECT::dbo.member_policy TO role_manager;
GRANT VIEW DEFINITION ON OBJECT::dbo.member_policy TO role_app;
GO
-- 顾客可见订单号不是全天最大号。隔离的无登录主体仅用于带范围锁的取号。
CREATE OR ALTER PROCEDURE dbo.usp_next_order_sequence @lo char(12), @hi char(12)
WITH EXECUTE AS 'order_number_reader'
AS
BEGIN
    SET NOCOUNT ON;
    SELECT ISNULL(MAX(TRY_CAST(RIGHT(order_id,4) AS int)),0)+1
    FROM dbo.shop_order WITH (UPDLOCK,HOLDLOCK)
    WHERE order_id>=@lo AND order_id<@hi;
END;
GO
GRANT EXECUTE ON dbo.usp_next_order_sequence TO role_app;
GRANT VIEW DEFINITION ON dbo.usp_next_order_sequence TO role_manager;
GO
