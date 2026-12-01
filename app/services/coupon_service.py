"""券业务：券规则维护、发券、顾客持券查询（F02）。

权限口径：
  · 规则维护与发券 = 店长（路由层 ``coupon.write``，数据库写走 role_app）；
  · 顾客持券查询 = 顾客本人（路由层 ``coupon.read_own``，``member_id`` 仅取 session）。
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from app.dao import member as _member
from app.dao.connection import db_cursor
from app.errors import AppError, ErrCode
from app.services._decimal import decimal_input


def _money(value) -> Decimal:
    return decimal_input(value, label="金额")


def _date(value, *, label: str):
    """``YYYY-MM-DD`` → date；非法/空报 400。"""
    text = (value or "").strip()
    if not text:
        raise AppError(ErrCode.PARAM_INVALID, detail=f"{label}不能为空")
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise AppError(ErrCode.PARAM_INVALID, detail=f"{label}格式应为 YYYY-MM-DD") from None


def _name(value) -> str:
    text = (value or "").strip()
    if not text:
        raise AppError(ErrCode.PARAM_INVALID, detail="券名不能为空")
    if len(text) > 100:
        raise AppError(ErrCode.PARAM_INVALID, detail="券名过长")
    return text


def list_coupon_rules(*, q: str | None = None, limit: int = 100, offset: int = 0):
    with db_cursor("manager") as cur:
        return _member.list_coupon_rules(cur, q=q, limit=limit, offset=offset)


def get_coupon_rule(coupon_rule_id: str):
    with db_cursor("manager") as cur:
        rule = _member.get_coupon_rule(cur, coupon_rule_id)
    if rule is None:
        raise AppError(ErrCode.NOT_FOUND)
    return rule


def create_coupon_rule(*, coupon_name, threshold_amount, discount_amount, valid_from, valid_to):
    name = _name(coupon_name)
    threshold = _money(threshold_amount)
    discount = _money(discount_amount)
    valid_from_d = _date(valid_from, label="生效日期")
    valid_to_d = _date(valid_to, label="失效日期")
    if threshold <= 0:
        raise AppError(ErrCode.PARAM_INVALID, detail="门槛金额必须大于 0")
    if discount <= 0 or discount > threshold:
        raise AppError(ErrCode.PARAM_INVALID, detail="优惠额必须大于 0 且不超过门槛")
    if valid_to_d < valid_from_d:
        raise AppError(ErrCode.PARAM_INVALID, detail="失效日期不能早于生效日期")

    with db_cursor("app", commit=True) as cur:
        return _member.create_coupon_rule(
            cur,
            coupon_name=name,
            threshold_amount=threshold,
            discount_amount=discount,
            valid_from=valid_from_d,
            valid_to=valid_to_d,
        )


def update_coupon_rule(coupon_rule_id: str, **changes):
    if "coupon_name" in changes and changes["coupon_name"] is not None:
        changes["coupon_name"] = _name(changes["coupon_name"])
    if "threshold_amount" in changes and changes["threshold_amount"] is not None:
        changes["threshold_amount"] = _money(changes["threshold_amount"])
    if "discount_amount" in changes and changes["discount_amount"] is not None:
        changes["discount_amount"] = _money(changes["discount_amount"])
    if "valid_from" in changes and changes["valid_from"] is not None:
        changes["valid_from"] = _date(changes["valid_from"], label="生效日期")
    if "valid_to" in changes and changes["valid_to"] is not None:
        changes["valid_to"] = _date(changes["valid_to"], label="失效日期")

    with db_cursor("app", commit=True) as cur:
        existing = _member.get_coupon_rule(cur, coupon_rule_id)
        if existing is None:
            raise AppError(ErrCode.NOT_FOUND)
        threshold = changes.get("threshold_amount", existing["threshold_amount"])
        discount = changes.get("discount_amount", existing["discount_amount"])
        valid_from = changes.get("valid_from", existing["valid_from"])
        valid_to = changes.get("valid_to", existing["valid_to"])
        if discount is not None and threshold is not None and discount > threshold:
            raise AppError(ErrCode.PARAM_INVALID, detail="优惠额不能超过门槛")
        if valid_from is not None and valid_to is not None and valid_to < valid_from:
            raise AppError(ErrCode.PARAM_INVALID, detail="失效日期不能早于生效日期")
        if not _member.update_coupon_rule(cur, coupon_rule_id, **changes):
            raise AppError(ErrCode.NOT_FOUND)
        return _member.get_coupon_rule(cur, coupon_rule_id)


def issue_coupon(*, coupon_rule_id: str, member_id: str):
    coupon_rule_id = (coupon_rule_id or "").strip()
    member_id = (member_id or "").strip()
    if not coupon_rule_id:
        raise AppError(ErrCode.PARAM_INVALID, detail="缺少券规则编号")
    if not member_id:
        raise AppError(ErrCode.PARAM_INVALID, detail="缺少会员编号")

    with db_cursor("app", commit=True) as cur:
        if _member.get_coupon_rule(cur, coupon_rule_id) is None:
            raise AppError(ErrCode.NOT_FOUND, detail=f"券规则不存在：{coupon_rule_id}")
        if _member.get_member(cur, member_id) is None:
            raise AppError(ErrCode.NOT_FOUND, detail=f"会员不存在：{member_id}")
        return _member.issue_coupon(cur, coupon_rule_id=coupon_rule_id, member_id=member_id)


def list_my_coupons(*, member_id: str | None, status: str | None = None):
    """顾客本人的持券列表；``member_id`` 必须来自 session，不得透传请求参数。"""
    if not member_id:
        return []
    with db_cursor("customer") as cur:
        return _member.list_member_coupons(cur, member_id, status=status)
