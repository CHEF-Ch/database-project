"""券页面/接口（F02）：店长维护券规则与发券；顾客查自己的券。"""
from __future__ import annotations

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for

from app.errors import AppError, ErrCode
from app.pages._paging import page_url, parse_paging
from app.services import coupon_service
from app.services.permissions import PERMISSIONS, current_role, role_required

bp = Blueprint("coupon", __name__, url_prefix="/coupons")

PAGE_SIZE = 20
_FORM_LOCAL_ERRORS = frozenset(
    {ErrCode.PARAM_INVALID, ErrCode.BUSINESS_RULE, ErrCode.DB_CONSTRAINT, ErrCode.NOT_FOUND}
)


def _perms() -> set[str]:
    return PERMISSIONS.get(current_role() or "", set())


@bp.get("/")
@role_required("coupon.write")
def list_rules():
    q = request.args.get("q") or None
    limit, offset = parse_paging(PAGE_SIZE)
    rows = coupon_service.list_coupon_rules(q=q, limit=limit + 1, offset=offset)
    has_next = len(rows) > limit
    return render_template(
        "coupons/list.html",
        rules=rows[:limit],
        q=q or "",
        has_next=has_next,
        limit=limit,
        offset=offset,
        prev_url=page_url("coupon.list_rules", offset=max(0, offset - limit)) if offset else None,
        next_url=page_url("coupon.list_rules", offset=offset + limit) if has_next else None,
        perms=_perms(),
    )


@bp.get("/new")
@role_required("coupon.write")
def new_rule():
    return render_template("coupons/form.html", rule=None, perms=_perms())


@bp.post("/")
@role_required("coupon.write")
def create_rule():
    try:
        created = coupon_service.create_coupon_rule(
            coupon_name=request.form.get("coupon_name"),
            threshold_amount=request.form.get("threshold_amount"),
            discount_amount=request.form.get("discount_amount"),
            valid_from=request.form.get("valid_from"),
            valid_to=request.form.get("valid_to"),
        )
    except AppError as err:
        if err.code not in _FORM_LOCAL_ERRORS:
            raise
        current_app.logger.warning(
            "rid=%s form-error code=%s path=%s detail=%s",
            getattr(g, "request_id", "-"), err.code, request.path, err.detail or "-",
        )
        return (
            render_template("coupons/form.html", rule=None, form=request.form, error=err, perms=_perms()),
            err.status,
        )
    flash(f"券规则已保存：{created['coupon_rule_id']}（{created['coupon_name']}）", "success")
    return redirect(url_for("coupon.list_rules"))


@bp.get("/<coupon_rule_id>/edit")
@role_required("coupon.write")
def edit_rule(coupon_rule_id):
    rule = coupon_service.get_coupon_rule(coupon_rule_id)
    return render_template("coupons/form.html", rule=rule, perms=_perms())


@bp.post("/<coupon_rule_id>/edit")
@role_required("coupon.write")
def update_rule(coupon_rule_id):
    changes = {
        field: request.form.get(field)
        for field in ("coupon_name", "threshold_amount", "discount_amount", "valid_from", "valid_to")
        if (request.form.get(field) or "") != ""
    }
    try:
        updated = coupon_service.update_coupon_rule(coupon_rule_id, **changes)
    except AppError as err:
        if err.code not in _FORM_LOCAL_ERRORS:
            raise
        current_app.logger.warning(
            "rid=%s form-error code=%s path=%s detail=%s",
            getattr(g, "request_id", "-"), err.code, request.path, err.detail or "-",
        )
        rule = coupon_service.get_coupon_rule(coupon_rule_id)
        return (
            render_template("coupons/form.html", rule=rule, form=request.form, error=err, perms=_perms()),
            err.status,
        )
    flash("券规则已更新。", "success")
    return redirect(url_for("coupon.list_rules"))


@bp.get("/issue")
@role_required("coupon.write")
def issue():
    return render_template("coupons/issue.html", perms=_perms())


@bp.post("/issue")
@role_required("coupon.write")
def do_issue():
    try:
        issued = coupon_service.issue_coupon(
            coupon_rule_id=request.form.get("coupon_rule_id"),
            member_id=request.form.get("member_id"),
        )
    except AppError as err:
        if err.code not in _FORM_LOCAL_ERRORS:
            raise
        current_app.logger.warning(
            "rid=%s form-error code=%s path=%s detail=%s",
            getattr(g, "request_id", "-"), err.code, request.path, err.detail or "-",
        )
        return render_template("coupons/issue.html", form=request.form, error=err, perms=_perms()), err.status
    flash(f"已发券：{issued['coupon_rule_id']} → 会员 {issued['member_id']}", "success")
    return redirect(url_for("coupon.issue"))


@bp.get("/mine")
@role_required("coupon.read_own")
def my_coupons():
    coupons = coupon_service.list_my_coupons(member_id=session.get("member_id"))
    return render_template("coupons/mine.html", coupons=coupons, perms=_perms())
