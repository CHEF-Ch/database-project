"""v2.7 扩展验收。只在一次性种子库执行，会真实提交补货、订单和流水。"""
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from uuid import uuid4

from flask import session
from order_pages_test import Config, PASSWORD, _SQL_LOGIN_PWD, create_app, make_client
from app.dao.connection import connect, db_cursor, probe_database
from app.dao.order import next_order_id
from app.errors import AppError, ErrCode
from app.services import inventory_service


def login(app, name):
    client = make_client(app)
    assert client.post("/login", data={"username": name, "password": PASSWORD[name]}).status_code == 302
    return client


def row(sql, *values, role="stock"):
    with db_cursor(role) as cur:
        return tuple(cur.execute(sql, *values).fetchone())


def check_restock(app):
    stock = login(app, "stock1")
    path = "/inventory/restocks"
    supplier = "验收-" + uuid4().hex
    assert stock.get(path).status_code == 200
    ids = ["M0000001", "M0000002"]
    data = {"supplier_name": supplier, "material_id": ids, "qty": ["4.25", "8"]}
    for invalid in ({"material_id": ids[:1]*2}, {"qty": ["1"]}, {"qty": ["0", "1"]},
                    {"qty": ["0.001", "3"]}, {"qty": ["1", "NaN"]}):
        assert stock.post(path, data={**data, **invalid}).status_code == 400
    assert row("SELECT COUNT(*) FROM dbo.inv_restock WHERE supplier_name=?", supplier) == (0,)

    def new_order():
        assert stock.post(path, data=data).status_code == 302
        return row("SELECT MAX(restock_id) FROM dbo.inv_restock WHERE supplier_name=?", supplier)[0]

    def state(rid):
        return row("SELECT restock_status,receipt_no,received_at FROM dbo.inv_restock WHERE restock_id=?", rid)

    def quantities():
        return tuple(row("SELECT stock_qty FROM dbo.item_material WHERE material_id=?", m)[0] for m in ids)

    def received(rid):
        with db_cursor("stock") as cur:
            return [tuple(r) for r in cur.execute(
                "SELECT i.received_qty,ISNULL(SUM(l.qty),0),COUNT(l.stock_log_id) "
                "FROM dbo.inv_restock_item i LEFT JOIN dbo.inv_stock_log l "
                "ON l.restock_id=i.restock_id AND l.material_id=i.material_id AND l.log_type='IN' "
                "WHERE i.restock_id=? GROUP BY i.material_id,i.received_qty ORDER BY i.material_id", rid)]

    before = quantities()
    for table in ("inv_restock", "inv_restock_item"):
        for action in ("INSERT", "UPDATE"):
            assert row("SELECT HAS_PERMS_BY_NAME(?, 'OBJECT', ?)", "dbo."+table, action) == (0,)
    # 第二项入库会溢出 decimal(10,2)，第一项已增加的库存和流水必须全部回滚。
    assert stock.post(path, data={**data, "qty": ["1", "99999999.99"]}).status_code == 302
    overflow = row("SELECT MAX(restock_id) FROM dbo.inv_restock WHERE supplier_name=?", supplier)[0]
    assert stock.post(f"{path}/{overflow}/receive").status_code == 409
    assert state(overflow) == ("PENDING", 0, None) and quantities() == before
    assert received(overflow) == [(0, 0, 0)] * 2
    assert stock.post(f"{path}/{overflow}/cancel").status_code == 302
    print("PASS F05 禁止直接改写补货单，第二项失败后整单回滚")
    rid = new_order()
    base = f"{path}/{rid}"
    assert login(app, "manager1").post(base + "/cancel").status_code == 403
    assert stock.post(base + "/cancel").status_code == 302
    assert state(rid) == ("CANCELLED", 0, None)
    assert stock.post(base + "/receive").status_code == 409
    assert stock.post(base + "/cancel").status_code == 409
    assert quantities() == before and received(rid) == [(0, 0, 0)] * 2

    rid = new_order()
    base = f"{path}/{rid}"
    def post(data):
        return stock.post(base + "/receive", data=data).status_code

    first = {"receipt_no": "0", "received_M0000001": "1.25", "received_M0000002": ""}
    assert post({"receipt_no": "0"}) == 400
    assert post({"received_M0000001": "1"}) == 400
    assert post({**first, "received_M0000007": "1"}) == 409
    assert post({**first, "received_M0000002": "9"}) == 409
    assert quantities() == before and received(rid) == [(0, 0, 0)] * 2
    assert post(first) == 302 and state(rid) == ("PARTIAL", 1, None)
    assert "部分入库" in stock.get(path).get_data(as_text=True)
    assert post(first) == 409 and post({}) == 409
    assert stock.post(base + "/cancel").status_code == 409
    assert post({"receipt_no": "1", "received_M0000001": "3.01"}) == 409
    assert quantities() == (before[0]+Decimal("1.25"), before[1])
    assert received(rid) == [(Decimal("1.25"), Decimal("1.25"), 1), (0, 0, 0)]
    # 两次并发验收携带同一批次号，且各自的数量都未超过剩余上限。
    gate = threading.Barrier(2)
    def receive():
        gate.wait(timeout=10)
        try:
            inventory_service.receive_restock(rid, "E0000003", items=[(ids[1], "2")], receipt_no=1)
            return 302
        except AppError as exc:
            assert exc.code == ErrCode.BUSINESS_RULE, exc.detail
            return exc.status

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: receive(), range(2))) == [302, 409]
    assert state(rid) == ("PARTIAL", 2, None)
    last = {"receipt_no": "2", "received_M0000001": "3", "received_M0000002": "6"}
    assert post(last) == 302 and post(last) == 409
    assert state(rid)[:2] == ("RECEIVED", 3) and state(rid)[2] is not None
    assert stock.post(base + "/cancel").status_code == 409
    assert quantities() == (before[0]+Decimal("4.25"), before[1]+8)
    assert received(rid) == [(Decimal("4.25"), Decimal("4.25"), 2), (8, 8, 2)]
    print("PASS F05 多行校验、取消、部分实收、拒绝超收及重放、双连接竞争、库存与流水对账", rid)


def check_security(app):
    customer = login(app, "customer1")
    assert customer.get("/orders/mine").status_code == 200
    assert customer.get("/orders/202609160005").status_code == 404
    assert customer.get("/coupons/mine").status_code == 200
    assert customer.get("/account").status_code == 200
    assert customer.get("/products/P0000001/recipe").status_code == 403
    # 共享登录即使手动设置会员号，也没有服务端绑定。
    cn = connect("customer")
    try:
        cur = cn.cursor()
        cur.execute("EXEC sys.sp_set_session_context N'member_id', 'C0000001'")
        assert cur.execute("SELECT COUNT(*) FROM dbo.member_member").fetchval() == 0
        assert cur.execute("SELECT COUNT(*) FROM dbo.order_item").fetchval() == 0
        assert cur.execute("SELECT HAS_PERMS_BY_NAME('dbo.usp_member_scope','OBJECT','EXECUTE')").fetchval() != 1
        assert cur.execute("SELECT HAS_PERMS_BY_NAME('dbo.member_scope','OBJECT','SELECT')").fetchval() != 1
    finally:
        cn.close()

    # 即使业务 SQL 没有 WHERE，返回范围仍必须与管理连接按会员查询的精确集合相同。
    datasets = {"member_member":"member_id", "member_point_log":"member_id",
                "member_balance_log":"member_id", "mkt_member_coupon":"member_id",
                "shop_order":"member_id", "order_item":"order_id", "order_item_addon":"order_id"}
    sids = []
    for username, mid in [("customer1","C0000001"), ("ext_test2","C0000002"), ("customer1","C0000001")]:
        with app.test_request_context("/"):
            session.update(role="customer", username=username, member_id=mid)
            with db_cursor("customer") as cur, db_cursor("manager") as admin:
                sids.append(cur.execute("SELECT @@SPID").fetchval())
                for table, col in datasets.items():
                    sql = f"SELECT {col} FROM dbo.{table}"
                    where = ("member_id=?" if col=="member_id" else
                             "order_id IN (SELECT order_id FROM dbo.shop_order WHERE member_id=?)")
                    expected = sorted(r[0] for r in admin.execute(f"{sql} WHERE {where}", mid))
                    assert sorted(r[0] for r in cur.execute(sql)) == expected, (table,mid)
            with db_cursor("app") as cur:
                assert [r[0] for r in cur.execute("SELECT member_id FROM dbo.member_member")] == [mid]
                assert next_order_id(cur, day="20260916") == "202609160008"
    with app.test_request_context("/"):
        session.update(role="customer", username="customer1", member_id="C0000002")
        try:
            with db_cursor("customer"):
                raise AssertionError("绑定不匹配应被拒绝")
        except AppError as e:
            assert e.code == ErrCode.FORBIDDEN, e.detail
    with db_cursor("customer") as cur:
        assert cur.execute("SELECT COUNT(*) FROM dbo.shop_order").fetchval() == 0
    print("PASS S03 无绑定、伪造身份、跨会员隔离、管理读取和全局取号，连接号", sids)

    before = row("SELECT reserved_qty FROM dbo.item_material WHERE material_id='M0000001'")[0]
    result = customer.post("/orders/", data={"qty.P0000001": "1", "member_id": "C0000002"})
    assert result.status_code == 302, result.status_code
    oid = result.location.rstrip("/").split("/")[-1]
    assert row("SELECT member_id,order_status FROM dbo.shop_order WHERE order_id=?", oid,
               role="manager") == ("C0000001","PENDING")
    assert row("SELECT reserved_qty FROM dbo.item_material WHERE material_id='M0000001'")[0] == before+30
    assert customer.post(f"/orders/{oid}/cancel").status_code == 302
    assert row("SELECT reserved_qty FROM dbo.item_material WHERE material_id='M0000001'")[0] == before
    print("PASS S03 顾客下单、会话归属、预占与取消释放", oid)


def main():
    if not re.fullmatch(r"MilkTeaShop_week11_week13_extensions_[0-9]+", Config.DB_NAME):
        raise SystemExit("仅可使用本次新建的 extensions 隔离验收库。")
    Config.DB_AUTH, Config.USER_STORE = "trusted", "db"
    health = probe_database()
    assert health["database"] == Config.DB_NAME and health["schema_version"] == "2.7" and health["ok"]
    # 第二名测试会员只用于模拟已认证会话，不提供可用密码。
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT dbo.app_user (username,password_hash,role_code,member_id,display_name) "
                    "VALUES ('ext_test2','!','customer','C0000002',N'隔离验收')")
    try:
        Config.DB_AUTH = "sql"
        for key, value in _SQL_LOGIN_PWD.items():
            os.environ.setdefault(key, value)
        assert probe_database()["ok"]
        app = create_app()
        manager = login(app, "manager1")
        assert manager.get("/products/P0000001/recipe").status_code == 200
        check_security(app)
        check_restock(app)
    finally:
        Config.DB_AUTH = "trusted"
        with db_cursor(commit=True) as cur:
            cur.execute("DELETE FROM dbo.app_user WHERE username='ext_test2' AND password_hash='!'")
    assert row("SELECT COUNT(*) FROM dbo.member_scope") == (0,)
    print("PASS S03 连接释放后绑定已清空")


if __name__ == "__main__":
    main()
