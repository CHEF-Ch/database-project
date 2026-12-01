"""Current customer's account, with identity supplied only by the session route."""
from app.dao import member
from app.dao.connection import db_cursor
from app.errors import AppError, ErrCode
from app.services._decimal import decimal_input
from app.services.permissions import current_role


def get_account(member_id, *, points_offset=0, balance_offset=0):
    if current_role() != "customer":
        raise AppError(ErrCode.FORBIDDEN)
    if not member_id:
        raise AppError(ErrCode.BUSINESS_RULE, "当前账号未绑定会员，请联系店员。")
    with db_cursor("customer") as cur:
        account = member.get_member(cur, member_id)
        if account is None:
            raise AppError(ErrCode.NOT_FOUND)
        points = member.list_account_logs(cur, member_id, kind="points", offset=points_offset)
        balance = member.list_account_logs(cur, member_id, kind="balance", offset=balance_offset)
    return account, points, balance


def recharge(member_id, amount, *, external_ref=None):
    """员工为会员充值：加余额 + 写 RECHARGE 流水 + 按充值额计积分（EARN_RECHARGE）。

    口径（docs/01 §73-78 / §4.1）：充值时按充值金额「每满 1 元记 1 分」；余额消费时不再计分。
    幂等：同一 ``external_ref`` 只入账一次；余额与积分在同一事务原子更新。
    """
    member_id = (member_id or "").strip()
    if not member_id:
        raise AppError(ErrCode.PARAM_INVALID, detail="缺少会员编号")
    amount = decimal_input(amount, label="充值金额")
    if amount <= 0:
        raise AppError(ErrCode.PARAM_INVALID, detail="充值金额必须大于 0")
    ref = (external_ref or "").strip() or None

    with db_cursor("app", commit=True) as cur:
        if member.get_member(cur, member_id, for_update=True) is None:
            raise AppError(ErrCode.NOT_FOUND, detail=f"会员不存在：{member_id}")
        if ref and member.find_balance_by_external_ref(cur, ref) is not None:
            raise AppError(ErrCode.BUSINESS_RULE, "该充值流水号已处理，不能重复充值。")
        member.add_member_balance(
            cur, member_id=member_id, delta=amount, balance_type="RECHARGE", external_ref=ref
        )
        earned = int(amount)
        if earned > 0:
            member.add_member_points(
                cur, member_id=member_id, delta=earned, point_type="EARN_RECHARGE"
            )
        return member.get_member(cur, member_id)
