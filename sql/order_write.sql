/* ============================================================================
   sql/order_write.sql —— R07 订单写权限收窄：订单写过程（v2.6）
   ----------------------------------------------------------------------------
   作用：把订单五个执行入口（下单/支付/取消/退款/状态流转中的"开始制作"）
         改为存储过程，供应用以 EXECUTE 调用；配合 migration_v2_6_order_permissions.sql
         撤销 role_app 对订单路径的直写、改授过程执行权（退款授 role_manager）。

   设计依据：docs/10-数据库编程/订单写权限设计.md（2026-12-20 定稿）。

   ★ 事务边界：沿用 usp_complete_order 的 @owns_transaction 模式（@@TRANCOUNT=0 才
     开事务），应用 db_cursor(commit=True) 已提供外层事务时则不另开。
   ★ 幂等：状态迁移一律用条件 UPDATE（WHERE order_status = 原状态）做闸门；
     库存确认/扣减按「订单 + 原料 + SALE 流水」判重，避免重复扣料。
   ★ 身份：不接收客户端可伪造的 @role 参数。授权靠"哪个 SQL 登录能 EXECUTE 哪个过程"
     （dbo 所有权链）。employee_id/member_id 只是数据。
   ★ 业务规则（价格/折扣/耗用/券有效期/上下架）仍在应用层算好传入，本文件只做
     状态机 + 库存/券/流水/余额/积分原子写，不重复实现业务规则。
   ★ 错误号：52001 库存不足 / 52002 预占不足 / 52003 状态已变化 / 52004 券·积分失败
     / 52005 余额不足 / 52006 缺明细或耗用快照。由 classify_db_error 映射为 E4001(409)。
   ★ 会话上下文：本文件不设置 SESSION_CONTEXT；库存审计触发器读到的操作人由应用层
     在调用前通过 set_employee_context 设置（与现有 DAO 行为一致）。
   ============================================================================ */

SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

/* ===========================================================================
   ① 下单
   =========================================================================== */
CREATE OR ALTER PROCEDURE dbo.usp_order_create
    @order_id         CHAR(12),
    @channel          VARCHAR(10),
    @order_mode       VARCHAR(20)   = NULL,
    @order_status     VARCHAR(20),
    @member_id        CHAR(8)       = NULL,
    @employee_id      CHAR(8),
    @item_subtotal    DECIMAL(10,2),
    @coupon_discount  DECIMAL(10,2),
    @total_amount     DECIMAL(10,2),
    @pay_method       VARCHAR(20)   = NULL,
    @created_at       DATETIME2(0),
    @paid_at          DATETIME2(0)  = NULL,
    @items_json       NVARCHAR(MAX),
    @usages_json      NVARCHAR(MAX),
    @platform_json    NVARCHAR(MAX) = NULL,
    @member_coupon_id BIGINT        = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    SET IMPLICIT_TRANSACTIONS OFF;

    DECLARE @owns       BIT = CASE WHEN @@TRANCOUNT = 0 THEN 1 ELSE 0 END;
    DECLARE @is_paid    BIT = CASE WHEN @order_status = 'PAID' THEN 1 ELSE 0 END;
    DECLARE @is_platform BIT = CASE WHEN @channel = 'PLATFORM' THEN 1 ELSE 0 END;

    BEGIN TRY
        IF @owns = 1 BEGIN TRANSACTION;

        /* ① 预占：PENDING 全部预占；现金到店 PAID 先预占再确认；平台单不预占 */
        IF @order_status IS NULL OR @order_status NOT IN ('PENDING', 'PAID')
            THROW 52003, N'新订单状态无效。', 1;
        IF NOT EXISTS (SELECT 1 FROM OPENJSON(@items_json))
            OR NOT EXISTS (SELECT 1 FROM OPENJSON(@usages_json))
            THROW 52006, N'缺少订单明细或原料耗用快照。', 1;
        IF @order_status = 'PENDING' OR (@is_paid = 1 AND @is_platform = 0)
        BEGIN
            UPDATE m
            SET m.reserved_qty = m.reserved_qty + u.qty
            FROM dbo.item_material AS m
            JOIN OPENJSON(@usages_json) WITH (
                     material_id CHAR(8)       '$.material_id',
                     qty         DECIMAL(10,2) '$.qty'
                 ) AS u ON m.material_id = u.material_id
            WHERE m.stock_qty - m.reserved_qty >= u.qty;

            IF @@ROWCOUNT <> (SELECT COUNT(*) FROM OPENJSON(@usages_json))
                THROW 52001, N'原料可售量不足，无法下单。', 1;
        END

        /* ② 订单头 */
        INSERT dbo.shop_order
            (order_id, channel, order_mode, order_status, member_id, employee_id,
             item_subtotal, coupon_discount, total_amount, pay_method, created_at, paid_at)
        VALUES
            (@order_id, @channel, @order_mode, @order_status, @member_id, @employee_id,
             @item_subtotal, @coupon_discount, @total_amount, @pay_method, @created_at, @paid_at);

        /* ③ 明细 */
        INSERT dbo.order_item
            (order_id, item_line, product_id, size, sugar_level, ice_level, temp_level, qty, unit_price)
        SELECT @order_id, item_line, product_id, size, sugar_level, ice_level, temp_level, qty, unit_price
        FROM OPENJSON(@items_json) WITH (
                 item_line   SMALLINT      '$.item_line',
                 product_id  CHAR(8)       '$.product_id',
                 size        VARCHAR(10)   '$.size',
                 qty         INT           '$.qty',
                 unit_price  DECIMAL(10,2) '$.unit_price',
                 sugar_level VARCHAR(10)   '$.sugar_level',
                 ice_level   VARCHAR(10)   '$.ice_level',
                 temp_level  VARCHAR(10)   '$.temp_level'
             );

        /* ④ 加料明细 */
        INSERT dbo.order_item_addon
            (order_id, item_line, material_id, qty, addon_price)
        SELECT @order_id, i.item_line, a.material_id, a.qty, a.addon_price
        FROM OPENJSON(@items_json) WITH (
                 item_line SMALLINT      '$.item_line',
                 addons    NVARCHAR(MAX) '$.addons' AS JSON
             ) AS i
        CROSS APPLY OPENJSON(i.addons) WITH (
                 material_id CHAR(8)       '$.material_id',
                 qty         INT           '$.qty',
                 addon_price DECIMAL(10,2) '$.addon_price'
             ) AS a;

        /* ⑤ 耗用快照（v2.6 恒存在 order_material_usage） */
        INSERT dbo.order_material_usage (order_id, material_id, qty)
        SELECT @order_id, u.material_id, u.qty
        FROM OPENJSON(@usages_json) WITH (
                 material_id CHAR(8)       '$.material_id',
                 qty         DECIMAL(10,2) '$.qty'
             ) AS u;

        /* ⑥ 平台信息 */
        IF @platform_json IS NOT NULL
        BEGIN
            INSERT dbo.order_platform
                (order_id, platform_order_no, platform_name, delivery_address,
                 delivery_fee, commission_rate, commission_amount)
            SELECT @order_id, p.platform_order_no, p.platform_name, p.delivery_address,
                   p.delivery_fee, p.commission_rate, p.commission_amount
            FROM OPENJSON(@platform_json) WITH (
                     platform_order_no VARCHAR(50)   '$.platform_order_no',
                     platform_name     VARCHAR(20)   '$.platform_name',
                     delivery_address  NVARCHAR(200) '$.delivery_address',
                     delivery_fee      DECIMAL(10,2) '$.delivery_fee',
                     commission_rate   DECIMAL(5,4)  '$.commission_rate',
                     commission_amount DECIMAL(10,2) '$.commission_amount'
                 ) AS p;
        END

        /* ⑦ 券锁定（PENDING）/ 核销（PAID） */
        IF @member_coupon_id IS NOT NULL
        BEGIN
            IF @is_paid = 1
            BEGIN
                UPDATE dbo.mkt_member_coupon
                SET coupon_status = 'USED', used_order_id = @order_id
                WHERE member_coupon_id = @member_coupon_id AND member_id = @member_id
                  AND ((coupon_status = 'UNUSED' AND used_order_id IS NULL)
                    OR (coupon_status = 'LOCKED' AND used_order_id = @order_id));
            END
            ELSE
            BEGIN
                UPDATE dbo.mkt_member_coupon
                SET coupon_status = 'LOCKED', used_order_id = @order_id
                WHERE member_coupon_id = @member_coupon_id AND member_id = @member_id
                  AND coupon_status = 'UNUSED' AND used_order_id IS NULL;
            END
            IF @@ROWCOUNT = 0
                THROW 52004, N'券状态已变化，锁定/核销失败。', 1;
        END

        /* ⑧ 扣料 + SALE 流水（现金到店确认；平台单直接扣减） */
        IF @is_paid = 1
        BEGIN
            IF @is_platform = 1
            BEGIN
                UPDATE m
                SET m.stock_qty = m.stock_qty - u.qty
                FROM dbo.item_material AS m
                JOIN OPENJSON(@usages_json) WITH (
                         material_id CHAR(8)       '$.material_id',
                         qty         DECIMAL(10,2) '$.qty'
                     ) AS u ON m.material_id = u.material_id
                WHERE m.stock_qty - m.reserved_qty >= u.qty;

                IF @@ROWCOUNT <> (SELECT COUNT(*) FROM OPENJSON(@usages_json))
                    THROW 52001, N'原料可售量不足，无法扣减。', 1;
            END
            ELSE
            BEGIN
                UPDATE m
                SET m.reserved_qty = m.reserved_qty - u.qty,
                    m.stock_qty    = m.stock_qty - u.qty
                FROM dbo.item_material AS m
                JOIN OPENJSON(@usages_json) WITH (
                         material_id CHAR(8)       '$.material_id',
                         qty         DECIMAL(10,2) '$.qty'
                     ) AS u ON m.material_id = u.material_id
                WHERE m.reserved_qty >= u.qty AND m.stock_qty >= u.qty;

                IF @@ROWCOUNT <> (SELECT COUNT(*) FROM OPENJSON(@usages_json))
                    THROW 52002, N'原料预占不足，无法确认耗用。', 1;
            END

            INSERT dbo.inv_stock_log (material_id, log_type, qty, order_id, employee_id, created_at)
            SELECT u.material_id, 'SALE', u.qty, @order_id, @employee_id, @created_at
            FROM OPENJSON(@usages_json) WITH (
                     material_id CHAR(8)       '$.material_id',
                     qty         DECIMAL(10,2) '$.qty'
                 ) AS u;
        END

        /* ⑨ 现金到店会员单计分 */
        IF @is_paid = 1 AND @is_platform = 0 AND @member_id IS NOT NULL
        BEGIN
            DECLARE @earned INT = CAST(@total_amount AS INT);
            IF @earned > 0
            BEGIN
                UPDATE dbo.member_member
                SET points = points + @earned
                WHERE member_id = @member_id AND points + @earned >= 0;
                IF @@ROWCOUNT = 0
                    THROW 52004, N'会员积分更新失败。', 1;

                INSERT dbo.member_point_log (member_id, point_type, points, order_id, created_at)
                VALUES (@member_id, 'EARN_SALE', @earned, @order_id, @created_at);
            END
        END

        IF @owns = 1 COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @owns = 1 AND XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

/* ===========================================================================
   ② 支付确认
   =========================================================================== */
CREATE OR ALTER PROCEDURE dbo.usp_order_pay
    @order_id    CHAR(12),
    @pay_method  VARCHAR(20),
    @pay_txn_no  VARCHAR(64)  = NULL,
    @paid_at     DATETIME2(0)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    SET IMPLICIT_TRANSACTIONS OFF;

    DECLARE @owns      BIT = CASE WHEN @@TRANCOUNT = 0 THEN 1 ELSE 0 END;
    DECLARE @member_id CHAR(8),
            @channel   VARCHAR(10),
            @total     DECIMAL(10,2),
            @employee_id CHAR(8);

    BEGIN TRY
        IF @owns = 1 BEGIN TRANSACTION;

        /* 读订单并锁行；仅 PENDING 可支付 */
        SELECT @member_id = member_id, @channel = channel, @total = total_amount,
               @employee_id = employee_id
        FROM dbo.shop_order WITH (UPDLOCK, ROWLOCK)
        WHERE order_id = @order_id AND order_status = 'PENDING';

        IF @@ROWCOUNT = 0
            THROW 52003, N'订单状态已变化或不存在，无法支付。', 1;
        IF NOT EXISTS (SELECT 1 FROM dbo.order_material_usage WHERE order_id = @order_id)
            THROW 52006, N'订单缺少原料耗用快照，不能支付。', 1;

        /* 余额支付：扣余额 + SPEND 流水 */
        IF @pay_method = 'BALANCE'
        BEGIN
            UPDATE dbo.member_member
            SET balance = balance - @total
            WHERE member_id = @member_id AND balance - @total >= 0;
            IF @@ROWCOUNT = 0
                THROW 52005, N'会员余额不足。', 1;

            INSERT dbo.member_balance_log (member_id, balance_type, amount, order_id, created_at)
            VALUES (@member_id, 'SPEND', @total, @order_id, @paid_at);
        END

        /* 库存确认 + SALE 流水（按 订单+原料+SALE 判重） */
        DECLARE @m_id CHAR(8), @m_qty DECIMAL(10,2);
        DECLARE ucur CURSOR LOCAL FAST_FORWARD FOR
            SELECT material_id, qty FROM dbo.order_material_usage WHERE order_id = @order_id;
        OPEN ucur;
        FETCH NEXT FROM ucur INTO @m_id, @m_qty;
        WHILE @@FETCH_STATUS = 0
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM dbo.inv_stock_log WITH (UPDLOCK, HOLDLOCK)
                           WHERE order_id = @order_id AND material_id = @m_id AND log_type = 'SALE')
            BEGIN
                UPDATE dbo.item_material
                SET reserved_qty = reserved_qty - @m_qty,
                    stock_qty    = stock_qty - @m_qty
                WHERE material_id = @m_id AND reserved_qty >= @m_qty AND stock_qty >= @m_qty;
                IF @@ROWCOUNT = 0
                    THROW 52002, N'原料预占不足，无法确认耗用。', 1;

                INSERT dbo.inv_stock_log (material_id, log_type, qty, order_id, employee_id, created_at)
                VALUES (@m_id, 'SALE', @m_qty, @order_id, @employee_id, @paid_at);
            END
            FETCH NEXT FROM ucur INTO @m_id, @m_qty;
        END
        CLOSE ucur; DEALLOCATE ucur;

        /* 券核销（锁定券 → 已使用） */
        UPDATE dbo.mkt_member_coupon
        SET coupon_status = 'USED', used_order_id = @order_id
        WHERE used_order_id = @order_id AND coupon_status = 'LOCKED' AND member_id = @member_id;

        /* 计分（非余额、会员、到店） */
        IF @pay_method <> 'BALANCE' AND @member_id IS NOT NULL AND @channel = 'COUNTER'
        BEGIN
            DECLARE @earned INT = CAST(@total AS INT);
            IF @earned > 0
            BEGIN
                UPDATE dbo.member_member
                SET points = points + @earned
                WHERE member_id = @member_id AND points + @earned >= 0;
                IF @@ROWCOUNT = 0
                    THROW 52004, N'会员积分更新失败。', 1;

                INSERT dbo.member_point_log (member_id, point_type, points, order_id, created_at)
                VALUES (@member_id, 'EARN_SALE', @earned, @order_id, @paid_at);
            END
        END

        /* 支付字段落库（原子状态转换） */
        UPDATE dbo.shop_order
        SET order_status = 'PAID', pay_method = @pay_method, pay_txn_no = @pay_txn_no, paid_at = @paid_at
        WHERE order_id = @order_id AND order_status = 'PENDING';
        IF @@ROWCOUNT = 0
            THROW 52003, N'订单状态已变化，支付未完成。', 1;

        IF @owns = 1 COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @owns = 1 AND XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

/* ===========================================================================
   ③ 取消（未付款）
   =========================================================================== */
CREATE OR ALTER PROCEDURE dbo.usp_order_cancel
    @order_id CHAR(12)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    SET IMPLICIT_TRANSACTIONS OFF;

    DECLARE @owns      BIT = CASE WHEN @@TRANCOUNT = 0 THEN 1 ELSE 0 END;
    DECLARE @member_id CHAR(8);

    BEGIN TRY
        IF @owns = 1 BEGIN TRANSACTION;

        /* 状态迁移（幂等闸门） */
        UPDATE dbo.shop_order
        SET order_status = 'CANCELLED'
        WHERE order_id = @order_id AND order_status = 'PENDING';
        IF @@ROWCOUNT = 0
            THROW 52003, N'订单不是待支付状态，无法取消。', 1;
        IF NOT EXISTS (SELECT 1 FROM dbo.order_material_usage WHERE order_id = @order_id)
            THROW 52006, N'订单缺少原料耗用快照，不能取消。', 1;

        SELECT @member_id = member_id FROM dbo.shop_order WHERE order_id = @order_id;

        /* 释放预占 */
        DECLARE @m_id CHAR(8), @m_qty DECIMAL(10,2);
        DECLARE ucur CURSOR LOCAL FAST_FORWARD FOR
            SELECT material_id, qty FROM dbo.order_material_usage WHERE order_id = @order_id;
        OPEN ucur;
        FETCH NEXT FROM ucur INTO @m_id, @m_qty;
        WHILE @@FETCH_STATUS = 0
        BEGIN
            UPDATE dbo.item_material
            SET reserved_qty = reserved_qty - @m_qty
            WHERE material_id = @m_id AND reserved_qty >= @m_qty;
            IF @@ROWCOUNT = 0
                THROW 52002, N'原料预占不足，无法释放。', 1;
            FETCH NEXT FROM ucur INTO @m_id, @m_qty;
        END
        CLOSE ucur; DEALLOCATE ucur;

        /* 退券 */
        UPDATE dbo.mkt_member_coupon
        SET coupon_status = 'UNUSED', used_order_id = NULL
        WHERE used_order_id = @order_id AND member_id = @member_id
          AND coupon_status IN ('LOCKED', 'USED');

        IF @owns = 1 COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @owns = 1 AND XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

/* ===========================================================================
   ④ 开始制作（PAID → MAKING）
   =========================================================================== */
CREATE OR ALTER PROCEDURE dbo.usp_order_making
    @order_id CHAR(12)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    SET IMPLICIT_TRANSACTIONS OFF;

    DECLARE @owns BIT = CASE WHEN @@TRANCOUNT = 0 THEN 1 ELSE 0 END;

    BEGIN TRY
        IF @owns = 1 BEGIN TRANSACTION;

        UPDATE dbo.shop_order
        SET order_status = 'MAKING'
        WHERE order_id = @order_id AND order_status = 'PAID';
        IF @@ROWCOUNT = 0
            THROW 52003, N'订单不是已支付状态，无法开始制作。', 1;

        IF @owns = 1 COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @owns = 1 AND XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

/* ===========================================================================
   ⑤ 整单退款（→ REFUNDED）
      EXECUTE 只授 role_manager；库存不恢复（docs/01 §4.6）。
   =========================================================================== */
CREATE OR ALTER PROCEDURE dbo.usp_order_refund
    @order_id  CHAR(12),
    @refund_at DATETIME2(0) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    SET IMPLICIT_TRANSACTIONS OFF;

    DECLARE @owns       BIT = CASE WHEN @@TRANCOUNT = 0 THEN 1 ELSE 0 END;
    DECLARE @member_id  CHAR(8),
            @pay_method VARCHAR(20),
            @total      DECIMAL(10,2);

    BEGIN TRY
        IF @owns = 1 BEGIN TRANSACTION;

        /* 读订单并锁行；仅已支付/制作中/已完成可退款 */
        SELECT @member_id = member_id, @pay_method = pay_method, @total = total_amount
        FROM dbo.shop_order WITH (UPDLOCK, ROWLOCK)
        WHERE order_id = @order_id AND order_status IN ('PAID', 'MAKING', 'COMPLETED');

        IF @@ROWCOUNT = 0
            THROW 52003, N'订单状态不可退款。', 1;

        /* 状态迁移 + 退款额（金额取订单 total_amount，不信任客户端） */
        UPDATE dbo.shop_order
        SET order_status = 'REFUNDED', refund_amount = @total,
            refund_at = COALESCE(@refund_at, SYSDATETIME())
        WHERE order_id = @order_id AND order_status IN ('PAID', 'MAKING', 'COMPLETED');
        IF @@ROWCOUNT = 0
            THROW 52003, N'订单状态已变化，退款失败。', 1;

        /* 余额支付退回余额 + REFUND 流水 */
        IF @pay_method = 'BALANCE'
        BEGIN
            UPDATE dbo.member_member
            SET balance = balance + @total
            WHERE member_id = @member_id;
            IF @@ROWCOUNT = 0
                THROW 52005, N'会员不存在，无法退回余额。', 1;

            INSERT dbo.member_balance_log (member_id, balance_type, amount, order_id, created_at)
            VALUES (@member_id, 'REFUND', @total, @order_id, COALESCE(@refund_at, SYSDATETIME()));
        END

        /* 积分冲正（按本单已记分净额） */
        DECLARE @earned INT;
        SELECT @earned = ISNULL(SUM(CASE point_type
                                        WHEN 'EARN_SALE' THEN points
                                        WHEN 'REVERSAL'  THEN -points
                                        ELSE 0
                                    END), 0)
        FROM dbo.member_point_log
        WHERE order_id = @order_id;

        IF @earned > 0 AND @member_id IS NOT NULL
        BEGIN
            UPDATE dbo.member_member
            SET points = points - @earned
            WHERE member_id = @member_id AND points - @earned >= 0;
            IF @@ROWCOUNT = 0
                THROW 52004, N'会员积分不足，无法冲正。', 1;

            INSERT dbo.member_point_log (member_id, point_type, points, order_id, created_at)
            VALUES (@member_id, 'REVERSAL', @earned, @order_id, COALESCE(@refund_at, SYSDATETIME()));
        END

        /* 退券 */
        UPDATE dbo.mkt_member_coupon
        SET coupon_status = 'UNUSED', used_order_id = NULL
        WHERE used_order_id = @order_id AND member_id = @member_id
          AND coupon_status IN ('LOCKED', 'USED');

        IF @owns = 1 COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @owns = 1 AND XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO
