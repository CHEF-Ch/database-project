# Chen ER图2.0

对应当前应用v1.0；图例、基数解释与导出文件见 [README](README.md)。

```mermaid
erDiagram
    %% ================= 商品域 =================
    item_product["商品 / item_product"] {
        char product_id PK "P+7位序号"
        varchar name "候选码(name,size)"
        varchar size "候选码(name,size)"
        decimal unit_price "售价>0"
        varchar sale_status "ON_SALE/OFF_SHELF"
    }
    item_material["原料 / 加料 / item_material"] {
        char material_id PK "M+7位序号"
        varchar name UK "原料名唯一"
        varchar unit "克/毫升/个"
        varchar material_kind "INGREDIENT/ADDON"
        decimal stock_qty "现存量>=0"
        decimal reserved_qty "预留量>=0"
        decimal safety_stock "安全库存>=0"
        int shelf_life_days "可空=不管控效期"
    }
    item_recipe["配方 / item_recipe"] {
        char product_id PK, FK
        char material_id PK, FK
        decimal qty "每杯标准用量>0"
    }
    item_addon_option["加料选项 / item_addon_option"] {
        char product_id PK, FK
        char material_id PK, FK "须为ADDON(代码)"
        decimal addon_price "加料单价>0"
        decimal addon_qty "每份用量>0"
        varchar addon_status "AVAILABLE/UNAVAILABLE"
    }

    %% ================= 订单域 =================
    shop_order["订单 / shop_order"] {
        char order_id PK "YYYYMMDD+4位序号"
        varchar channel "COUNTER/PLATFORM"
        varchar order_mode "仅到店单"
        varchar order_status "6状态"
        char member_id FK "可空"
        char employee_id FK "经办"
        decimal item_subtotal "券前金额>=0"
        decimal coupon_discount "券优惠>=0"
        decimal total_amount "=小计-优惠"
        varchar pay_method "CASH/ONLINE/BALANCE"
        varchar pay_txn_no UK "幂等键(可空)"
    }
    order_item["订单明细 / order_item"] {
        char order_id PK, FK
        smallint item_line PK "单内行号"
        char product_id FK
        varchar size "杯型快照"
        varchar sugar_level "糖度"
        varchar ice_level "冰量"
        varchar temp_level "温度"
        int qty "杯数>0"
        decimal unit_price "成交价快照>0"
    }
    order_item_addon["加料明细 / order_item_addon"] {
        char order_id PK, FK
        smallint item_line PK, FK
        char material_id PK, FK
        int qty "加料份数>0"
        decimal addon_price "加料单价快照>0"
    }
    order_platform["平台订单信息 / order_platform"] {
        char order_id PK, FK "弱实体1:0..1"
        varchar platform_order_no UK "幂等键"
        varchar platform_name "MEITUAN/ELEME"
        varchar delivery_address "配送地址"
        decimal delivery_fee ">=0"
        decimal commission_rate "0..1"
        decimal commission_amount ">=0"
    }

    %% ================= 库存域 =================
    inv_stock_log["库存流水 / inv_stock_log"] {
        bigint stock_log_id PK "代理键"
        char material_id FK
        varchar log_type "IN/SALE/LOSS/GAIN/SHORT"
        decimal qty "绝对值>0"
        char order_id FK "SALE才关联(可空)"
        char restock_id FK "IN才关联(可空)"
        char employee_id FK "经办"
    }
    inv_restock["补货单 / inv_restock"] {
        char restock_id PK "R+7位序号"
        varchar supplier_name "仅记名称"
        varchar restock_status "PENDING/RECEIVED/CANCELLED"
        char employee_id FK "经办"
    }
    inv_restock_item["补货明细 / inv_restock_item"] {
        char restock_id PK, FK
        char material_id PK, FK
        decimal qty "补货数量>0"
    }

    %% ================= 会员域 =================
    member_member["会员 / member_member"] {
        char member_id PK "C+7位序号"
        varchar phone UK "可空(筛选唯一)"
        varchar name "可空"
        int points "积分快照>=0"
        decimal balance "余额快照>=0"
    }
    member_point_log["积分流水 / member_point_log"] {
        bigint point_log_id PK "代理键"
        char member_id FK
        varchar point_type "EARN_SALE/EARN_RECHARGE/REVERSAL"
        int points "绝对值>0"
        char order_id FK "非充值才关联"
    }
    member_balance_log["储值流水 / member_balance_log"] {
        bigint balance_log_id PK "代理键"
        char member_id FK
        varchar balance_type "RECHARGE/SPEND/REFUND"
        decimal amount "绝对值>0"
        char order_id FK "消费/退款才关联"
        varchar external_ref UK "幂等键(可空)"
    }

    %% ================= 券域 =================
    mkt_coupon_rule["券规则 / mkt_coupon_rule"] {
        char coupon_rule_id PK "CP+6位序号"
        varchar coupon_name "券名"
        varchar coupon_type "仅FULL_REDUCTION"
        decimal threshold_amount "满X>0"
        decimal discount_amount "减Y>0且<=X"
        date valid_from "有效期起"
        date valid_to "有效期止"
    }
    mkt_member_coupon["会员持券 / mkt_member_coupon"] {
        bigint member_coupon_id PK "代理键"
        char coupon_rule_id FK
        char member_id FK
        varchar coupon_status "UNUSED/LOCKED/USED/RETURNED"
        char used_order_id FK "核销单(可空)"
    }

    %% ================= 员工 =================
    staff_employee["员工 / staff_employee"] {
        char employee_id PK "E+7位序号"
        varchar name "姓名"
        varchar job_title "CASHIER/MAKER/STOCK_KEEPER/MANAGER"
        varchar employ_status "ACTIVE/RESIGNED"
    }

    %% ================= 联系（25 条线 = 25 外码；R1/R2/R7/R14/R19 各拆 a/b） =================
    item_product ||--o{ item_recipe : "R1a 定义配方(0..N;业务至少1)"
    item_material ||--o{ item_recipe : "R1b 用于配方(0..N)"
    item_product ||--o{ item_addon_option : "R2a 提供加料(0..N)"
    item_material ||--o{ item_addon_option : "R2b 作为加料(0..N)"
    staff_employee ||--o{ shop_order : "R3 经办(0..N)"
    member_member |o--o{ shop_order : "R4 下单(0..N,可空)"
    shop_order ||--o{ order_item : "R5 包含(0..N;业务至少1)"
    item_product ||--o{ order_item : "R6 被订购(0..N)"
    order_item ||--o{ order_item_addon : "R7a 加料(0..N)"
    item_material ||--o{ order_item_addon : "R7b 加料用(0..N)"
    shop_order ||--o| order_platform : "R8 平台信息(0..1)"
    item_material ||--o{ inv_stock_log : "R9 库存变动(0..N)"
    shop_order |o--o{ inv_stock_log : "R10 销售扣料(0..N,可空)"
    inv_restock |o--o{ inv_stock_log : "R11 入库(0..N,可空)"
    staff_employee ||--o{ inv_stock_log : "R12 经办(0..N)"
    staff_employee ||--o{ inv_restock : "R13 经办(0..N)"
    inv_restock ||--o{ inv_restock_item : "R14a 包含(0..N;业务至少1)"
    item_material ||--o{ inv_restock_item : "R14b 补货(0..N)"
    member_member ||--o{ member_point_log : "R15 产生(0..N)"
    shop_order |o--o{ member_point_log : "R16 计分/冲正(0..N,可空)"
    member_member ||--o{ member_balance_log : "R17 产生(0..N)"
    shop_order |o--o{ member_balance_log : "R18 消费/退款(0..N,可空)"
    member_member ||--o{ mkt_member_coupon : "R19a 持有(0..N)"
    mkt_coupon_rule ||--o{ mkt_member_coupon : "R19b 发放(0..N)"
    shop_order |o--o| mkt_member_coupon : "R20 核销(0..1,可空;每单最多一张)"

```
