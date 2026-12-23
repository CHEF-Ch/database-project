:ON ERROR EXIT
-- ============================================================================
-- migration_v2_6_order_permissions.sql —— R07 订单写权限收窄（v2.5 → v2.6）
-- ----------------------------------------------------------------------------
-- 只加过程 + 权限，表结构不变（结构指纹仍为 V25）。业务过程、权限和版本标记一起提交。
-- 前置：目标库必须是 v2.5（或已迁移到 2.6 的可重跑状态）。
-- 从仓库根目录运行（同 migration_v2_4 口径）。
-- ============================================================================
SET XACT_ABORT ON;
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;
IF COALESCE((SELECT CONVERT(VARCHAR(10), value) FROM sys.extended_properties
             WHERE class = 0 AND name = N'milktea_schema_version'), '') NOT IN ('2.5', '2.6')
    THROW 51400, N'请先部署 v2.5。', 1;
BEGIN TRANSACTION;
GO

:r sql/order_write.sql

-- ---------------------------------------------------------------------------
-- 撤销 role_app 订单路径直写（8 项）。F02 券 / F03 充值写保留
-- （member_member UPDATE、member_point_log/balance_log INSERT、mkt_member_coupon
--  INSERT、mkt_coupon_rule INSERT/UPDATE）。
-- ---------------------------------------------------------------------------
REVOKE INSERT, UPDATE ON dbo.shop_order          FROM role_app;
REVOKE INSERT, UPDATE ON dbo.order_item          FROM role_app;
REVOKE INSERT, UPDATE ON dbo.order_item_addon    FROM role_app;
REVOKE INSERT         ON dbo.order_platform      FROM role_app;
REVOKE INSERT         ON dbo.order_material_usage FROM role_app;
REVOKE UPDATE         ON dbo.item_material       FROM role_app;
REVOKE INSERT         ON dbo.inv_stock_log       FROM role_app;
REVOKE UPDATE         ON dbo.mkt_member_coupon   FROM role_app;

-- ---------------------------------------------------------------------------
-- 过程执行权：下单/支付/取消/开始制作授 role_app；退款只授 role_manager（不授 role_app）。
-- ---------------------------------------------------------------------------
GRANT EXECUTE ON dbo.usp_order_create TO role_app;
GRANT EXECUTE ON dbo.usp_order_pay    TO role_app;
GRANT EXECUTE ON dbo.usp_order_cancel TO role_app;
GRANT EXECUTE ON dbo.usp_order_making TO role_app;
GRANT EXECUTE ON dbo.usp_order_refund TO role_manager;

-- /health 使用经理连接检查对象是否存在。只开放元数据，不授予额外执行权。
GRANT VIEW DEFINITION ON dbo.usp_order_create TO role_manager;
GRANT VIEW DEFINITION ON dbo.usp_order_pay TO role_manager;
GRANT VIEW DEFINITION ON dbo.usp_order_cancel TO role_manager;
GRANT VIEW DEFINITION ON dbo.usp_order_making TO role_manager;

EXEC sys.sp_updateextendedproperty @name = N'milktea_schema_version', @value = N'2.6';
COMMIT TRANSACTION;
GO
