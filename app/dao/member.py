"""会员域 DAO：会员快照、积分/储值流水、券规则与会员持券。

积分/余额采用"快照 + 流水"双写（docs/02 §5.3）：
- 快照列在 ``member_member``，用条件 UPDATE 保证不透支；
- 每次变动写一条流水，方向由类型表达。
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.dao._utils import fetch_one, fetch_scalar, normalise_limit, normalise_offset, rows_to_dicts
from app.errors import AppError, ErrCode

_MEMBER_COLUMNS = "member_id, phone, name, points, balance, created_at"

_COUPON_SELECT = """
SELECT mc.member_coupon_id, mc.coupon_rule_id, mc.member_id,
       mc.coupon_status, mc.used_order_id, mc.issued_at,
       r.coupon_name, r.coupon_type, r.threshold_amount,
       r.discount_amount, r.valid_from, r.valid_to
FROM dbo.mkt_member_coupon AS mc{lock}
JOIN dbo.mkt_coupon_rule AS r ON r.coupon_rule_id = mc.coupon_rule_id
"""


def calculate_discount(
    cur, subtotal: Decimal, threshold: Decimal, discount: Decimal
) -> Decimal | None:
    cur.execute("SELECT dbo.fn_discount(?, ?, ?)", subtotal, threshold, discount)
    return fetch_scalar(cur)


def _dec(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def get_member(cur, member_id: str, *, for_update: bool = False) -> dict[str, Any] | None:
    """按主码取会员；``for_update=True`` 时加行锁（扣余额/积分前使用）。"""
    lock = " WITH (UPDLOCK, ROWLOCK)" if for_update else ""
    cur.execute(
        f"SELECT {_MEMBER_COLUMNS} FROM dbo.member_member{lock} WHERE member_id = ?",
        member_id,
    )
    return fetch_one(cur)


def get_coupon_rule(cur, coupon_rule_id: str) -> dict[str, Any] | None:
    """取券规则。"""
    cur.execute(
        """
        SELECT coupon_rule_id, coupon_name, coupon_type, threshold_amount,
               discount_amount, valid_from, valid_to
        FROM dbo.mkt_coupon_rule
        WHERE coupon_rule_id = ?
        """,
        coupon_rule_id,
    )
    return fetch_one(cur)


def list_account_logs(cur, member_id: str, *, kind: str, offset: int = 0, limit: int = 21):
    """Read a single member's ledger; table and column names are a fixed whitelist."""
    if kind == "points":
        table, columns, key = "member_point_log", "point_type, points", "point_log_id"
    elif kind == "balance":
        table, columns, key = "member_balance_log", "balance_type, amount", "balance_log_id"
    else:
        raise ValueError("Unknown ledger kind")
    cur.execute(
        f"SELECT {key}, {columns}, order_id, created_at FROM dbo.{table} "
        f"WHERE member_id = ? ORDER BY created_at DESC, {key} DESC "
        "OFFSET ? ROWS FETCH NEXT ? ROWS ONLY", member_id, offset, limit,
    )
    return rows_to_dicts(cur)


def list_member_coupons(
    cur,
    member_id: str,
    *,
    status: str | None = None,
    for_update: bool = False,
) -> list[dict[str, Any]]:
    """会员持券列表；可按状态过滤，``for_update=True`` 时加行锁。"""
    lock = " WITH (UPDLOCK, ROWLOCK)" if for_update else ""
    sql = _COUPON_SELECT.format(lock=lock)
    params: list[Any] = [member_id]
    sql += " WHERE mc.member_id = ?"
    if status:
        sql += " AND mc.coupon_status = ?"
        params.append(status)
    sql += " ORDER BY mc.member_coupon_id"
    cur.execute(sql, *params)
    return rows_to_dicts(cur)


def get_member_coupon(
    cur,
    member_coupon_id: int,
    *,
    for_update: bool = False,
) -> dict[str, Any] | None:
    """按代理键取一张会员券（含券规则）。"""
    lock = " WITH (UPDLOCK, ROWLOCK)" if for_update else ""
    sql = _COUPON_SELECT.format(lock=lock)
    sql += " WHERE mc.member_coupon_id = ?"
    cur.execute(sql, member_coupon_id)
    return fetch_one(cur)


def list_usable_coupons(
    cur,
    member_id: str,
    *,
    subtotal: Decimal | int | float | str,
    today: date | None = None,
) -> list[dict[str, Any]]:
    """列出当前可用于某金额的券：未使用、在有效期内、门槛已满足。"""
    day = today or date.today()
    sql = _COUPON_SELECT.format(lock="") + """
        WHERE mc.member_id = ?
          AND mc.coupon_status = 'UNUSED'
          AND mc.used_order_id IS NULL
          AND r.valid_from <= ?
          AND r.valid_to >= ?
          AND r.threshold_amount <= ?
        ORDER BY r.threshold_amount DESC, mc.member_coupon_id
    """
    cur.execute(sql, member_id, day, day, _dec(subtotal))
    return rows_to_dicts(cur)


def lock_coupon(cur, member_coupon_id: int, member_id: str, order_id: str) -> int:
    """下单锁定券：UNUSED → LOCKED，并写入 ``used_order_id``。

    v1.0 约束要求非 UNUSED 状态必须有 ``used_order_id``，故锁定与订单号同时写入。
    调用前订单行必须已存在（``used_order_id`` 有外码）。
    """
    cur.execute(
        """
        UPDATE dbo.mkt_member_coupon
        SET coupon_status = 'LOCKED', used_order_id = ?
        WHERE member_coupon_id = ? AND member_id = ?
          AND coupon_status = 'UNUSED' AND used_order_id IS NULL
        """,
        order_id,
        member_coupon_id,
        member_id,
    )
    return cur.rowcount


def use_coupon(cur, member_coupon_id: int, member_id: str, order_id: str) -> int:
    """支付成功核销券：UNUSED/LOCKED → USED。"""
    cur.execute(
        """
        UPDATE dbo.mkt_member_coupon
        SET coupon_status = 'USED', used_order_id = ?
        WHERE member_coupon_id = ? AND member_id = ?
          AND (
                (coupon_status = 'UNUSED' AND used_order_id IS NULL)
             OR (coupon_status = 'LOCKED' AND used_order_id = ?)
          )
        """,
        order_id,
        member_coupon_id,
        member_id,
        order_id,
    )
    return cur.rowcount


def return_coupon(cur, member_coupon_id: int, member_id: str, order_id: str) -> int:
    """取消/整单退款退回券：``LOCKED``/``USED`` → **``UNUSED``**（清空 ``used_order_id``）。

    口径来自 ``docs/01 §4.4``："整单退款时券**退回为未使用**，而非作废"。
    此前的实现退到 ``RETURNED``，而可用性判定（``_apply_coupon``/``lock_coupon``/
    ``list_usable_coupons``）只认 ``UNUSED``，等于把券退成了废券（2026-10-28 交叉复核 P1-1）。

    约束相容：``CK_mkt_member_coupon_used`` 要求 ``UNUSED`` 时 ``used_order_id IS NULL``，
    因此必须同时清空该列；清空后也不参与 ``used_order_id`` 的筛选唯一索引。
    代价：券与退款单的关联随之清空（退款单上的 ``coupon_discount`` 快照仍在），
    需要逐单审计券使用史时应由 v2.0 的券使用流水表承担。
    """
    cur.execute(
        """
        UPDATE dbo.mkt_member_coupon
        SET coupon_status = 'UNUSED', used_order_id = NULL
        WHERE member_coupon_id = ? AND member_id = ?
          AND coupon_status IN ('LOCKED', 'USED')
          AND used_order_id = ?
        """,
        member_coupon_id,
        member_id,
        order_id,
    )
    return cur.rowcount


def insert_point_log(
    cur,
    *,
    member_id: str,
    point_type: str,
    points: int,
    order_id: str | None = None,
    created_at: datetime | None = None,
) -> int:
    """写一条积分流水，返回 ``point_log_id``。

    v1.0 约束：``EARN_RECHARGE`` 必须无订单，其余类型必须有订单；
    ``points`` 存正数绝对值，方向由 ``point_type`` 表达。
    """
    if point_type not in {"EARN_SALE", "EARN_RECHARGE", "REVERSAL"}:
        raise AppError(ErrCode.PARAM_INVALID, detail=f"未知积分类型：{point_type!r}")
    if int(points) <= 0:
        raise AppError(ErrCode.PARAM_INVALID, detail="积分流水数值必须大于 0")
    if point_type == "EARN_RECHARGE" and order_id is not None:
        raise AppError(ErrCode.PARAM_INVALID, detail="充值积分不能关联订单")
    if point_type != "EARN_RECHARGE" and order_id is None:
        raise AppError(ErrCode.PARAM_INVALID, detail=f"{point_type} 积分必须关联订单")
    cur.execute(
        """
        INSERT INTO dbo.member_point_log
            (member_id, point_type, points, order_id, created_at)
        OUTPUT INSERTED.point_log_id
        VALUES (?, ?, ?, ?, ?)
        """,
        member_id,
        point_type,
        int(points),
        order_id,
        created_at or datetime.now(),
    )
    return int(fetch_scalar(cur))


def update_member_points(cur, member_id: str, delta: int) -> int:
    """按增量更新会员积分快照；条件保证不透支。返回命中行数。"""
    cur.execute(
        """
        UPDATE dbo.member_member
        SET points = points + ?
        WHERE member_id = ? AND points + ? >= 0
        """,
        int(delta),
        member_id,
        int(delta),
    )
    return cur.rowcount


def insert_balance_log(
    cur,
    *,
    member_id: str,
    balance_type: str,
    amount: Decimal | int | float | str,
    order_id: str | None = None,
    external_ref: str | None = None,
    created_at: datetime | None = None,
) -> int:
    """写一条储值流水，返回 ``balance_log_id``。

    v1.0 约束：``RECHARGE`` 必须无订单，``SPEND/REFUND`` 必须有订单；
    ``amount`` 存正数绝对值，方向由 ``balance_type`` 表达。
    """
    if balance_type not in {"RECHARGE", "SPEND", "REFUND"}:
        raise AppError(ErrCode.PARAM_INVALID, detail=f"未知储值类型：{balance_type!r}")
    if _dec(amount) <= 0:
        raise AppError(ErrCode.PARAM_INVALID, detail="储值流水金额必须大于 0")
    if balance_type == "RECHARGE" and order_id is not None:
        raise AppError(ErrCode.PARAM_INVALID, detail="充值流水不能关联订单")
    if balance_type != "RECHARGE" and order_id is None:
        raise AppError(ErrCode.PARAM_INVALID, detail=f"{balance_type} 流水必须关联订单")
    cur.execute(
        """
        INSERT INTO dbo.member_balance_log
            (member_id, balance_type, amount, order_id, external_ref, created_at)
        OUTPUT INSERTED.balance_log_id
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        member_id,
        balance_type,
        _dec(amount),
        order_id,
        external_ref,
        created_at or datetime.now(),
    )
    return int(fetch_scalar(cur))


def update_member_balance(
    cur,
    member_id: str,
    delta: Decimal | int | float | str,
) -> int:
    """按增量更新会员余额快照；条件保证不透支。返回命中行数。"""
    change = _dec(delta)
    cur.execute(
        """
        UPDATE dbo.member_member
        SET balance = balance + ?
        WHERE member_id = ? AND balance + ? >= 0
        """,
        change,
        member_id,
        change,
    )
    return cur.rowcount

def add_member_points(
    cur,
    *,
    member_id: str,
    delta: int,
    point_type: str,
    order_id: str | None = None,
    created_at: datetime | None = None,
) -> dict[str, Any]:
    """积分快照 + 流水成对写入（同一事务），返回更新后的会员行。

    快照更新失败（会员不存在或会扣成负数）时抛 E4001。
    """
    if int(delta) == 0:
        raise AppError(ErrCode.PARAM_INVALID, detail="积分变动量不能为 0")
    if update_member_points(cur, member_id, delta) != 1:
        raise AppError(ErrCode.BUSINESS_RULE, detail="会员积分不足或会员不存在")
    insert_point_log(
        cur,
        member_id=member_id,
        point_type=point_type,
        points=abs(int(delta)),
        order_id=order_id,
        created_at=created_at,
    )
    member = get_member(cur, member_id)
    if member is None:
        raise AppError(ErrCode.INTERNAL, detail="会员积分更新后读取失败")
    return member


def add_member_balance(
    cur,
    *,
    member_id: str,
    delta: Decimal | int | float | str,
    balance_type: str,
    order_id: str | None = None,
    external_ref: str | None = None,
    created_at: datetime | None = None,
) -> dict[str, Any]:
    """余额快照 + 流水成对写入（同一事务），返回更新后的会员行。

    快照更新失败（会员不存在或会扣成负数）时抛 E4001。
    """
    change = _dec(delta)
    if change == 0:
        raise AppError(ErrCode.PARAM_INVALID, detail="余额变动量不能为 0")
    if update_member_balance(cur, member_id, change) != 1:
        raise AppError(ErrCode.BUSINESS_RULE, detail="会员余额不足或会员不存在")
    insert_balance_log(
        cur,
        member_id=member_id,
        balance_type=balance_type,
        amount=abs(change),
        order_id=order_id,
        external_ref=external_ref,
        created_at=created_at,
    )
    member = get_member(cur, member_id)
    if member is None:
        raise AppError(ErrCode.INTERNAL, detail="会员余额更新后读取失败")
    return member


def get_coupon_for_order(cur, order_id: str) -> dict[str, Any] | None:
    """取某订单核销/锁定的会员券；没有则返回 None。

    用于取消/退款时把券退回（``LOCKED``/``USED`` → ``UNUSED``，见 ``return_coupon``）。
    ``used_order_id`` 上有筛选唯一索引，每单最多一张券，故最多命中一行。
    注意：券一旦退回，``used_order_id`` 会被清空，本函数便不再命中它。
    """
    sql = _COUPON_SELECT.format(lock="") + " WHERE mc.used_order_id = ?"
    cur.execute(sql, order_id)
    return fetch_one(cur)


def sum_points_for_order(cur, order_id: str) -> int:
    """该订单已记的积分净额（EARN_SALE 为正、REVERSAL 为负）。

    退款冲正时用它决定需要反向多少分；未支付/未计分的订单返回 0。
    """
    cur.execute(
        """
        SELECT ISNULL(SUM(CASE point_type
                              WHEN 'EARN_SALE' THEN points
                              WHEN 'REVERSAL'  THEN -points
                              ELSE 0
                          END), 0)
        FROM dbo.member_point_log
        WHERE order_id = ?
        """,
        order_id,
    )
    return int(fetch_scalar(cur, 0))


# ---------------------------------------------------------------------------
# 券规则维护与发放（F02）、充值幂等（F03）
# ---------------------------------------------------------------------------
def list_coupon_rules(
    cur,
    *,
    q: str | None = None,
    limit: int | None = 100,
    offset: int | None = 0,
) -> list[dict[str, Any]]:
    """券规则列表，可按名称模糊搜索，分页返回。"""
    where: list[str] = []
    params: list[Any] = []
    if q:
        where.append("coupon_name LIKE ?")
        params.append(f"%{q}%")

    sql = """
        SELECT coupon_rule_id, coupon_name, coupon_type, threshold_amount,
               discount_amount, valid_from, valid_to
        FROM dbo.mkt_coupon_rule
    """
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY coupon_rule_id OFFSET ? ROWS FETCH NEXT ? ROWS ONLY"
    params.extend([normalise_offset(offset), normalise_limit(limit)])
    cur.execute(sql, *params)
    return rows_to_dicts(cur)


def next_coupon_rule_id(cur) -> str:
    """生成下一个券规则主码：``CP`` + 6 位序号。"""
    cur.execute(
        "SELECT ISNULL(MAX(TRY_CAST(SUBSTRING(coupon_rule_id, 3, 6) AS int)), 0) + 1 "
        "FROM dbo.mkt_coupon_rule WITH (UPDLOCK, HOLDLOCK)"
    )
    number = int(fetch_scalar(cur, 1))
    if number > 999_999:
        raise AppError(ErrCode.BUSINESS_RULE, detail="券规则主码序号已超过 6 位")
    return f"CP{number:06d}"


def create_coupon_rule(
    cur,
    *,
    coupon_name: str,
    threshold_amount: Decimal | int | float | str,
    discount_amount: Decimal | int | float | str,
    valid_from,
    valid_to,
    coupon_type: str = "FULL_REDUCTION",
    coupon_rule_id: str | None = None,
) -> dict[str, Any]:
    """新增券规则；未传 ``coupon_rule_id`` 时自动取下一个主码。"""
    coupon_rule_id = coupon_rule_id or next_coupon_rule_id(cur)
    cur.execute(
        """
        INSERT INTO dbo.mkt_coupon_rule
            (coupon_rule_id, coupon_name, coupon_type, threshold_amount,
             discount_amount, valid_from, valid_to)
        OUTPUT INSERTED.coupon_rule_id, INSERTED.coupon_name, INSERTED.coupon_type,
               INSERTED.threshold_amount, INSERTED.discount_amount,
               INSERTED.valid_from, INSERTED.valid_to
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        coupon_rule_id,
        coupon_name,
        coupon_type,
        _dec(threshold_amount),
        _dec(discount_amount),
        valid_from,
        valid_to,
    )
    created = fetch_one(cur)
    if created is None:
        raise AppError(ErrCode.INTERNAL, detail="券规则插入后未返回行")
    return created


def update_coupon_rule(cur, coupon_rule_id: str, **changes: Any) -> bool:
    """按主码更新券规则的可写字段，返回是否命中一行。

    白名单：``coupon_name`` / ``threshold_amount`` / ``discount_amount`` /
    ``valid_from`` / ``valid_to``。
    """
    allowed = ("coupon_name", "threshold_amount", "discount_amount", "valid_from", "valid_to")
    fields: list[str] = []
    params: list[Any] = []
    for key in allowed:
        if key not in changes or changes[key] is None:
            continue
        fields.append(f"{key} = ?")
        value = changes[key]
        params.append(_dec(value) if key in ("threshold_amount", "discount_amount") else value)

    if not fields:
        return False
    params.append(coupon_rule_id)
    cur.execute(
        f"UPDATE dbo.mkt_coupon_rule SET {', '.join(fields)} WHERE coupon_rule_id = ?",
        *params,
    )
    return cur.rowcount == 1


def issue_coupon(
    cur,
    *,
    coupon_rule_id: str,
    member_id: str,
    issued_at: datetime | None = None,
) -> dict[str, Any]:
    """给会员发放一张券（状态 UNUSED）。

    ``mkt_member_coupon`` 上有 v2.5 审计触发器，不能再用 ``INSERT ... OUTPUT``
    （不带 INTO 会被 334 拒绝），改走 ``SCOPE_IDENTITY()`` 后读回。
    """
    cur.execute(
        """
        INSERT INTO dbo.mkt_member_coupon
            (coupon_rule_id, member_id, coupon_status, used_order_id, issued_at)
        VALUES (?, ?, 'UNUSED', NULL, ?)
        """,
        coupon_rule_id,
        member_id,
        issued_at or datetime.now(),
    )
    # 触发器表不能用 OUTPUT；UNUSED 不发审计事件，@@IDENTITY 即刚插入的 member_coupon_id。
    cur.execute("SELECT @@IDENTITY")
    new_id = int(fetch_scalar(cur))
    issued = get_member_coupon(cur, new_id)
    if issued is None:
        raise AppError(ErrCode.INTERNAL, detail="发券后未返回行")
    return issued


def find_balance_by_external_ref(cur, external_ref: str) -> dict[str, Any] | None:
    """按外部参考号查储值流水，用于充值幂等。"""
    cur.execute(
        """
        SELECT balance_log_id, member_id, balance_type, amount, order_id,
               external_ref, created_at
        FROM dbo.member_balance_log
        WHERE external_ref = ?
        """,
        external_ref,
    )
    return fetch_one(cur)
