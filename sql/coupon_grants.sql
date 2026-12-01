:ON ERROR EXIT
SET NOCOUNT ON;
/* F02 券功能写权限：应用经 role_app 写券规则与发券（页面层已按 session 角色校验 coupon.write）。
   幂等：GRANT 可重复执行。对已有 v2.x 副本用 -d 指定库名直接执行即可。 */
GRANT INSERT, UPDATE ON dbo.mkt_coupon_rule TO role_app;
GRANT INSERT ON dbo.mkt_member_coupon TO role_app;
GO
PRINT N'PASS role_app 已获得券规则写与发券权限';
