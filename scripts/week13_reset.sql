:ON ERROR EXIT
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;

-- 第十三周① 双会话基线：重置脚本（每轮实验 ②—⑤ 之间恢复基线，可复跑）
-- 在无其他会话活动时执行，恢复到 P=10、Q=8 及订单、补货单的基线状态。
IF DB_NAME() NOT LIKE 'MilkTeaShop[_]week11[_]week13%'
    THROW 51990, N'请在独立第十三周验收库执行（库名以 MilkTeaShop_week11_week13 开头）。', 1;
GO

DELETE dbo.inv_stock_log WHERE order_id IN ('209912130001','209912130002','209912130011','209912130012')
                         OR restock_id IN ('R9913001','R9913002','R9913003');
DELETE dbo.order_material_usage WHERE order_id IN ('209912130001','209912130002','209912130011','209912130012');
DELETE dbo.shop_order WHERE order_id IN ('209912130001','209912130002','209912130011','209912130012');
DELETE dbo.inv_restock_item WHERE restock_id IN ('R9913001','R9913002','R9913003');
DELETE dbo.inv_restock WHERE restock_id IN ('R9913001','R9913002','R9913003');
DELETE dbo.item_material WHERE material_id IN ('M9900001','M9900002');
DELETE dbo.inv_stock_audit WHERE material_id IN ('M9900001','M9900002');

INSERT dbo.item_material (material_id, name, material_kind, unit, stock_qty)
VALUES ('M9900001', N'第十三周 P', 'INGREDIENT', N'个', 10),
       ('M9900002', N'第十三周 Q', 'INGREDIENT', N'个', 8);

INSERT dbo.inv_restock (restock_id, supplier_name, employee_id, created_at)
VALUES ('R9913001', N'模拟供应商', 'E0000003', '2099-12-13'),
       ('R9913002', N'模拟供应商', 'E0000003', '2099-12-13');
INSERT dbo.inv_restock_item (restock_id, material_id, qty)
VALUES ('R9913001', 'M9900001', 5),
       ('R9913002', 'M9900002', 3);

INSERT dbo.shop_order
    (order_id, channel, order_mode, order_status, employee_id, item_subtotal,
     coupon_discount, total_amount, pay_method, created_at, paid_at)
VALUES ('209912130001', 'COUNTER', 'COUNTER_CASHIER', 'MAKING', 'E0000001', 20, 0, 20, 'CASH', '2099-12-13', '2099-12-13'),
       ('209912130002', 'COUNTER', 'COUNTER_CASHIER', 'MAKING', 'E0000001', 20, 0, 20, 'CASH', '2099-12-13', '2099-12-13');
INSERT dbo.order_item (order_id, item_line, product_id, size, sugar_level, ice_level, temp_level, qty, unit_price)
SELECT o.order_id, p.line, p.product_id, 'MEDIUM', 'FULL', 'REGULAR', 'COLD', 1, 10
FROM (VALUES ('209912130001'), ('209912130002')) AS o(order_id)
CROSS JOIN (VALUES (1, 'P0000001'), (2, 'P0000003')) AS p(line, product_id);
INSERT dbo.order_material_usage (order_id, material_id, qty)
SELECT o.order_id, m.material_id, 1
FROM (VALUES ('209912130001'), ('209912130002')) AS o(order_id)
CROSS JOIN (VALUES ('M9900001'), ('M9900002')) AS m(material_id);
INSERT dbo.inv_stock_log (material_id, log_type, qty, order_id, employee_id, created_at)
SELECT material_id, 'SALE', qty, order_id, 'E0000001', '2099-12-13'
FROM dbo.order_material_usage WHERE order_id IN ('209912130001','209912130002');
GO
PRINT N'PASS 第十三周基线已重置：P=10、Q=8，补货单与订单就绪';
