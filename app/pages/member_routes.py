"""会员页面/接口（F03）：员工为会员充值。"""
from __future__ import annotations

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from app.errors import AppError, ErrCode
from app.services import member_service
from app.services.permissions import PERMISSIONS, current_role, role_required

bp = Blueprint("member", __name__, url_prefix="/members")

_FORM_LOCAL_ERRORS = frozenset(
    {ErrCode.PARAM_INVALID, ErrCode.BUSINESS_RULE, ErrCode.DB_CONSTRAINT, ErrCode.NOT_FOUND}
)


def _perms() -> set[str]:
    return PERMISSIONS.get(current_role() or "", set())


@bp.get("/recharge")
@role_required("recharge")
def recharge_form():
    return render_template("members/recharge.html", perms=_perms())


@bp.post("/recharge")
@role_required("recharge")
def recharge():
    try:
        member = member_service.recharge(
            member_id=request.form.get("member_id"),
            amount=request.form.get("amount"),
            external_ref=request.form.get("external_ref"),
        )
    except AppError as err:
        if err.code not in _FORM_LOCAL_ERRORS:
            raise
        current_app.logger.warning(
            "rid=%s form-error code=%s path=%s detail=%s",
            getattr(g, "request_id", "-"), err.code, request.path, err.detail or "-",
        )
        return (
            render_template("members/recharge.html", form=request.form, error=err, perms=_perms()),
            err.status,
        )
    flash(f"充值成功：会员 {member['member_id']} 余额 {member['balance']} 元", "success")
    return redirect(url_for("member.recharge_form"))
