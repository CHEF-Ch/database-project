-- 第四阶段 v3.0：销量预测、补货建议与预测驱动的补货反馈。
-- v2.7 库升级时由 migration_v3_0_prediction.sql 调用；本文件也可在 v3.0 上重复部署。
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

/* ---------------------------------------------------------------------------
   1. 数据集版本、日期特征、商品日销量
   --------------------------------------------------------------------------- */
IF OBJECT_ID('dbo.prediction_dataset', 'U') IS NULL
CREATE TABLE dbo.prediction_dataset
(
    dataset_version varchar(40)  NOT NULL,
    period_start    date         NOT NULL,
    period_end      date         NOT NULL,
    row_count       int          NOT NULL,
    sha256          char(64)     NOT NULL,
    loaded_at       datetime2(0) NOT NULL
        CONSTRAINT DF_prediction_dataset_loaded_at DEFAULT (SYSDATETIME()),
    source_note     nvarchar(200) NULL,
    CONSTRAINT PK_prediction_dataset PRIMARY KEY (dataset_version),
    CONSTRAINT CK_prediction_dataset_period CHECK (period_end >= period_start),
    CONSTRAINT CK_prediction_dataset_rows CHECK (row_count > 0),
    CONSTRAINT CK_prediction_dataset_sha CHECK (LEN(sha256) = 64)
);
GO

IF OBJECT_ID('dbo.prediction_calendar', 'U') IS NULL
CREATE TABLE dbo.prediction_calendar
(
    cal_date   date NOT NULL,
    weekday_no int  NOT NULL,
    is_weekend bit  NOT NULL,
    is_holiday bit  NOT NULL,
    is_workday bit  NOT NULL,
    CONSTRAINT PK_prediction_calendar PRIMARY KEY (cal_date),
    CONSTRAINT CK_prediction_calendar_weekday CHECK (weekday_no BETWEEN 1 AND 7)
);
GO

IF OBJECT_ID('dbo.prediction_sales_daily', 'U') IS NULL
CREATE TABLE dbo.prediction_sales_daily
(
    dataset_version varchar(40) NOT NULL,
    product_id      char(8)     NOT NULL,
    sales_date      date        NOT NULL,
    sales_qty       bigint      NOT NULL,
    weekday_no      int         NOT NULL,
    is_weekend      bit         NOT NULL,
    is_holiday      bit         NOT NULL,
    is_workday      bit         NOT NULL,
    CONSTRAINT PK_prediction_sales_daily PRIMARY KEY (dataset_version, product_id, sales_date),
    CONSTRAINT FK_prediction_sales_daily_dataset
        FOREIGN KEY (dataset_version) REFERENCES dbo.prediction_dataset(dataset_version),
    CONSTRAINT FK_prediction_sales_daily_product
        FOREIGN KEY (product_id) REFERENCES dbo.item_product(product_id),
    CONSTRAINT CK_prediction_sales_daily_qty CHECK (sales_qty >= 0),
    CONSTRAINT CK_prediction_sales_daily_weekday CHECK (weekday_no BETWEEN 1 AND 7)
);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes
               WHERE object_id = OBJECT_ID('dbo.prediction_sales_daily')
                 AND name = N'IX_prediction_sales_daily_product_date')
    CREATE INDEX IX_prediction_sales_daily_product_date
        ON dbo.prediction_sales_daily(product_id, sales_date);
GO

/* ---------------------------------------------------------------------------
   2. 运行、结果、测试指标、补货建议、补货反馈
   --------------------------------------------------------------------------- */
IF OBJECT_ID('dbo.prediction_run', 'U') IS NULL
CREATE TABLE dbo.prediction_run
(
    run_id            bigint        IDENTITY(1,1) NOT NULL,
    run_at            datetime2(0)  NOT NULL
        CONSTRAINT DF_prediction_run_run_at DEFAULT (SYSDATETIME()),
    target_date       date          NOT NULL,
    dataset_version   varchar(40)   NOT NULL,
    train_start       date          NOT NULL,
    train_end         date          NOT NULL,
    test_start        date          NOT NULL,
    test_end          date          NOT NULL,
    model_name        nvarchar(200) NOT NULL,
    model_detail      nvarchar(1000) NULL,
    safety_stock_rule nvarchar(500) NULL,
    status            varchar(16)   NOT NULL,
    error_message     nvarchar(2000) NULL,
    CONSTRAINT PK_prediction_run PRIMARY KEY (run_id),
    CONSTRAINT UQ_prediction_run_id_target UNIQUE (run_id, target_date),
    CONSTRAINT FK_prediction_run_dataset
        FOREIGN KEY (dataset_version) REFERENCES dbo.prediction_dataset(dataset_version),
    CONSTRAINT CK_prediction_run_status CHECK (status IN ('SUCCESS', 'FAILED')),
    CONSTRAINT CK_prediction_run_train CHECK (train_end >= train_start),
    CONSTRAINT CK_prediction_run_test CHECK (test_end >= test_start),
    CONSTRAINT CK_prediction_run_split CHECK (test_start > train_end),
    CONSTRAINT CK_prediction_run_target CHECK (target_date > test_end),
    CONSTRAINT CK_prediction_run_state CHECK (
        (status = 'SUCCESS' AND error_message IS NULL)
        OR (status = 'FAILED' AND error_message IS NOT NULL)
    )
);
GO

IF OBJECT_ID('dbo.prediction_result', 'U') IS NULL
CREATE TABLE dbo.prediction_result
(
    run_id             bigint        NOT NULL,
    product_id         char(8)       NOT NULL,
    target_date        date          NOT NULL,
    raw_predicted_qty  decimal(12,4) NOT NULL,
    predicted_qty      decimal(12,4) NOT NULL,
    rounded_qty        AS (CAST(CEILING(predicted_qty) AS int)) PERSISTED,
    CONSTRAINT PK_prediction_result PRIMARY KEY (run_id, product_id),
    CONSTRAINT FK_prediction_result_run_target
        FOREIGN KEY (run_id, target_date) REFERENCES dbo.prediction_run(run_id, target_date),
    CONSTRAINT FK_prediction_result_product
        FOREIGN KEY (product_id) REFERENCES dbo.item_product(product_id),
    CONSTRAINT CK_prediction_result_predicted CHECK (predicted_qty >= 0),
    CONSTRAINT CK_prediction_result_clip CHECK (
        predicted_qty = CASE WHEN raw_predicted_qty > 0 THEN raw_predicted_qty ELSE 0 END
    )
);
GO

IF OBJECT_ID('dbo.prediction_metric', 'U') IS NULL
CREATE TABLE dbo.prediction_metric
(
    run_id       bigint         NOT NULL,
    product_id   char(8)        NOT NULL,
    train_rows   int            NOT NULL,
    test_rows    int            NOT NULL,
    mae          decimal(12,4)  NOT NULL,
    rmse         decimal(12,4)  NOT NULL,
    r2           decimal(12,6)  NULL,
    intercept    decimal(18,6)  NOT NULL,
    coefficients nvarchar(1000) NULL,
    CONSTRAINT PK_prediction_metric PRIMARY KEY (run_id, product_id),
    CONSTRAINT FK_prediction_metric_run
        FOREIGN KEY (run_id) REFERENCES dbo.prediction_run(run_id),
    CONSTRAINT FK_prediction_metric_product
        FOREIGN KEY (product_id) REFERENCES dbo.item_product(product_id),
    CONSTRAINT CK_prediction_metric_rows CHECK (train_rows > 0 AND test_rows > 0),
    CONSTRAINT CK_prediction_metric_error CHECK (mae >= 0 AND rmse >= 0)
);
GO

-- 商品×原料的需求明细；保留每款饮品对同一种原料的贡献。
IF OBJECT_ID('dbo.prediction_material_demand', 'U') IS NULL
CREATE TABLE dbo.prediction_material_demand
(
    run_id          bigint        NOT NULL,
    product_id      char(8)       NOT NULL,
    material_id     char(8)       NOT NULL,
    predicted_qty   decimal(12,4) NOT NULL,
    material_demand decimal(14,2) NOT NULL,
    CONSTRAINT PK_prediction_material_demand PRIMARY KEY (run_id, product_id, material_id),
    CONSTRAINT FK_prediction_material_demand_run
        FOREIGN KEY (run_id) REFERENCES dbo.prediction_run(run_id),
    CONSTRAINT FK_prediction_material_demand_product
        FOREIGN KEY (product_id) REFERENCES dbo.item_product(product_id),
    CONSTRAINT FK_prediction_material_demand_material
        FOREIGN KEY (material_id) REFERENCES dbo.item_material(material_id),
    CONSTRAINT CK_prediction_material_demand_nonneg CHECK (
        predicted_qty >= 0 AND material_demand >= 0
    )
);
GO

-- 按原料汇总后计算建议量。可用库存和安全库存只扣一次，避免按商品重复扣减。
IF OBJECT_ID('dbo.replenishment_suggestion', 'U') IS NULL
CREATE TABLE dbo.replenishment_suggestion
(
    run_id          bigint        NOT NULL,
    material_id     char(8)       NOT NULL,
    material_demand decimal(14,2) NOT NULL,
    available_qty   decimal(12,2) NOT NULL,
    safety_stock    decimal(12,2) NOT NULL,
    suggested_qty   AS (
        CAST(CASE WHEN material_demand + safety_stock - available_qty > 0
                  THEN CEILING(material_demand + safety_stock - available_qty)
                  ELSE 0 END AS decimal(14,2))
    ) PERSISTED,
    CONSTRAINT PK_replenishment_suggestion PRIMARY KEY (run_id, material_id),
    CONSTRAINT FK_replenishment_suggestion_run
        FOREIGN KEY (run_id) REFERENCES dbo.prediction_run(run_id),
    CONSTRAINT FK_replenishment_suggestion_material
        FOREIGN KEY (material_id) REFERENCES dbo.item_material(material_id),
    CONSTRAINT CK_replenishment_suggestion_nonneg CHECK (
        material_demand >= 0 AND available_qty >= 0 AND safety_stock >= 0
    )
);
GO

IF OBJECT_ID('dbo.restock_feedback', 'U') IS NULL
CREATE TABLE dbo.restock_feedback
(
    feedback_id   bigint        IDENTITY(1,1) NOT NULL,
    run_id        bigint        NOT NULL,
    restock_id    char(8)       NULL,
    material_id   char(8)       NULL,
    suggested_qty decimal(12,2) NULL,
    actual_qty    decimal(12,2) NULL,
    stock_before  decimal(12,2) NULL,
    stock_after   decimal(12,2) NULL,
    status        varchar(16)   NOT NULL,
    executed_at   datetime2(0)  NOT NULL
        CONSTRAINT DF_restock_feedback_executed_at DEFAULT (SYSDATETIME()),
    message       nvarchar(1000) NULL,
    CONSTRAINT PK_restock_feedback PRIMARY KEY (feedback_id),
    CONSTRAINT FK_restock_feedback_run
        FOREIGN KEY (run_id) REFERENCES dbo.prediction_run(run_id),
    CONSTRAINT FK_restock_feedback_restock
        FOREIGN KEY (restock_id) REFERENCES dbo.inv_restock(restock_id),
    CONSTRAINT FK_restock_feedback_material
        FOREIGN KEY (material_id) REFERENCES dbo.item_material(material_id),
    CONSTRAINT CK_restock_feedback_status CHECK (
        status IN ('PENDING', 'PARTIAL', 'RECEIVED', 'CANCELLED', 'FAILED')
    ),
    CONSTRAINT CK_restock_feedback_values CHECK (
        (suggested_qty IS NULL OR suggested_qty >= 0)
        AND (actual_qty IS NULL OR actual_qty >= 0)
        AND (stock_before IS NULL OR stock_before >= 0)
        AND (stock_after IS NULL OR stock_after >= 0)
    )
);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes
               WHERE object_id = OBJECT_ID('dbo.restock_feedback')
                 AND name = N'IX_restock_feedback_restock')
    CREATE INDEX IX_restock_feedback_restock ON dbo.restock_feedback(restock_id, run_id);
GO

IF COL_LENGTH('dbo.inv_restock', 'prediction_run_id') IS NULL
    ALTER TABLE dbo.inv_restock ADD prediction_run_id bigint NULL;
GO

IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys
               WHERE parent_object_id = OBJECT_ID('dbo.inv_restock')
                 AND name = N'FK_inv_restock_prediction_run')
    ALTER TABLE dbo.inv_restock ADD CONSTRAINT FK_inv_restock_prediction_run
        FOREIGN KEY (prediction_run_id) REFERENCES dbo.prediction_run(run_id);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes
               WHERE object_id = OBJECT_ID('dbo.inv_restock')
                 AND name = N'IX_inv_restock_prediction_run')
    CREATE INDEX IX_inv_restock_prediction_run ON dbo.inv_restock(prediction_run_id);
GO

-- 一次成功的预测运行最多对应一张有效（未取消）补货单，避免重复下单。
IF NOT EXISTS (SELECT 1 FROM sys.indexes
               WHERE object_id = OBJECT_ID('dbo.inv_restock')
                 AND name = N'UX_inv_restock_prediction_run_active')
    CREATE UNIQUE INDEX UX_inv_restock_prediction_run_active
        ON dbo.inv_restock(prediction_run_id)
        WHERE prediction_run_id IS NOT NULL AND restock_status <> 'CANCELLED';
GO

/* ---------------------------------------------------------------------------
   3. 2026 年日期特征（与第十五周数据集的日历口径一致）
   --------------------------------------------------------------------------- */
;WITH days AS (
    SELECT CAST('20260901' AS date) AS d
    UNION ALL
    SELECT DATEADD(day, 1, d) FROM days WHERE d < '20261231'
)
INSERT dbo.prediction_calendar(cal_date, weekday_no, is_weekend, is_holiday, is_workday)
SELECT d,
       (DATEDIFF(day, '19000101', d) % 7) + 1,
       CASE WHEN (DATEDIFF(day, '19000101', d) % 7) + 1 >= 6 THEN 1 ELSE 0 END,
       CASE WHEN (d BETWEEN '20260925' AND '20260927')
              OR (d BETWEEN '20261001' AND '20261007') THEN 1 ELSE 0 END,
       CASE WHEN (d BETWEEN '20260925' AND '20260927')
              OR (d BETWEEN '20261001' AND '20261007') THEN 0
            WHEN d IN ('20260920', '20261010') THEN 1
            WHEN (DATEDIFF(day, '19000101', d) % 7) + 1 <= 5 THEN 1
            ELSE 0 END
FROM days
WHERE NOT EXISTS (SELECT 1 FROM dbo.prediction_calendar AS c WHERE c.cal_date = days.d)
OPTION (MAXRECURSION 200);
GO

/* ---------------------------------------------------------------------------
   4. 查询函数与视图
   --------------------------------------------------------------------------- */
CREATE OR ALTER FUNCTION dbo.fn_latest_valid_prediction(@target_date date = NULL)
RETURNS bigint
AS
BEGIN
    DECLARE @run_id bigint;
    SELECT TOP (1) @run_id = r.run_id
    FROM dbo.prediction_run AS r
    JOIN dbo.prediction_dataset AS d ON d.dataset_version = r.dataset_version
    WHERE r.status = 'SUCCESS'
      AND r.error_message IS NULL
      AND r.target_date = DATEADD(day, 1, d.period_end)
      AND (@target_date IS NULL OR r.target_date = @target_date)
      AND (SELECT COUNT(*) FROM dbo.prediction_sales_daily AS sd
           WHERE sd.dataset_version = d.dataset_version) = d.row_count
      AND EXISTS (SELECT 1 FROM dbo.prediction_result AS pr WHERE pr.run_id = r.run_id)
      AND NOT EXISTS (
          SELECT 1
          FROM dbo.item_product AS p
          WHERE p.sale_status = 'ON_SALE'
            AND (
                NOT EXISTS (SELECT 1 FROM dbo.prediction_result AS pr
                            WHERE pr.run_id = r.run_id AND pr.product_id = p.product_id
                              AND pr.target_date = r.target_date)
                OR NOT EXISTS (SELECT 1 FROM dbo.prediction_metric AS pm
                               WHERE pm.run_id = r.run_id AND pm.product_id = p.product_id)
            )
      )
      AND NOT EXISTS (
          SELECT 1
          FROM dbo.prediction_result AS pr
          JOIN dbo.item_recipe AS rec ON rec.product_id = pr.product_id
          WHERE pr.run_id = r.run_id
            AND NOT EXISTS (
                SELECT 1 FROM dbo.prediction_material_demand AS d
                WHERE d.run_id = r.run_id AND d.product_id = pr.product_id
                  AND d.material_id = rec.material_id
            )
      )
      AND NOT EXISTS (
          SELECT 1
          FROM dbo.prediction_material_demand AS d
          WHERE d.run_id = r.run_id
            AND NOT EXISTS (
                SELECT 1 FROM dbo.replenishment_suggestion AS s
                WHERE s.run_id = r.run_id AND s.material_id = d.material_id
            )
      )
    ORDER BY r.run_id DESC;
    RETURN @run_id;
END;
GO

CREATE OR ALTER VIEW dbo.vw_latest_valid_prediction
AS
SELECT r.run_id, r.run_at, r.target_date, r.dataset_version,
       r.train_start, r.train_end, r.test_start, r.test_end,
       r.model_name, r.model_detail, r.safety_stock_rule,
       r.status, r.error_message
FROM dbo.prediction_run AS r
WHERE r.run_id = dbo.fn_latest_valid_prediction(NULL);
GO

CREATE OR ALTER VIEW dbo.vw_prediction_result
AS
SELECT r.run_id, r.run_at, r.target_date, r.dataset_version,
       pr.product_id, p.name AS product_name, p.size,
       pr.raw_predicted_qty, pr.predicted_qty, pr.rounded_qty,
       pm.train_rows, pm.test_rows, pm.mae, pm.rmse, pm.r2
FROM dbo.prediction_result AS pr
JOIN dbo.prediction_run AS r ON r.run_id = pr.run_id
JOIN dbo.item_product AS p ON p.product_id = pr.product_id
LEFT JOIN dbo.prediction_metric AS pm
       ON pm.run_id = pr.run_id AND pm.product_id = pr.product_id;
GO

CREATE OR ALTER VIEW dbo.vw_prediction_material_demand
AS
SELECT d.run_id, r.run_at, r.target_date, d.product_id, p.name AS product_name, p.size,
       d.material_id, m.name AS material_name, m.unit,
       d.predicted_qty, pr.rounded_qty, rec.qty AS recipe_qty, d.material_demand
FROM dbo.prediction_material_demand AS d
JOIN dbo.prediction_run AS r ON r.run_id = d.run_id
JOIN dbo.prediction_result AS pr
  ON pr.run_id = d.run_id AND pr.product_id = d.product_id
JOIN dbo.item_product AS p ON p.product_id = d.product_id
JOIN dbo.item_material AS m ON m.material_id = d.material_id
JOIN dbo.item_recipe AS rec
  ON rec.product_id = d.product_id AND rec.material_id = d.material_id;
GO

CREATE OR ALTER VIEW dbo.vw_replenishment_suggestion
AS
SELECT s.run_id, r.run_at, r.target_date, r.status AS run_status,
       s.material_id, m.name AS material_name, m.unit,
       s.material_demand, s.available_qty, s.safety_stock, s.suggested_qty,
       STUFF((SELECT N',' + d.product_id
              FROM dbo.prediction_material_demand AS d
              WHERE d.run_id = s.run_id AND d.material_id = s.material_id
              ORDER BY d.product_id
              FOR XML PATH(''), TYPE).value('.', 'nvarchar(max)'), 1, 1, N'') AS product_ids
FROM dbo.replenishment_suggestion AS s
JOIN dbo.prediction_run AS r ON r.run_id = s.run_id
JOIN dbo.item_material AS m ON m.material_id = s.material_id;
GO

CREATE OR ALTER VIEW dbo.vw_restock_feedback_detail
AS
SELECT f.feedback_id, f.run_id, f.restock_id, f.material_id,
       m.name AS material_name,
       f.suggested_qty AS material_suggested_qty,
       f.actual_qty AS material_actual_qty,
       f.stock_before AS material_stock_before,
       f.stock_after AS material_stock_after,
       f.status, f.executed_at, f.message,
       d.product_id, p.name AS product_name, d.material_demand AS product_material_demand,
       pr.rounded_qty
FROM dbo.restock_feedback AS f
LEFT JOIN dbo.item_material AS m ON m.material_id = f.material_id
LEFT JOIN dbo.prediction_material_demand AS d
       ON d.run_id = f.run_id AND d.material_id = f.material_id
LEFT JOIN dbo.item_product AS p ON p.product_id = d.product_id
LEFT JOIN dbo.prediction_result AS pr
       ON pr.run_id = d.run_id AND pr.product_id = d.product_id;
GO

/* ---------------------------------------------------------------------------
   5. 预测成功后的补货建议生成
   --------------------------------------------------------------------------- */
CREATE OR ALTER PROCEDURE dbo.usp_build_replenishment_suggestions @run_id bigint
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF NOT EXISTS (SELECT 1 FROM dbo.prediction_run
                   WHERE run_id = @run_id AND status = 'SUCCESS' AND error_message IS NULL)
        THROW 51603, N'只有成功的预测运行才能生成补货建议。', 1;
    IF EXISTS (SELECT 1 FROM dbo.replenishment_suggestion WHERE run_id = @run_id)
        THROW 51602, N'该预测运行已经生成补货建议。', 1;
    INSERT dbo.prediction_material_demand
        (run_id, product_id, material_id, predicted_qty, material_demand)
    SELECT pr.run_id, pr.product_id, rec.material_id,
           pr.predicted_qty,
           CAST(ROUND(pr.rounded_qty * rec.qty, 2) AS decimal(14,2))
    FROM dbo.prediction_result AS pr
    JOIN dbo.item_recipe AS rec ON rec.product_id = pr.product_id
    WHERE pr.run_id = @run_id;
    IF @@ROWCOUNT = 0
        THROW 51604, N'没有可生成的原料需求。', 1;

    INSERT dbo.replenishment_suggestion
        (run_id, material_id, material_demand, available_qty, safety_stock)
    SELECT d.run_id, d.material_id,
           CAST(SUM(d.material_demand) AS decimal(14,2)),
           CAST(m.stock_qty - m.reserved_qty AS decimal(12,2)),
           m.safety_stock
    FROM dbo.prediction_material_demand AS d
    JOIN dbo.item_material AS m ON m.material_id = d.material_id
    WHERE d.run_id = @run_id
    GROUP BY d.run_id, d.material_id, m.stock_qty, m.reserved_qty, m.safety_stock;
    IF @@ROWCOUNT = 0
        THROW 51604, N'没有可生成的补货建议。', 1;
END;
GO

/* ---------------------------------------------------------------------------
   6. 从最新有效预测生成补货单（计划量不再人工填写）
   --------------------------------------------------------------------------- */
CREATE OR ALTER PROCEDURE dbo.usp_create_restock_from_prediction
    @restock_id char(8), @supplier_name nvarchar(100), @employee_id char(8),
    @created_at datetime2(0), @target_date date = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    SET IMPLICIT_TRANSACTIONS OFF;
    DECLARE @own bit = IIF(@@TRANCOUNT = 0, 1, 0);
    DECLARE @run_id bigint = NULL, @lines int = 0, @supplier nvarchar(100);
    SET @supplier = NULLIF(LTRIM(RTRIM(@supplier_name)), N'');
    BEGIN TRY
        IF @own = 1 BEGIN TRANSACTION;
        IF @supplier IS NULL
            THROW 51605, N'请提供供应商。', 1;
        IF NOT EXISTS (SELECT 1 FROM dbo.staff_employee
                       WHERE employee_id = @employee_id AND employ_status = 'ACTIVE')
            THROW 51202, N'验收员工不存在或已停用。', 1;
        IF EXISTS (SELECT 1 FROM dbo.inv_restock WITH (UPDLOCK, HOLDLOCK)
                   WHERE restock_id = @restock_id)
            THROW 51606, N'补货单已存在。', 1;
        SET @run_id = dbo.fn_latest_valid_prediction(@target_date);
        IF @run_id IS NULL
            THROW 51607, N'没有符合条件的有效预测。', 1;
        IF EXISTS (SELECT 1 FROM dbo.inv_restock WITH (UPDLOCK, HOLDLOCK)
                   WHERE prediction_run_id = @run_id AND restock_status <> 'CANCELLED')
            THROW 51610, N'该预测运行已有有效补货单，不能重复生成。', 1;
        IF NOT EXISTS (SELECT 1 FROM dbo.replenishment_suggestion
                       WHERE run_id = @run_id AND suggested_qty > 0)
            THROW 51608, N'最新有效预测没有需要补货的原料。', 1;

        INSERT dbo.inv_restock
            (restock_id, supplier_name, restock_status, employee_id, created_at, prediction_run_id)
        VALUES (@restock_id, @supplier, 'PENDING', @employee_id, @created_at, @run_id);
        INSERT dbo.inv_restock_item (restock_id, material_id, qty)
        SELECT @restock_id, material_id, suggested_qty
        FROM dbo.replenishment_suggestion
        WHERE run_id = @run_id AND suggested_qty > 0;
        SET @lines = @@ROWCOUNT;
        IF @lines = 0
            THROW 51609, N'没有可写入的补货明细。', 1;

        INSERT dbo.restock_feedback
            (run_id, restock_id, material_id, suggested_qty, actual_qty,
             stock_before, stock_after, status, executed_at, message)
        SELECT @run_id, @restock_id, i.material_id, i.qty, 0,
               m.stock_qty, m.stock_qty, 'PENDING', @created_at,
               N'预测补货单已生成，待验收'
        FROM dbo.inv_restock_item AS i
        JOIN dbo.item_material AS m ON m.material_id = i.material_id
        WHERE i.restock_id = @restock_id;

        IF @own = 1 COMMIT;
        SELECT @run_id AS run_id, @restock_id AS restock_id, @lines AS material_lines,
               (SELECT target_date FROM dbo.prediction_run WHERE run_id = @run_id) AS target_date;
    END TRY
    BEGIN CATCH
        DECLARE @err nvarchar(2000) = ERROR_MESSAGE();
        IF @own = 1 AND XACT_STATE() <> 0 ROLLBACK;
        IF @own = 1 AND @run_id IS NOT NULL
        BEGIN
            BEGIN TRY
                INSERT dbo.restock_feedback
                    (run_id, restock_id, material_id, suggested_qty, actual_qty,
                     stock_before, stock_after, status, executed_at, message)
                VALUES (@run_id, NULL, NULL, NULL, 0, NULL, NULL, 'FAILED',
                        SYSDATETIME(), LEFT(@err, 1000));
            END TRY
            BEGIN CATCH
            END CATCH;
        END
        ;THROW;
    END CATCH;
END;
GO

/* ---------------------------------------------------------------------------
   7. v3 补货验收：保留 v2.7 行为，增加预测补货反馈。
   --------------------------------------------------------------------------- */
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
    DECLARE @run_id bigint = NULL;
    DECLARE @changes TABLE
        (material_id char(8), qty decimal(10,2), before_qty decimal(10,2), after_qty decimal(10,2));
    SET @received_at=ISNULL(@received_at,SYSDATETIME());
    BEGIN TRY
        IF @own=1 BEGIN TRANSACTION;
        SELECT @status=restock_status, @n=receipt_no, @run_id=prediction_run_id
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
        DECLARE @before decimal(10,2);
        DECLARE receipts CURSOR LOCAL FAST_FORWARD FOR SELECT material_id,qty FROM @items ORDER BY material_id;
        OPEN receipts;
        FETCH NEXT FROM receipts INTO @material_id,@qty;
        WHILE @@FETCH_STATUS=0
        BEGIN
            SELECT @before=stock_qty FROM dbo.item_material WITH (UPDLOCK,HOLDLOCK)
                WHERE material_id=@material_id;
            IF @before IS NULL THROW 51204, N'原料不存在。', 1;
            UPDATE dbo.item_material SET stock_qty=stock_qty+@qty WHERE material_id=@material_id;
            IF @@ROWCOUNT<>1 THROW 51204, N'原料不存在。', 1;
            UPDATE dbo.inv_restock_item SET received_qty=received_qty+@qty
                WHERE restock_id=@restock_id AND material_id=@material_id;
            INSERT dbo.inv_stock_log(material_id,log_type,qty,restock_id,employee_id,created_at)
                VALUES(@material_id,'IN',@qty,@restock_id,@employee_id,@received_at);
            INSERT @changes(material_id,qty,before_qty,after_qty)
                VALUES(@material_id,@qty,@before,@before+@qty);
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

        IF @run_id IS NOT NULL
        BEGIN
            INSERT dbo.restock_feedback
                (run_id, restock_id, material_id, suggested_qty, actual_qty,
                 stock_before, stock_after, status, executed_at, message)
            SELECT @run_id, @restock_id, c.material_id,
                   (SELECT s.suggested_qty FROM dbo.replenishment_suggestion AS s
                    WHERE s.run_id=@run_id AND s.material_id=c.material_id),
                   c.qty, c.before_qty, c.after_qty, @status, @received_at,
                   LEFT(CONCAT(
                       CASE WHEN @status='PARTIAL' THEN N'本批部分入库，剩余量待后续批次；'
                            ELSE N'本批入库完成；' END,
                       N'建议量 ',
                       COALESCE((SELECT s.suggested_qty FROM dbo.replenishment_suggestion AS s
                                 WHERE s.run_id=@run_id AND s.material_id=c.material_id),0),
                       N'，累计实收 ',
                       (SELECT i.received_qty FROM dbo.inv_restock_item AS i
                        WHERE i.restock_id=@restock_id AND i.material_id=c.material_id),
                       N'，本批 ',
                       c.qty,
                       CASE WHEN @status='PARTIAL' THEN N'；差异原因为分批实收。' ELSE N'。' END), 1000)
            FROM @changes AS c;
        END;
        IF @own=1 COMMIT;
        SELECT 1 AS affected;
    END TRY
    BEGIN CATCH
        IF @own=1 AND XACT_STATE()<>0 ROLLBACK;
        EXEC sys.sp_set_session_context @key=N'employee_id', @value=@old;
        IF @own=1 AND @run_id IS NOT NULL
        BEGIN
            BEGIN TRY
                INSERT dbo.restock_feedback
                    (run_id, restock_id, material_id, suggested_qty, actual_qty,
                     stock_before, stock_after, status, executed_at, message)
                VALUES (@run_id, @restock_id, NULL, NULL, 0, NULL, NULL, 'FAILED',
                        SYSDATETIME(), LEFT(ERROR_MESSAGE(), 1000));
            END TRY
            BEGIN CATCH
            END CATCH;
        END
        ;THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.usp_cancel_restock @restock_id char(8)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @run_id bigint = NULL, @updated int = 0;
    SELECT @run_id = prediction_run_id FROM dbo.inv_restock WITH (UPDLOCK, HOLDLOCK)
        WHERE restock_id = @restock_id AND restock_status = 'PENDING' AND receipt_no = 0;
    IF @run_id IS NOT NULL
    BEGIN
        UPDATE dbo.inv_restock SET restock_status = 'CANCELLED'
            WHERE restock_id = @restock_id AND restock_status = 'PENDING' AND receipt_no = 0;
        SET @updated = @@ROWCOUNT;
        IF @updated = 1
            INSERT dbo.restock_feedback
                (run_id, restock_id, material_id, suggested_qty, actual_qty,
                 stock_before, stock_after, status, executed_at, message)
            VALUES (@run_id, @restock_id, NULL, NULL, 0, NULL, NULL, 'CANCELLED',
                    SYSDATETIME(), N'预测补货单在验收前取消，库存未变动。');
        SELECT @updated AS affected;
        RETURN;
    END
    UPDATE dbo.inv_restock SET restock_status = 'CANCELLED'
        WHERE restock_id = @restock_id AND restock_status = 'PENDING' AND receipt_no = 0;
    SELECT @@ROWCOUNT AS affected;
END;
GO

-- 应用层在事务回滚后调用，独立记录失败反馈，不能和业务事务一起回滚。
CREATE OR ALTER PROCEDURE dbo.usp_record_restock_failure
    @run_id bigint, @restock_id char(8) = NULL, @message nvarchar(1000) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF NOT EXISTS (SELECT 1 FROM dbo.prediction_run WHERE run_id = @run_id)
        THROW 51611, N'预测运行不存在，不能记录补货失败。', 1;
    IF @restock_id IS NOT NULL AND NOT EXISTS
        (SELECT 1 FROM dbo.inv_restock WHERE restock_id = @restock_id)
        SET @restock_id = NULL;
    INSERT dbo.restock_feedback
        (run_id, restock_id, material_id, suggested_qty, actual_qty,
         stock_before, stock_after, status, executed_at, message)
    VALUES (@run_id, @restock_id, NULL, NULL, 0, NULL, NULL, 'FAILED',
            SYSDATETIME(), LEFT(COALESCE(@message, N'补货事务执行失败。'), 1000));
END;
GO

/* ---------------------------------------------------------------------------
   8. 授权：库存员可读取预测、调用预测补货；店长只读预测与反馈。
   --------------------------------------------------------------------------- */
GRANT SELECT ON dbo.prediction_dataset TO role_stock_keeper;
GRANT SELECT ON dbo.prediction_calendar TO role_stock_keeper;
GRANT SELECT ON dbo.prediction_sales_daily TO role_stock_keeper;
GRANT SELECT ON dbo.prediction_run TO role_stock_keeper;
GRANT SELECT ON dbo.prediction_result TO role_stock_keeper;
GRANT SELECT ON dbo.prediction_metric TO role_stock_keeper;
GRANT SELECT ON dbo.prediction_material_demand TO role_stock_keeper;
GRANT SELECT ON dbo.replenishment_suggestion TO role_stock_keeper;
GRANT SELECT ON dbo.restock_feedback TO role_stock_keeper;
GRANT SELECT ON dbo.vw_latest_valid_prediction TO role_stock_keeper;
GRANT SELECT ON dbo.vw_prediction_result TO role_stock_keeper;
GRANT SELECT ON dbo.vw_prediction_material_demand TO role_stock_keeper;
GRANT SELECT ON dbo.vw_replenishment_suggestion TO role_stock_keeper;
GRANT SELECT ON dbo.vw_restock_feedback_detail TO role_stock_keeper;
GRANT EXECUTE ON dbo.fn_latest_valid_prediction TO role_stock_keeper;
GRANT EXECUTE ON dbo.usp_create_restock_from_prediction TO role_stock_keeper;
GRANT EXECUTE ON dbo.usp_build_replenishment_suggestions TO role_stock_keeper;
GRANT EXECUTE ON dbo.usp_record_restock_failure TO role_stock_keeper;

GRANT SELECT ON dbo.prediction_dataset TO role_manager;
GRANT SELECT ON dbo.prediction_calendar TO role_manager;
GRANT SELECT ON dbo.prediction_sales_daily TO role_manager;
GRANT SELECT ON dbo.prediction_run TO role_manager;
GRANT SELECT ON dbo.prediction_result TO role_manager;
GRANT SELECT ON dbo.prediction_metric TO role_manager;
GRANT SELECT ON dbo.prediction_material_demand TO role_manager;
GRANT SELECT ON dbo.replenishment_suggestion TO role_manager;
GRANT SELECT ON dbo.restock_feedback TO role_manager;
GRANT SELECT ON dbo.vw_latest_valid_prediction TO role_manager;
GRANT SELECT ON dbo.vw_prediction_result TO role_manager;
GRANT SELECT ON dbo.vw_prediction_material_demand TO role_manager;
GRANT SELECT ON dbo.vw_replenishment_suggestion TO role_manager;
GRANT SELECT ON dbo.vw_restock_feedback_detail TO role_manager;
GRANT EXECUTE ON dbo.fn_latest_valid_prediction TO role_manager;
GRANT VIEW DEFINITION ON dbo.usp_create_restock_from_prediction TO role_manager;
GRANT VIEW DEFINITION ON dbo.usp_build_replenishment_suggestions TO role_manager;
GRANT VIEW DEFINITION ON dbo.usp_record_restock_failure TO role_manager;
GO
