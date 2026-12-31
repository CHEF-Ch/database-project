"""数据访问层：全应用唯一与 SQL Server 直接交互的地方。

② 骨架阶段提供：
  · 配置驱动的连接串（trusted / sql 两种认证方式）
  · 连接、游标、事务提交/回滚、资源释放的统一入口
  · `/health` 用的结构指纹探针（只读）

③ 阶段在此基础上补齐各表 DAO 方法，全部使用参数化 SQL（禁止拼接）。
"""
from __future__ import annotations

import logging
import secrets
from contextlib import contextmanager
from typing import Iterator

import pyodbc
from flask import has_request_context, session

from app.config import Config
from app.errors import AppError, ErrCode, classify_db_error

logger = logging.getLogger(__name__)

# v1.0 目标结构指纹（第六周声明：111 列 + 17 主码 + 3 UQ + 4 筛选唯一索引 +
# 25 外码 + 60 CHECK + 16 DEFAULT = 236）
V1_SCHEMA_PARTS = {
    "columns": 111, "pk": 17, "uq": 3, "uq_filtered": 4,
    "fk": 25, "check": 60, "default": 16,
}
V1_FINGERPRINT = sum(V1_SCHEMA_PARTS.values())
V21_SCHEMA_PARTS = {**V1_SCHEMA_PARTS, "columns": 114, "pk": 18, "fk": 27, "check": 61}
V22_SCHEMA_PARTS = {**V21_SCHEMA_PARTS, "columns": 121, "pk": 19, "fk": 29, "check": 63, "default": 17}
# v2.3：+inv_stock_audit（9 物理列 + 1 计算列 +1 PK +3 CHECK +1 DEFAULT），外码不变
V23_SCHEMA_PARTS = {**V22_SCHEMA_PARTS, "columns": 131, "pk": 20, "check": 66, "default": 18}
V25_SCHEMA_PARTS = {**V23_SCHEMA_PARTS, "columns": 138, "pk": 21, "check": 67, "default": 19}
# v2.6 只加过程 + 权限，表结构不变（R07 订单写权限收窄）。
V26_SCHEMA_PARTS = {**V25_SCHEMA_PARTS}
V27_SCHEMA_PARTS = {**V26_SCHEMA_PARTS, "columns": 144, "pk": 22, "check": 68, "default": 21}
# v3.0：预测数据集、日历、运行/结果/指标/原料需求/补货建议/反馈，
# 以及 inv_restock.prediction_run_id。结构指纹 412。
V30_SCHEMA_PARTS = {
    "columns": 215, "pk": 31, "uq": 4, "uq_filtered": 5,
    "fk": 45, "check": 88, "default": 24,
}

# 版本 → 期望结构。2.3 与 2.4 结构相同（v2.4 只加过程），2.0 与 1.0 表结构相同。
EXPECTED_PARTS_BY_VERSION = {
    "1.0": V1_SCHEMA_PARTS,
    "2.0": V1_SCHEMA_PARTS,
    "2.1": V21_SCHEMA_PARTS,
    "2.2": V22_SCHEMA_PARTS,
    "2.3": V23_SCHEMA_PARTS,
    "2.4": V23_SCHEMA_PARTS,
    "2.5": V25_SCHEMA_PARTS,
    "2.6": V26_SCHEMA_PARTS,
    "2.7": V27_SCHEMA_PARTS,
    "3.0": V30_SCHEMA_PARTS,
}

_FINGERPRINT_SQL = """
SELECT
      (SELECT COUNT(*) FROM sys.columns c
         JOIN sys.tables t ON c.object_id = t.object_id)            AS columns
    , (SELECT COUNT(*) FROM sys.key_constraints WHERE type = 'PK')   AS pk
    , (SELECT COUNT(*) FROM sys.key_constraints WHERE type = 'UQ')   AS uq
    , (SELECT COUNT(*) FROM sys.indexes i
         WHERE i.is_unique = 1 AND i.is_primary_key = 0
           AND i.is_unique_constraint = 0 AND i.is_hypothetical = 0
           AND i.object_id IN (SELECT object_id FROM sys.tables))   AS uq_filtered
    , (SELECT COUNT(*) FROM sys.foreign_keys)                       AS fk
    , (SELECT COUNT(*) FROM sys.check_constraints)                   AS ck
    , (SELECT COUNT(*) FROM sys.default_constraints)                 AS df
"""


def build_connection_string(role: str | None) -> str:
    """按认证方式构造连接串。

    role 为 None 表示"系统级只读探针"（如 /health）：trusted 模式用当前
    Windows 账户；sql 模式借用 manager 登录。
    """
    base = (
        f"DRIVER={{{Config.DB_DRIVER}}};"
        f"SERVER={Config.DB_SERVER};"
        f"DATABASE={Config.DB_NAME};"
        "Encrypt=yes;TrustServerCertificate=yes;"
        f"Connection Timeout={Config.DB_TIMEOUT};"
    )
    if Config.DB_AUTH == "trusted":
        return base + "Trusted_Connection=yes;"

    login = Config.login_for(role or "manager")
    password = Config.password_for(login)
    if not password:
        raise AppError(
            ErrCode.DB_UNAVAILABLE,
            detail=f"缺少环境变量 DB_PWD_{login.upper()}（DB_AUTH=sql 时必须设置）",
        )
    return base + f"UID={login};PWD={password};"


def connect(role: str | None = None) -> pyodbc.Connection:
    try:
        conn = pyodbc.connect(
            build_connection_string(role),
            autocommit=False,
            timeout=Config.DB_TIMEOUT,
        )
        # 锁等待/查询超时：避免一个长事务把 Flask 工作线程无限挂住。
        conn.timeout = Config.DB_QUERY_TIMEOUT
        # XACT_ABORT ON：语句级错误直接 doom 事务，防止“吞异常后继续提交”。
        with conn.cursor() as cur:
            cur.execute("SET XACT_ABORT ON; EXEC sys.sp_set_session_context N'member_ticket', NULL; "
                        "EXEC sys.sp_set_session_context N'employee_id', NULL")
        return conn
    except pyodbc.Error as exc:            # 连接失败：统一转友好提示，细节只进日志
        raise classify_db_error(exc) from exc


def _register_scope(sid, ticket, username=None, member_id=None):
    """独立的受信任连接签发或撤销票据，顾客 SQL 登录没有执行权。"""
    broker = connect("app")
    try:
        with broker.cursor() as cur:
            cur.execute("EXEC dbo.usp_member_scope ?, ?, ?, ?", sid, ticket, username, member_id)
        broker.commit()
    finally:
        broker.close()


@contextmanager
def member_scope(cur, role):
    """在顾客读取与应用写入的游标上绑定身份，退出时撤销。外层事务仍由调用者持有。"""
    customer = has_request_context() and session.get("role") == "customer"
    scoped = role == "customer" or (customer and role == "app")
    if not scoped or schema_version(cur) not in {"2.7", "3.0"}:
        yield
        return
    # 未登录的顾客连接只能看公开目录。在 trusted 模式也设置无绑定的票据。
    ticket = secrets.token_bytes(32)
    cur.execute("EXEC sys.sp_set_session_context N'member_ticket', ?", ticket)
    bound = False
    try:
        if customer:
            username, member = session.get("username"), session.get("member_id")
            if not username or not member or len(member) != 8 or len(username.encode("utf-16-le")) > 60:
                raise AppError(ErrCode.FORBIDDEN, "请重新登录会员账户。")
            sid = cur.execute("SELECT @@SPID").fetchval()
            _register_scope(sid, ticket, username, member)
            bound = True
        yield
    finally:
        try:
            cur.execute("EXEC sys.sp_set_session_context N'member_ticket', NULL")
        finally:
            if bound:
                _register_scope(sid, ticket)


@contextmanager
def db_cursor(role: str | None = None, *, commit: bool = False) -> Iterator[pyodbc.Cursor]:
    """统一管理连接 / 游标 / 事务 / 释放。

    用法（③ 起所有 DAO 都走这里）::

        with db_cursor("app", commit=True) as cur:
            cur.execute("INSERT ... VALUES (?, ?)", a, b)

    - commit=True：成功提交；
    - commit=False：成功也显式回滚（只读/自检用），不要用它做写操作；
    - 任何异常一律回滚；游标与连接必定关闭。
    """
    conn = connect(role)
    cur = None
    try:
        cur = conn.cursor()
        with member_scope(cur, role):
            yield cur
        if commit:
            try:
                conn.commit()
            except pyodbc.Error as exc:
                raise AppError(ErrCode.TX_FAILED, detail=str(exc)) from exc
        else:
            # 显式回滚：不依赖 ODBC 断开时的隐式行为。
            try:
                conn.rollback()
            except pyodbc.Error:
                logger.exception("db_cursor: 显式回滚失败（连接可能已断）")
    except BaseException as exc:
        try:
            conn.rollback()
        except pyodbc.Error:              # 连接已断时回滚会再报错；留痕而不是静默
            logger.exception("db_cursor: 异常路径回滚失败（连接可能已断）")
        if isinstance(exc, pyodbc.Error):
            raise classify_db_error(exc) from exc
        raise
    finally:
        try:
            if cur is not None:
                cur.close()
        finally:
            conn.close()


def schema_version(cur) -> str:
    cur.execute("""
        SELECT CONVERT(nvarchar(20), value)
        FROM sys.extended_properties
        WHERE class = 0 AND name = N'milktea_schema_version'
    """)
    row = cur.fetchone()
    version = row[0] if row else "1.0"
    if version not in EXPECTED_PARTS_BY_VERSION:
        raise AppError(ErrCode.DB_UNAVAILABLE, detail=f"Unsupported schema version: {version}")
    return version


def probe_database() -> dict:
    """只读探针：返回库名、版本与结构指纹（不返回任何连接信息）。"""
    with db_cursor(None) as cur:
        cur.execute(
            "SELECT DB_NAME() AS database_name, "
            "CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(50)) AS product_version, "
            "(SELECT CONVERT(nvarchar(20), value) FROM sys.extended_properties "
            "WHERE class = 0 AND name = N'milktea_schema_version') AS schema_version, "
            "CASE WHEN OBJECT_ID('dbo.usp_sale_statistics', 'P') IS NOT NULL "
            "AND OBJECT_ID('dbo.fn_sales_summary', 'IF') IS NOT NULL "
            "AND OBJECT_ID('dbo.fn_replenish_qty', 'FN') IS NOT NULL "
            "AND OBJECT_ID('dbo.usp_adjust_stock', 'P') IS NOT NULL "
            "AND OBJECT_ID('dbo.fn_discount', 'FN') IS NOT NULL "
            "THEN 1 ELSE 0 END AS v2_objects, "
            "OBJECT_ID('dbo.order_material_usage', 'U') AS usage_table, "
            "CASE WHEN OBJECT_ID('dbo.app_user', 'U') IS NOT NULL "
            "AND OBJECT_ID('dbo.usp_find_app_user', 'P') IS NOT NULL "
            "THEN 1 ELSE 0 END AS user_store, "
            "CASE WHEN OBJECT_ID('dbo.inv_stock_audit', 'U') IS NOT NULL "
            "AND (SELECT COUNT(*) FROM sys.triggers WHERE is_disabled = 0 AND object_id IN "
            "(OBJECT_ID('dbo.trg_item_material_audit', 'TR'), "
            "OBJECT_ID('dbo.trg_shop_order_complete', 'TR'))) = 2 "
            "THEN 1 ELSE 0 END AS audit_objects, "
            "CASE WHEN OBJECT_ID('dbo.usp_complete_order', 'P') IS NOT NULL "
            "AND OBJECT_ID('dbo.usp_receive_restock', 'P') IS NOT NULL "
            "THEN 1 ELSE 0 END AS transaction_objects, "
            "CASE WHEN OBJECT_ID('dbo.mkt_coupon_order_event', 'U') IS NOT NULL "
            "AND (SELECT COUNT(*) FROM sys.triggers WHERE is_disabled = 0 AND object_id IN "
            "(OBJECT_ID('dbo.trg_addon_option_material', 'TR'), "
            "OBJECT_ID('dbo.trg_material_addon_category', 'TR'), "
            "OBJECT_ID('dbo.trg_order_item_catalog_snapshot', 'TR'), "
            "OBJECT_ID('dbo.trg_order_addon_catalog_snapshot', 'TR'), "
            "OBJECT_ID('dbo.trg_member_coupon_order_event', 'TR'))) = 5 "
            "THEN 1 ELSE 0 END AS integrity_objects, "
            "CASE WHEN OBJECT_ID('dbo.usp_order_create', 'P') IS NOT NULL "
            "AND OBJECT_ID('dbo.usp_order_pay', 'P') IS NOT NULL "
            "AND OBJECT_ID('dbo.usp_order_cancel', 'P') IS NOT NULL "
            "AND OBJECT_ID('dbo.usp_order_making', 'P') IS NOT NULL "
            "AND OBJECT_ID('dbo.usp_order_refund', 'P') IS NOT NULL "
            "THEN 1 ELSE 0 END AS order_objects, "
            "CASE WHEN OBJECT_ID('dbo.usp_create_restock','P') IS NOT NULL "
            "AND OBJECT_ID('dbo.usp_cancel_restock','P') IS NOT NULL "
            "AND OBJECT_ID('dbo.usp_next_order_sequence','P') IS NOT NULL "
            "AND OBJECT_ID('dbo.usp_member_scope','P') IS NOT NULL "
            "AND EXISTS (SELECT 1 FROM sys.security_policies WHERE is_enabled=1 "
            "AND object_id=OBJECT_ID('dbo.member_policy')) "
            "AND (SELECT COUNT(*) FROM sys.security_predicates "
            "WHERE object_id=OBJECT_ID('dbo.member_policy'))=15 "
            "THEN 1 ELSE 0 END AS extension_objects, "
            "CASE WHEN OBJECT_ID('dbo.usp_create_restock_from_prediction','P') IS NOT NULL "
            "AND OBJECT_ID('dbo.usp_build_replenishment_suggestions','P') IS NOT NULL "
            "AND OBJECT_ID('dbo.usp_record_restock_failure','P') IS NOT NULL "
            "AND OBJECT_ID('dbo.fn_latest_valid_prediction','FN') IS NOT NULL "
            "AND OBJECT_ID('dbo.vw_latest_valid_prediction','V') IS NOT NULL "
            "AND OBJECT_ID('dbo.prediction_material_demand','U') IS NOT NULL "
            "AND COL_LENGTH('dbo.inv_restock','prediction_run_id') IS NOT NULL "
            "THEN 1 ELSE 0 END AS prediction_objects"
        )
        meta = cur.fetchone()

        cur.execute(_FINGERPRINT_SQL)
        row = cur.fetchone()

    parts = {
        "columns": int(row.columns),
        "pk": int(row.pk),
        "uq": int(row.uq),
        "uq_filtered": int(row.uq_filtered),
        "fk": int(row.fk),
        "check": int(row.ck),
        "default": int(row.df),
    }
    total = sum(parts.values())
    schema_version = meta.schema_version or "1.0"
    matches = (
        (schema_version == "1.0" and parts == V1_SCHEMA_PARTS)
        or (schema_version == "2.0" and parts == V1_SCHEMA_PARTS and meta.v2_objects == 1)
        or (schema_version == "2.1" and parts == V21_SCHEMA_PARTS
            and meta.v2_objects == 1 and meta.usage_table is not None)
        or (schema_version == "2.2" and parts == V22_SCHEMA_PARTS
            and meta.v2_objects == 1 and meta.usage_table is not None and meta.user_store == 1)
        or (schema_version in {"2.3", "2.4", "2.5", "2.6", "2.7", "3.0"}
            and parts == EXPECTED_PARTS_BY_VERSION[schema_version]
            and meta.v2_objects == 1 and meta.usage_table is not None
            and meta.user_store == 1 and meta.audit_objects == 1
            and (schema_version == "2.3" or meta.transaction_objects == 1)
            and (schema_version in {"2.3", "2.4"} or meta.integrity_objects == 1)
            and (schema_version not in {"2.6", "2.7", "3.0"} or meta.order_objects == 1)
            and (schema_version not in {"2.7", "3.0"} or meta.extension_objects == 1)
            and (schema_version != "3.0" or meta.prediction_objects == 1))
    )
    expected_parts = EXPECTED_PARTS_BY_VERSION.get(schema_version, {})
    return {
        # ok 与指纹一致：结构对不上时客户端/验收脚本能直接看出来，而不是只藏在 fingerprint.match 里。
        "ok": matches,
        "database": meta.database_name,
        "server_version": meta.product_version,
        "auth_mode": Config.DB_AUTH,
        "schema_version": schema_version,
        "fingerprint": {
            "total": total,
            "expected": sum(expected_parts.values()),
            "expected_parts": expected_parts,
            # 保留旧字段，兼容既有脚本/文档；新代码请用 expected（随版本变化）。
            "expected_v1_0": V1_FINGERPRINT,
            "match": matches,
            **parts,
        },
    }
