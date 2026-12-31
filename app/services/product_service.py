"""商品域业务层：字段校验、商品维护（读/写）。

职责（对应 docs/09 §2 业务层）：
  · 读操作走当前会话角色的连接，让数据库层 SELECT 权限在 DB_AUTH=sql 下兜底；
  · 写操作走 ``manager`` 连接（product.write 只有店长有），事务边界交给 DAO 闭环；
  · 只做基础校验，重复 (name, size) 等候选码冲突交给数据库唯一约束 → 2627 → E5002。
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from app.dao import product as _product
from app.dao.connection import db_cursor, schema_version
from app.services._decimal import decimal_input
from app.errors import AppError, ErrCode
from app.services.permissions import PERMISSIONS, current_role

NAME_MAX = 100
SIZES = {"SMALL", "MEDIUM", "LARGE"}
SALE_STATUSES = {"ON_SALE", "OFF_SHELF"}


def _money(value) -> Decimal:
    return decimal_input(value, label="价格")


def _clean_name(value) -> str:
    name = (value or "").strip()
    if not name:
        raise AppError(ErrCode.PARAM_INVALID, "商品名不能为空。")
    if len(name) > NAME_MAX:
        raise AppError(ErrCode.PARAM_INVALID, "商品名过长。")
    return name


def _check_size(value) -> str:
    size = (value or "").strip().upper()
    if size not in SIZES:
        raise AppError(ErrCode.PARAM_INVALID, detail=f"杯型不合法：{value!r}")
    return size


def _check_sale_status(value) -> str:
    status = (value or "ON_SALE").strip().upper()
    if status not in SALE_STATUSES:
        raise AppError(ErrCode.PARAM_INVALID, detail=f"销售状态不合法：{value!r}")
    return status


def _check_price(value) -> Decimal:
    price = _money(value)
    if price <= 0:
        raise AppError(ErrCode.PARAM_INVALID, "价格必须大于 0。")
    return price


def _map_unique_conflict(exc: AppError) -> AppError:
    """把 (name, size) 候选码冲突转成面向用户的精确提示。

    通用文案"数据不满足约束"对用户没有信息量（任务讲解要求"前端只显示面向用户的
    简明提示"）。这里只映射**唯一键冲突**（2627 / 2601 / UQ_item_product_*），
    其余约束（如 547 CHECK）保持原样，避免把"违反业务规则"误报成"重名"。
    写法与 ``order_service._is_order_id_collision`` 刻意保持同一风格。
    """
    if exc.code != ErrCode.DB_CONSTRAINT:
        return exc
    detail = exc.detail or ""
    if "2627" in detail or "2601" in detail or "UQ_item_product" in detail:
        return AppError(
            ErrCode.DB_CONSTRAINT,
            "该商品（名称 + 杯型）已存在，请改名或换杯型。",
            detail=detail,
        )
    return exc


# ---- 读 ----
def list_products(
    q: str | None = None,
    sale_status: str | None = None,
    limit: int | None = None,
    offset: int | None = None,
) -> list[dict]:
    """商品列表（名称模糊搜索 + 销售状态过滤 + 分页）。"""
    with db_cursor(current_role()) as cur:
        return _product.list_products(
            cur, q=q, sale_status=sale_status, limit=limit, offset=offset
        )


def get_product_detail(product_id: str) -> dict | None:
    """商品详情：基础字段 + 配方行 + 可选加料。不存在返回 None。"""
    with db_cursor(current_role()) as cur:
        detail = _product.get_product(cur, product_id)
        if detail is None:
            return None
        detail["recipe"] = _product.list_recipe(cur, product_id)
        detail["addons"] = _product.list_addon_options(cur, product_id)
        return detail


# ---- 写（manager）----
def create_product(
    name: str,
    size: str,
    unit_price,
    sale_status: str = "ON_SALE",
) -> dict:
    """新增商品；重复 (name, size) 由数据库唯一约束拒绝，并转成精确提示（E5002）。"""
    name = _clean_name(name)
    size = _check_size(size)
    unit_price = _check_price(unit_price)
    sale_status = _check_sale_status(sale_status)

    try:
        with db_cursor("manager", commit=True) as cur:
            return _product.create_product(
                cur,
                name=name,
                size=size,
                unit_price=unit_price,
                sale_status=sale_status,
            )
    except AppError as exc:
        raise _map_unique_conflict(exc) from exc


def update_product(product_id: str, **changes) -> dict:
    """按主码更新可写字段（name/size/unit_price/sale_status），返回更新后的行。"""
    product_id = (product_id or "").strip()
    if not product_id:
        raise AppError(ErrCode.PARAM_INVALID, "缺少商品编号。")

    cleaned: dict = {}
    if changes.get("name") is not None:
        cleaned["name"] = _clean_name(changes["name"])
    if changes.get("size") is not None:
        cleaned["size"] = _check_size(changes["size"])
    if changes.get("unit_price") is not None:
        cleaned["unit_price"] = _check_price(changes["unit_price"])
    if changes.get("sale_status") is not None:
        cleaned["sale_status"] = _check_sale_status(changes["sale_status"])

    if not cleaned:
        raise AppError(ErrCode.PARAM_INVALID, "没有可更新的字段。")

    # 注意：映射必须包住整段 ``with``——pyodbc 异常是在 db_cursor 退出时才被归类成
    # AppError 的，只包内层 DAO 调用会漏。（create_product 同理。）
    try:
        with db_cursor("manager", commit=True) as cur:
            if _product.get_product(cur, product_id) is None:
                raise AppError(ErrCode.NOT_FOUND)
            _product.update_product(cur, product_id, **cleaned)
            return _product.get_product(cur, product_id)
    except AppError as exc:                         # 改名/改杯型撞唯一键
        raise _map_unique_conflict(exc) from exc


# ---- F01 配方与加料维护（店长，schema >= 2.5）----
RECIPE_MATERIAL_KINDS = {"INGREDIENT", "ADDON"}
ADDON_MATERIAL_KIND = "ADDON"
ADDON_STATUSES = {"AVAILABLE", "UNAVAILABLE"}


def _require_product_write() -> str:
    """服务层也校验 product.write（路由层装饰器之外的第二道）。"""
    try:
        role = current_role()
    except RuntimeError:
        role = None
    if not role:
        raise AppError(ErrCode.AUTH_REQUIRED)
    if "product.write" not in PERMISSIONS.get(role, set()):
        raise AppError(ErrCode.FORBIDDEN, detail=f"role={role} lacks product.write")
    return role


def _check_id(value, *, label: str) -> str:
    text = str(value or "").strip()
    if len(text) != 8 or not text.isascii():
        raise AppError(ErrCode.PARAM_INVALID, f"{label}必须为 8 个 ASCII 字符。")
    return text


def _positive_decimal(value, *, label: str) -> Decimal:
    text = "" if value is None else str(value).strip()
    if not text:
        raise AppError(ErrCode.PARAM_INVALID, f"{label}不能为空。")
    try:
        original = Decimal(text)
        result = decimal_input(text, precision=10, scale=2, label=label)
    except (InvalidOperation, ValueError, AppError):
        raise AppError(
            ErrCode.PARAM_INVALID,
            f"{label}必须是大于 0 且最多两位小数的数值。",
        ) from None
    if not original.is_finite() or original != result:
        raise AppError(ErrCode.PARAM_INVALID, f"{label}最多保留两位小数。")
    if result <= 0:
        raise AppError(ErrCode.PARAM_INVALID, f"{label}必须大于 0。")
    return result


def _check_addon_status(value, *, default: str | None = None) -> str:
    if value is None and default is not None:
        return default
    status = str(value or "").strip().upper()
    if status not in ADDON_STATUSES:
        raise AppError(ErrCode.PARAM_INVALID, f"加料状态不合法：{value!r}")
    return status


def _require_writable_version(cur) -> str:
    version = schema_version(cur)
    if version not in {"2.5", "2.6", "2.7", "3.0"}:
        raise AppError(
            ErrCode.BUSINESS_RULE,
            "当前数据库版本过低（需 v2.5 及以上），不能维护配方与加料。",
        )
    return version


def _lock_product(cur, product_id: str) -> dict:
    product = _product.get_product(cur, product_id, for_update=True)
    if product is None:
        raise AppError(ErrCode.NOT_FOUND)
    return product


def _check_pending_snapshot(cur, product_id: str) -> None:
    order_id = _product.find_pending_order_without_usage(cur, product_id)
    if order_id is not None:
        raise AppError(
            ErrCode.BUSINESS_RULE,
            "该商品存在缺少原料耗用快照的待支付订单，请先核对处理后再维护配方或加料。",
            detail=f"pending order missing usage snapshot: {order_id}",
        )


def _load_material(cur, material_id: str) -> dict:
    material = _product.get_material(cur, material_id)
    if material is None:
        raise AppError(ErrCode.NOT_FOUND, detail=f"原料不存在：{material_id}")
    return material


def get_maintenance_data(product_id: str) -> dict:
    """维护页数据（店长可读）：商品、配方、加料选项与下拉原料。"""
    _require_product_write()
    product_id = _check_id(product_id, label="商品编号")
    with db_cursor("manager") as cur:
        _require_writable_version(cur)
        product = _product.get_product(cur, product_id)
        if product is None:
            raise AppError(ErrCode.NOT_FOUND)
        product["recipe"] = _product.list_recipe(cur, product_id)
        product["addons"] = _product.list_addon_options(cur, product_id)
        materials = _product.list_material_options(cur)
        addon_materials = [m for m in materials if m["material_kind"] == ADDON_MATERIAL_KIND]
        missing = _product.find_pending_order_without_usage(cur, product_id)
        return {
            "product": product,
            "materials": materials,
            "addon_materials": addon_materials,
            "pending_missing_snapshot": missing,
        }


def add_recipe(product_id: str, material_id: str, qty) -> dict:
    """新增基础配方行；配方允许 INGREDIENT / ADDON 两类原料。"""
    _require_product_write()
    product_id = _check_id(product_id, label="商品编号")
    material_id = _check_id(material_id, label="原料编号")
    qty = _positive_decimal(qty, label="每杯用量")
    with db_cursor("manager", commit=True) as cur:
        _require_writable_version(cur)
        _lock_product(cur, product_id)
        material = _load_material(cur, material_id)
        if material["material_kind"] not in RECIPE_MATERIAL_KINDS:
            raise AppError(ErrCode.BUSINESS_RULE, "该原料类别不能加入配方。")
        _check_pending_snapshot(cur, product_id)
        if _product.get_recipe_row(cur, product_id, material_id) is not None:
            raise AppError(ErrCode.BUSINESS_RULE, "该原料已在配方中，请直接修改用量。")
        return _product.create_recipe_row(
            cur, product_id=product_id, material_id=material_id, qty=qty
        )


def update_recipe(product_id: str, material_id: str, qty) -> dict:
    """修改本商品已有配方行的用量。"""
    _require_product_write()
    product_id = _check_id(product_id, label="商品编号")
    material_id = _check_id(material_id, label="原料编号")
    qty = _positive_decimal(qty, label="每杯用量")
    with db_cursor("manager", commit=True) as cur:
        _require_writable_version(cur)
        _lock_product(cur, product_id)
        if _product.get_recipe_row(cur, product_id, material_id) is None:
            raise AppError(ErrCode.NOT_FOUND)
        _check_pending_snapshot(cur, product_id)
        if not _product.update_recipe_row(cur, product_id, material_id, qty):
            raise AppError(ErrCode.NOT_FOUND)
        return _product.get_recipe_row(cur, product_id, material_id)


def delete_recipe(product_id: str, material_id: str) -> dict:
    """删除本商品已有配方行；在售商品不能删掉最后一条配方。"""
    _require_product_write()
    product_id = _check_id(product_id, label="商品编号")
    material_id = _check_id(material_id, label="原料编号")
    with db_cursor("manager", commit=True) as cur:
        _require_writable_version(cur)
        product = _lock_product(cur, product_id)
        row = _product.get_recipe_row(cur, product_id, material_id)
        if row is None:
            raise AppError(ErrCode.NOT_FOUND)
        _check_pending_snapshot(cur, product_id)
        if product["sale_status"] == "ON_SALE" and _product.count_recipe_rows(cur, product_id) <= 1:
            raise AppError(
                ErrCode.BUSINESS_RULE,
                "在售商品至少保留一条配方，不能删除最后一条配方。",
            )
        if not _product.delete_recipe_row(cur, product_id, material_id):
            raise AppError(ErrCode.NOT_FOUND)
        return row


def add_addon(product_id: str, material_id: str, addon_price, addon_qty, addon_status=None) -> dict:
    """新增加料选项；加料原料必须为 ADDON。"""
    _require_product_write()
    product_id = _check_id(product_id, label="商品编号")
    material_id = _check_id(material_id, label="加料编号")
    price = _positive_decimal(addon_price, label="加料单价")
    per_qty = _positive_decimal(addon_qty, label="每份用量")
    status = _check_addon_status(addon_status, default="AVAILABLE")
    with db_cursor("manager", commit=True) as cur:
        _require_writable_version(cur)
        _lock_product(cur, product_id)
        material = _load_material(cur, material_id)
        if material["material_kind"] != ADDON_MATERIAL_KIND:
            raise AppError(ErrCode.BUSINESS_RULE, "加料选项只能选择加料类（ADDON）原料。")
        _check_pending_snapshot(cur, product_id)
        if _product.get_addon_option(cur, product_id, material_id) is not None:
            raise AppError(ErrCode.BUSINESS_RULE, "该加料选项已存在，请直接修改。")
        return _product.create_addon_option(
            cur,
            product_id=product_id,
            material_id=material_id,
            addon_price=price,
            addon_qty=per_qty,
            addon_status=status,
        )


def update_addon(product_id: str, material_id: str, addon_price=None, addon_qty=None, addon_status=None) -> dict:
    """修改加料选项的价格、每份用量与上下架状态。"""
    _require_product_write()
    product_id = _check_id(product_id, label="商品编号")
    material_id = _check_id(material_id, label="加料编号")
    changes: dict = {}
    if addon_price is not None:
        changes["addon_price"] = _positive_decimal(addon_price, label="加料单价")
    if addon_qty is not None:
        changes["addon_qty"] = _positive_decimal(addon_qty, label="每份用量")
    if addon_status is not None:
        changes["addon_status"] = _check_addon_status(addon_status)
    if not changes:
        raise AppError(ErrCode.PARAM_INVALID, "没有可更新的字段。")
    with db_cursor("manager", commit=True) as cur:
        _require_writable_version(cur)
        _lock_product(cur, product_id)
        option = _product.get_addon_option(cur, product_id, material_id)
        if option is None:
            raise AppError(ErrCode.NOT_FOUND)
        if option["material_kind"] != ADDON_MATERIAL_KIND:
            raise AppError(ErrCode.BUSINESS_RULE, "加料选项只能引用加料类（ADDON）原料。")
        _check_pending_snapshot(cur, product_id)
        if not _product.update_addon_option(cur, product_id, material_id, **changes):
            raise AppError(ErrCode.NOT_FOUND)
        return _product.get_addon_option(cur, product_id, material_id)
