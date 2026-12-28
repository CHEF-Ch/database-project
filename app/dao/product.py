"""商品域 DAO：商品、配方、商品-加料选项。

所有函数都接收一个已打开的游标（``cur``），由业务层决定连接与事务边界。
SQL 全部使用 ``?`` 参数绑定，禁止把用户输入拼进语句。
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.dao._utils import (
    fetch_one,
    fetch_scalar,
    normalise_limit,
    normalise_offset,
    rows_to_dicts,
)
from app.errors import AppError, ErrCode

_PRODUCT_COLUMNS = "product_id, name, size, unit_price, sale_status"


def _money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def list_products(
    cur,
    *,
    q: str | None = None,
    sale_status: str | None = None,
    limit: int | None = 100,
    offset: int | None = 0,
) -> list[dict[str, Any]]:
    """商品列表，可按名称模糊搜索、销售状态过滤，分页返回。"""
    where: list[str] = []
    params: list[Any] = []
    if q:
        where.append("name LIKE ?")
        params.append(f"%{q}%")
    if sale_status:
        where.append("sale_status = ?")
        params.append(sale_status)

    sql = f"SELECT {_PRODUCT_COLUMNS} FROM dbo.item_product"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY product_id OFFSET ? ROWS FETCH NEXT ? ROWS ONLY"
    params.extend([normalise_offset(offset), normalise_limit(limit)])

    cur.execute(sql, *params)
    return rows_to_dicts(cur)


def get_product(cur, product_id: str, *, for_update: bool = False) -> dict[str, Any] | None:
    """按主码取商品；``for_update=True`` 时加行锁，供下单/改价事务使用。"""
    lock = " WITH (UPDLOCK, ROWLOCK)" if for_update else ""
    cur.execute(
        f"SELECT {_PRODUCT_COLUMNS} FROM dbo.item_product{lock} WHERE product_id = ?",
        product_id,
    )
    return fetch_one(cur)


def find_product_by_name_size(cur, name: str, size: str) -> dict[str, Any] | None:
    """按候选码 ``(name, size)`` 查商品，用于重复校验。"""
    cur.execute(
        f"SELECT {_PRODUCT_COLUMNS} FROM dbo.item_product WHERE name = ? AND size = ?",
        name,
        size,
    )
    return fetch_one(cur)


def next_product_id(cur) -> str:
    """生成下一个商品主码：``P`` + 7 位序号。

    使用 ``UPDLOCK, HOLDLOCK`` 在事务内锁住范围，避免并发取到同一个号。
    调用方必须在事务中执行；序号超过 7 位时抛 ValueError。
    """
    cur.execute(
        "SELECT ISNULL(MAX(TRY_CAST(SUBSTRING(product_id, 2, 7) AS int)), 0) + 1 "
        "FROM dbo.item_product WITH (UPDLOCK, HOLDLOCK)"
    )
    number = int(fetch_scalar(cur, 1))
    if number > 9_999_999:
        raise AppError(ErrCode.BUSINESS_RULE, detail="商品主码序号已超过 7 位")
    return f"P{number:07d}"


def create_product(
    cur,
    *,
    name: str,
    size: str,
    unit_price: Decimal | int | float,
    sale_status: str = "ON_SALE",
    product_id: str | None = None,
) -> dict[str, Any]:
    """新增商品；未传 ``product_id`` 时自动取下一个主码。"""
    product_id = product_id or next_product_id(cur)
    cur.execute(
        """
        INSERT INTO dbo.item_product (product_id, name, size, unit_price, sale_status)
        OUTPUT INSERTED.product_id, INSERTED.name, INSERTED.size,
               INSERTED.unit_price, INSERTED.sale_status
        VALUES (?, ?, ?, ?, ?)
        """,
        product_id,
        name,
        size,
        _money(unit_price),
        sale_status,
    )
    created = fetch_one(cur)
    if created is None:
        raise AppError(ErrCode.INTERNAL, detail="商品插入后未返回行")
    return created


def update_product(cur, product_id: str, **changes: Any) -> bool:
    """按主码更新商品的可写字段，返回是否命中一行。

    白名单字段：``name`` / ``size`` / ``unit_price`` / ``sale_status``。
    未提供任何可写字段或值全为 None 时返回 False。
    """
    allowed = ("name", "size", "unit_price", "sale_status")
    fields: list[str] = []
    params: list[Any] = []
    for key in allowed:
        if key not in changes or changes[key] is None:
            continue
        fields.append(f"{key} = ?")
        value = changes[key]
        params.append(_money(value) if key == "unit_price" else value)

    if not fields:
        return False

    params.append(product_id)
    cur.execute(
        f"UPDATE dbo.item_product SET {', '.join(fields)} WHERE product_id = ?",
        *params,
    )
    return cur.rowcount == 1


def list_recipe(cur, product_id: str) -> list[dict[str, Any]]:
    """取某商品的配方行（原料 + 每杯标准用量）。"""
    cur.execute(
        """
        SELECT r.material_id, m.name AS material_name, m.unit,
               m.material_kind, r.qty
        FROM dbo.item_recipe AS r
        JOIN dbo.item_material AS m ON m.material_id = r.material_id
        WHERE r.product_id = ?
        ORDER BY r.material_id
        """,
        product_id,
    )
    return rows_to_dicts(cur)


def list_addon_options(cur, product_id: str) -> list[dict[str, Any]]:
    """取某商品可选的加料（含加料单价、每份用量、上下架状态）。"""
    cur.execute(
        """
        SELECT a.product_id, a.material_id, m.name AS material_name, m.unit,
               a.addon_price, a.addon_qty, a.addon_status
        FROM dbo.item_addon_option AS a
        JOIN dbo.item_material AS m ON m.material_id = a.material_id
        WHERE a.product_id = ?
        ORDER BY a.material_id
        """,
        product_id,
    )
    return rows_to_dicts(cur)


def get_addon_option(
    cur,
    product_id: str,
    material_id: str,
    *,
    for_update: bool = False,
) -> dict[str, Any] | None:
    """取某商品的某个加料选项；下单时用于校验加料归属并取价。"""
    lock = " WITH (UPDLOCK, ROWLOCK)" if for_update else ""
    cur.execute(
        f"""
        SELECT a.product_id, a.material_id, m.name AS material_name, m.unit,
               m.material_kind, a.addon_price, a.addon_qty, a.addon_status
        FROM dbo.item_addon_option AS a{lock}
        JOIN dbo.item_material AS m ON m.material_id = a.material_id
        WHERE a.product_id = ? AND a.material_id = ?
        """,
        product_id,
        material_id,
    )
    return fetch_one(cur)


def list_material_options(cur, *, kind: str | None = None) -> list[dict[str, Any]]:
    """维护页下拉用的原料列表；可按 ``material_kind`` 过滤。"""
    sql = "SELECT material_id, name, unit, material_kind FROM dbo.item_material"
    params: list[Any] = []
    if kind is not None:
        sql += " WHERE material_kind = ?"
        params.append(kind)
    sql += " ORDER BY material_id"
    cur.execute(sql, *params)
    return rows_to_dicts(cur)


def get_material(cur, material_id: str, *, for_update: bool = False) -> dict[str, Any] | None:
    """按主码取原料/加料基础信息。"""
    lock = " WITH (UPDLOCK, ROWLOCK)" if for_update else ""
    cur.execute(
        f"SELECT material_id, name, unit, material_kind "
        f"FROM dbo.item_material{lock} WHERE material_id = ?",
        material_id,
    )
    return fetch_one(cur)


def get_recipe_row(cur, product_id: str, material_id: str) -> dict[str, Any] | None:
    """取某商品某原料的配方行（含原料名称、单位与类别）。"""
    cur.execute(
        """
        SELECT r.product_id, r.material_id, m.name AS material_name, m.unit,
               m.material_kind, r.qty
        FROM dbo.item_recipe AS r
        JOIN dbo.item_material AS m ON m.material_id = r.material_id
        WHERE r.product_id = ? AND r.material_id = ?
        """,
        product_id,
        material_id,
    )
    return fetch_one(cur)


def count_recipe_rows(cur, product_id: str) -> int:
    """统计某商品当前配方行数。"""
    cur.execute("SELECT COUNT(*) FROM dbo.item_recipe WHERE product_id = ?", product_id)
    return int(fetch_scalar(cur, 0) or 0)


def create_recipe_row(
    cur,
    *,
    product_id: str,
    material_id: str,
    qty: Decimal | int | float | str,
) -> dict[str, Any] | None:
    """新增一条配方行并返回该行。"""
    cur.execute(
        """
        INSERT INTO dbo.item_recipe (product_id, material_id, qty)
        VALUES (?, ?, ?)
        """,
        product_id,
        material_id,
        _money(qty),
    )
    return get_recipe_row(cur, product_id, material_id)


def update_recipe_row(
    cur,
    product_id: str,
    material_id: str,
    qty: Decimal | int | float | str,
) -> bool:
    """按复合主码更新配方用量；返回是否命中一行。"""
    cur.execute(
        "UPDATE dbo.item_recipe SET qty = ? WHERE product_id = ? AND material_id = ?",
        _money(qty),
        product_id,
        material_id,
    )
    return cur.rowcount == 1


def delete_recipe_row(cur, product_id: str, material_id: str) -> bool:
    """按复合主码删除配方行；返回是否命中一行。"""
    cur.execute(
        "DELETE FROM dbo.item_recipe WHERE product_id = ? AND material_id = ?",
        product_id,
        material_id,
    )
    return cur.rowcount == 1


def create_addon_option(
    cur,
    *,
    product_id: str,
    material_id: str,
    addon_price: Decimal | int | float | str,
    addon_qty: Decimal | int | float | str,
    addon_status: str = "AVAILABLE",
) -> dict[str, Any] | None:
    """新增加料选项；带触发器的表不使用裸 OUTPUT，插入后重新查询返回。"""
    cur.execute(
        """
        INSERT INTO dbo.item_addon_option
            (product_id, material_id, addon_price, addon_qty, addon_status)
        VALUES (?, ?, ?, ?, ?)
        """,
        product_id,
        material_id,
        _money(addon_price),
        _money(addon_qty),
        addon_status,
    )
    return get_addon_option(cur, product_id, material_id)


def update_addon_option(cur, product_id: str, material_id: str, **changes: Any) -> bool:
    """按复合主码更新加料选项白名单字段，返回是否命中一行。"""
    allowed = ("addon_price", "addon_qty", "addon_status")
    fields: list[str] = []
    params: list[Any] = []
    for key in allowed:
        if key not in changes or changes[key] is None:
            continue
        fields.append(f"{key} = ?")
        value = changes[key]
        if key in {"addon_price", "addon_qty"}:
            value = _money(value)
        params.append(value)
    if not fields:
        return False
    params.extend([product_id, material_id])
    cur.execute(
        f"UPDATE dbo.item_addon_option SET {', '.join(fields)} "
        "WHERE product_id = ? AND material_id = ?",
        *params,
    )
    return cur.rowcount == 1


def find_pending_order_without_usage(cur, product_id: str) -> str | None:
    """查找含该商品、仍待支付且缺少原料耗用快照的订单号。"""
    cur.execute(
        """
        SELECT TOP 1 o.order_id
        FROM dbo.shop_order AS o
        JOIN dbo.order_item AS i ON i.order_id = o.order_id
        WHERE o.order_status = 'PENDING'
          AND i.product_id = ?
          AND NOT EXISTS (
              SELECT 1 FROM dbo.order_material_usage AS u
              WHERE u.order_id = o.order_id
          )
        ORDER BY o.order_id
        """,
        product_id,
    )
    value = fetch_scalar(cur)
    return str(value) if value is not None else None
