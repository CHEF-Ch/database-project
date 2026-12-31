:ON ERROR EXIT
-- 从仓库根目录以 sqlcmd 部署。前置：独立副本已到 v2.7（或已到 v3.0 可重复部署）。
-- 业务数据、表结构与过程、权限和版本标记在同一个事务内提交。
SET XACT_ABORT ON;
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
IF DB_NAME() IN ('master','model','msdb','tempdb','MilkTeaShop','MilkTeaShop_v01')
    THROW 51700, N'请选择独立的迁移副本。', 1;
BEGIN TRANSACTION;
DECLARE @version varchar(10) = (SELECT CONVERT(varchar(10), value)
    FROM sys.extended_properties WHERE class=0 AND name=N'milktea_schema_version');
IF ISNULL(@version, '') NOT IN ('2.7', '3.0')
    THROW 51701, N'请先部署 v2.7。', 1;
GO

:r sql/prediction_v3.sql

EXEC sys.sp_updateextendedproperty @name=N'milktea_schema_version', @value=N'3.0';
COMMIT TRANSACTION;
GO
