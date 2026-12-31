"""库存域业务层：库存查询、调整（GAIN/SHORT 流水）、补货创建与验收。

事务边界：
  · v2 的库存调整使用应用写账户调用存储过程，过程负责库存和流水。
  · v1 的库存调整与各版本的补货验收使用库存账户，DAO 在调用方事务内写入。
"""
from __future__ import annotations

import logging
import re
from datetime import date
from decimal import Decimal

from app.dao import inventory as _inv
from app.dao.connection import db_cursor, schema_version
from app.services._decimal import decimal_input
from app.errors import AppError, ErrCode
from app.services.permissions import current_role

SUPPLIER_MAX = 100
logger = logging.getLogger(__name__)


def _dec(value) -> Decimal:
    return decimal_input(value, label="数量")


def _non_zero_delta(value) -> Decimal:
    delta = _dec(value)
    if delta == 0:
        raise AppError(ErrCode.PARAM_INVALID, "调整数量不能为 0。")
    return delta


def _require_employee(employee_id) -> str:
    """写库存流水/补货单必须有经办员工；缺失说明账号未绑定员工，属配置问题。"""
    eid = (employee_id or "").strip()
    if not eid:
        raise AppError(ErrCode.INTERNAL, detail="当前账号未绑定员工编号（employee_id 缺失）")
    return eid


# ---- 读 ----
def list_materials(
    q: str | None = None,
    low_stock: bool = False,
    limit: int | None = None,
    offset: int | None = None,
) -> list[dict]:
    """原料列表（名称搜索 + 低库存过滤 + 分页）。"""
    with db_cursor(current_role()) as cur:
        return _inv.list_materials(cur, q=q, low_stock=low_stock, limit=limit, offset=offset)


def get_material(material_id: str) -> dict | None:
    """取单个原料；不存在返回 None。"""
    with db_cursor(current_role()) as cur:
        return _inv.get_material(cur, material_id)


def list_stock_logs(
    material_id: str | None = None,
    order_id: str | None = None,
    limit: int | None = None,
    offset: int | None = None,
) -> list[dict]:
    """库存流水列表（按原料/订单过滤，时间倒序）。"""
    with db_cursor(current_role()) as cur:
        return _inv.list_stock_logs(
            cur, material_id=material_id, order_id=order_id, limit=limit, offset=offset
        )


def list_restocks(limit: int | None = None, offset: int | None = None) -> list[dict]:
    """补货单列表（含明细，供验收页展示）。"""
    with db_cursor(current_role()) as cur:
        receipts = schema_version(cur) in {"2.7", "3.0"}
        rows = _inv.list_restocks(cur, limit=limit, offset=offset, receipts=receipts)
        for r in rows:
            r["items"] = _inv.list_restock_items(cur, r["restock_id"], receipts=receipts)
        return rows


# ---- 写（stock）----
def adjust_stock(material_id: str, delta, employee_id: str, log_type: str | None = None) -> dict:
    """调整库存并写 GAIN/SHORT 流水（同一事务）。

    ``log_type`` 缺省由 DAO 按正负推导（正→GAIN、负→SHORT）；报损可显式传 "LOSS"
    （此时 delta 必须为负，由 DAO 校验）。减少导致 ``stock_qty`` 为负或低于
    ``reserved_qty`` 时返回 409 E4001。
    """
    material_id = (material_id or "").strip()
    if len(material_id) != 8 or not material_id.isascii():
        raise AppError(ErrCode.PARAM_INVALID, "原料编号必须为 8 个 ASCII 字符。")
    change = _non_zero_delta(delta)
    eid = _require_employee(employee_id)

    with db_cursor("stock", commit=True) as cur:
        if schema_version(cur) == "1.0":
            if _inv.get_material(cur, material_id) is None:
                raise AppError(ErrCode.NOT_FOUND)
            result = _inv.adjust_stock_with_log(
                cur, material_id=material_id, delta=change, employee_id=eid, log_type=log_type,
            )
            if result is None:
                raise AppError(ErrCode.BUSINESS_RULE, "调整后库存不足（低于预占量或为负）。")
            return result

    with db_cursor("app", commit=True) as cur:
        # 在过程调用前给出可预期的业务错误，避免 THROW 中止调用方的外层事务。
        material = _inv.get_material(cur, material_id, for_update=True)
        if material is None:
            raise AppError(ErrCode.NOT_FOUND)
        if material["available_qty"] + change < 0:
            raise AppError(ErrCode.BUSINESS_RULE, "调整后库存不足（低于预占量或为负）。")
        return _inv.adjust_stock_v2(
            cur, material_id=material_id, delta=change, employee_id=eid, log_type=log_type,
        )


def _restock_lines(items, *, receiving=False) -> dict[str, Decimal]:
    lines = {}
    seen = set()
    for mid, raw in items:
        mid = (mid or "").strip().upper()
        if not re.fullmatch(r"M[0-9]{7}", mid) or mid in seen:
            raise AppError(ErrCode.PARAM_INVALID, "原料编号无效或同一原料重复填写。")
        seen.add(mid)
        if receiving and not str(raw).strip():
            continue
        qty = _dec(raw)
        if Decimal(str(raw)) != qty:
            raise AppError(ErrCode.PARAM_INVALID, "数量最多保留两位小数。")
        if receiving and qty == 0:
            continue
        if qty <= 0:
            raise AppError(ErrCode.PARAM_INVALID, "数量必须大于 0。")
        lines[mid] = qty
    if not lines:
        raise AppError(ErrCode.PARAM_INVALID, "请至少填写一项正数数量。")
    return lines


def create_restock(supplier_name: str, employee_id: str, items) -> dict:
    """创建补货单（单头 PENDING + 明细），不写库存流水。

    ``items`` 为 ``(material_id, qty)`` 序列；数量必须为正。
    """
    supplier_name = (supplier_name or "").strip()
    if not supplier_name:
        raise AppError(ErrCode.PARAM_INVALID, "供应商名称不能为空。")
    if len(supplier_name) > SUPPLIER_MAX:
        raise AppError(ErrCode.PARAM_INVALID, "供应商名称过长。")
    eid = _require_employee(employee_id)

    cleaned_items = _restock_lines(items)

    with db_cursor("stock", commit=True) as cur:
        return _inv.create_restock(
            cur,
            supplier_name=supplier_name,
            employee_id=eid,
            items=cleaned_items.items(),
        )


def receive_restock(restock_id: str, employee_id: str, *, items=None, receipt_no=None) -> dict:
    """实收数为本批增量。旧版空表单仅能对未收货单执行首次整单验收。"""
    restock_id = (restock_id or "").strip()
    if not re.fullmatch(r"R[0-9]{7}", restock_id):
        raise AppError(ErrCode.PARAM_INVALID, "补货单编号无效。")
    eid = _require_employee(employee_id)
    quantities = None
    if items is not None or receipt_no is not None:
        if not re.fullmatch(r"[0-9]{1,9}", str(receipt_no)):
            raise AppError(ErrCode.PARAM_INVALID, "请刷新补货单后重新验收。")
        quantities = _restock_lines(items or [], receiving=True)

    try:
        with db_cursor("stock", commit=True) as cur:
            if _inv.get_restock(cur, restock_id) is None:
                raise AppError(ErrCode.NOT_FOUND)
            version = schema_version(cur)
            if quantities is not None and version not in {"2.7", "3.0"}:
                raise AppError(ErrCode.BUSINESS_RULE, "分批验收需要 v2.7 及以上。")
            if version not in {"1.0", "2.0", "2.1", "2.2", "2.3"}:
                result = _inv.receive_restock_transaction(
                    cur, restock_id, eid, receipts=version in {"2.7", "3.0"},
                    quantities=quantities, receipt_no=int(receipt_no or 0),
                )
            else:
                result = _inv.receive_restock(cur, restock_id, employee_id=eid)
            if result is None:
                raise AppError(ErrCode.BUSINESS_RULE, "补货单已变更，请刷新并核对已收数量。")
            return result
    except AppError as err:
        _record_failure_after_rollback_for_restock(restock_id, err)
        raise


def cancel_restock(restock_id: str) -> None:
    if current_role() != "stock":
        raise AppError(ErrCode.FORBIDDEN)
    if not re.fullmatch(r"R[0-9]{7}", restock_id):
        raise AppError(ErrCode.PARAM_INVALID, "补货单编号无效。")
    with db_cursor("stock", commit=True) as cur:
        if schema_version(cur) not in {"2.7", "3.0"}:
            raise AppError(ErrCode.BUSINESS_RULE, "取消补货单需要 v2.7 及以上。")
        if _inv.get_restock(cur, restock_id) is None:
            raise AppError(ErrCode.NOT_FOUND)
        if not _inv.cancel_restock(cur, restock_id):
            raise AppError(ErrCode.BUSINESS_RULE, "只能取消尚未收货的待验收单。")


# ---- v3.0：预测驱动的补货 ----
def latest_prediction() -> dict | None:
    with db_cursor(current_role()) as cur:
        return _inv.latest_prediction(cur)


def latest_restock_feedback(limit: int = 10) -> list[dict]:
    with db_cursor(current_role()) as cur:
        return _inv.latest_restock_feedback(cur, limit=limit)


def create_prediction_restock(supplier_name: str, employee_id: str, target_date=None) -> dict:
    """按最新有效预测生成补货单；计划量全部来自建议表，不接受页面数量。"""
    supplier_name = (supplier_name or "").strip()
    if not supplier_name:
        raise AppError(ErrCode.PARAM_INVALID, "供应商名称不能为空。")
    if len(supplier_name) > SUPPLIER_MAX:
        raise AppError(ErrCode.PARAM_INVALID, "供应商名称过长。")
    eid = _require_employee(employee_id)
    if isinstance(target_date, str) and target_date.strip():
        try:
            target_date = date.fromisoformat(target_date.strip())
        except ValueError as exc:
            raise AppError(ErrCode.PARAM_INVALID, "补货日期无效。") from exc
    elif isinstance(target_date, str):
        target_date = None
    run_id = None
    try:
        with db_cursor("stock", commit=True) as cur:
            if schema_version(cur) != "3.0":
                raise AppError(ErrCode.BUSINESS_RULE, "预测补货需要 v3.0。")
            run_id = _inv.latest_prediction_run_id(cur, target_date)
            return _inv.create_restock_from_prediction(
                cur, supplier_name=supplier_name, employee_id=eid, target_date=target_date,
            )
    except AppError as err:
        if run_id is not None:
            _record_failure(run_id, None, err.detail or err.message)
        raise


def _record_failure(run_id, restock_id, message) -> None:
    """独立连接写失败反馈；业务事务已经回滚。"""
    try:
        with db_cursor("stock", commit=True) as cur:
            _inv.record_prediction_failure(cur, run_id, restock_id, message)
    except Exception:
        logger.exception("记录预测补货失败反馈失败 run=%s restock=%s", run_id, restock_id)


def _record_failure_after_rollback_for_restock(restock_id: str, err: AppError) -> None:
    try:
        with db_cursor("stock") as cur:
            run_id = _inv.restock_prediction_run_id(cur, restock_id)
    except Exception:
        logger.exception("读取预测运行编号失败 restock=%s", restock_id)
        return
    if run_id is not None:
        _record_failure(run_id, restock_id, err.detail or err.message)
