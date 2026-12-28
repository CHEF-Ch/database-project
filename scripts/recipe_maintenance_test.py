"""F01 配方与加料维护回归（在专用隔离库执行，整轮外层事务回滚）。

用法：
    $env:DB_NAME = 'MilkTeaShop_f01_test'
    python scripts/recipe_maintenance_test.py

校验：路由/服务权限、CSRF、schema 版本闸门、配方增改删、加料增改（上下架/价格/用量）、
ADDON 类别限制、最后一条在售配方保护、归属/精度/正数/ID 校验、缺耗用快照待支付单保护。
不连接生产库；不写入持久数据（所有变更在外层事务回滚）。
"""
from __future__ import annotations

import sys
import unittest
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _csrf_client import make_client, raw_client  # noqa: E402
from app import create_app  # noqa: E402
from app.config import Config  # noqa: E402
from app.dao.connection import connect  # noqa: E402
from app.errors import AppError, ErrCode  # noqa: E402
import app.services.product_service as product_svc  # noqa: E402

PRODUCT = "P0000001"
INGREDIENT = "M0000002"
ADDON_A = "M0000004"
ADDON_B = "M0000005"
SEED_PENDING_ORDER = "202609160005"
_ALLOWED_DB_PREFIXES = ("MilkTeaShop_week11_", "MilkTeaShop_f01_")


class Harness(unittest.TestCase):
    def setUp(self):
        if not any(Config.DB_NAME.startswith(prefix) for prefix in _ALLOWED_DB_PREFIXES):
            self.skipTest(
                "只接受 MilkTeaShop_week11_* 或 MilkTeaShop_f01_* 专用测试库，"
                f"当前 DB_NAME={Config.DB_NAME}"
            )
        self.conn = connect("manager" if Config.DB_AUTH == "sql" else None)
        self.cur = self.conn.cursor()
        self.cur.execute("SET XACT_ABORT OFF")
        self.cur.execute("SAVE TRANSACTION sp_f01_test")
        self._orig_cursor = product_svc.db_cursor
        harness = self

        @contextmanager
        def fake_db_cursor(role=None, commit=False):
            harness.cur.execute("SAVE TRANSACTION sp_call")
            try:
                yield harness.cur
            except BaseException:
                harness.cur.execute("ROLLBACK TRANSACTION sp_call")
                raise
            else:
                # 成功写入保留到 sp_f01_test，由 tearDown 整轮回滚；失败调用只回滚单次 savepoint。
                if not commit:
                    harness.cur.execute("ROLLBACK TRANSACTION sp_call")

        product_svc.db_cursor = fake_db_cursor
        self._orig_role = product_svc.current_role
        product_svc.current_role = lambda: "manager"
        self.app = create_app()
        self.app.config["SERVER_NAME"] = "localhost"
        self.client = make_client(self.app)
        self.raw = raw_client(self.app)

    def tearDown(self):
        product_svc.db_cursor = self._orig_cursor
        product_svc.current_role = self._orig_role
        try:
            self.cur.execute("ROLLBACK TRANSACTION sp_f01_test")
        finally:
            self.cur.close()
            self.conn.close()

    def login(self, role, client=None):
        c = client or self.client
        with c.session_transaction() as s:
            s["role"] = role
            s["last_activity"] = 9999999999

    def assert_app_error(self, code, fn, *args, **kwargs):
        with self.assertRaises(AppError) as ctx:
            fn(*args, **kwargs)
        self.assertEqual(ctx.exception.code, code)

    def test_permissions_and_csrf(self):
        self.login("clerk")
        self.assertEqual(self.client.get(f"/products/{PRODUCT}/recipe").status_code, 403)
        self.assertEqual(
            self.client.post(f"/products/{PRODUCT}/recipe/{INGREDIENT}/edit", data={"qty": "1"}).status_code,
            403,
        )
        self.login("manager")
        page = self.client.get(f"/products/{PRODUCT}/recipe")
        self.assertEqual(page.status_code, 200)
        self.assertIn("维护配方与加料", page.get_data(as_text=True))
        detail = self.client.get(f"/products/{PRODUCT}").get_data(as_text=True)
        self.assertIn("维护配方与加料", detail)

        # 无 CSRF 的原始客户端提交被拒
        self.login("manager", self.raw)
        self.assertEqual(
            self.raw.post(f"/products/{PRODUCT}/recipe/{INGREDIENT}/edit", data={"qty": "1"}).status_code,
            403,
        )

        # 服务层也校验 product.write
        with patch.object(product_svc, "current_role", return_value="clerk"):
            self.assert_app_error(ErrCode.FORBIDDEN, product_svc.add_recipe, PRODUCT, ADDON_B, "1")

    def test_version_gate(self):
        with patch.object(product_svc, "schema_version", return_value="2.4"):
            self.assert_app_error(
                ErrCode.BUSINESS_RULE, product_svc.update_recipe, PRODUCT, INGREDIENT, "151"
            )
        with patch.object(product_svc, "schema_version", return_value="2.7"):
            row = product_svc.update_recipe(PRODUCT, INGREDIENT, "151")
            self.assertEqual(str(row["qty"]), "151.00")

    def test_recipe_add_update_delete_and_validation(self):
        self.login("manager")
        # 配方允许 ADDON 类原料（与 seed 现状一致）
        added = product_svc.add_recipe(PRODUCT, ADDON_B, "12.50")
        self.assertEqual(str(added["qty"]), "12.50")
        self.assert_app_error(ErrCode.BUSINESS_RULE, product_svc.add_recipe, PRODUCT, ADDON_B, "1")
        self.assert_app_error(ErrCode.PARAM_INVALID, product_svc.add_recipe, PRODUCT, ADDON_B, "0")
        self.assert_app_error(ErrCode.PARAM_INVALID, product_svc.add_recipe, PRODUCT, ADDON_B, "-1")
        self.assert_app_error(ErrCode.PARAM_INVALID, product_svc.add_recipe, PRODUCT, ADDON_B, "1.234")
        self.assert_app_error(ErrCode.PARAM_INVALID, product_svc.add_recipe, "BAD", ADDON_B, "1")
        self.assert_app_error(ErrCode.NOT_FOUND, product_svc.add_recipe, PRODUCT, "M9999999", "1")

        updated = product_svc.update_recipe(PRODUCT, ADDON_B, "20")
        self.assertEqual(str(updated["qty"]), "20.00")
        # 不存在组合：M0000008 存在但未加入 P0000001 的配方
        self.assert_app_error(ErrCode.NOT_FOUND, product_svc.update_recipe, PRODUCT, "M0000008", "1")

        deleted = product_svc.delete_recipe(PRODUCT, ADDON_B)
        self.assertEqual(deleted["material_id"], ADDON_B)
        self.assert_app_error(ErrCode.NOT_FOUND, product_svc.update_recipe, PRODUCT, ADDON_B, "1")

    def test_last_on_sale_recipe_protected(self):
        self.login("manager")
        product = "P0000003"
        product_svc.delete_recipe(product, "M0000003")
        product_svc.delete_recipe(product, "M0000006")
        self.assert_app_error(ErrCode.BUSINESS_RULE, product_svc.delete_recipe, product, "M0000007")
        self.cur.execute("UPDATE dbo.item_product SET sale_status = 'OFF_SHELF' WHERE product_id = ?", product)
        row = product_svc.delete_recipe(product, "M0000007")
        self.assertEqual(row["material_id"], "M0000007")

    def test_addon_add_update_and_validation(self):
        self.login("manager")
        added = product_svc.add_addon(PRODUCT, ADDON_B, "1.50", "30", "AVAILABLE")
        self.assertEqual(str(added["addon_price"]), "1.50")
        self.assertEqual(str(added["addon_qty"]), "30.00")
        self.assert_app_error(ErrCode.BUSINESS_RULE, product_svc.add_addon, PRODUCT, ADDON_B, "1", "1")
        # 加料只能 ADDON
        self.assert_app_error(ErrCode.BUSINESS_RULE, product_svc.add_addon, PRODUCT, INGREDIENT, "1", "1")
        self.assert_app_error(ErrCode.PARAM_INVALID, product_svc.add_addon, PRODUCT, "M0000002", "0", "1")
        self.assert_app_error(ErrCode.PARAM_INVALID, product_svc.add_addon, PRODUCT, ADDON_B, "1.234", "1")
        self.assert_app_error(ErrCode.PARAM_INVALID, product_svc.add_addon, PRODUCT, ADDON_B, "1", "1", "BAD")

        changed = product_svc.update_addon(
            PRODUCT, ADDON_B, addon_price="2.00", addon_qty="35", addon_status="UNAVAILABLE"
        )
        self.assertEqual(str(changed["addon_price"]), "2.00")
        self.assertEqual(str(changed["addon_qty"]), "35.00")
        self.assertEqual(changed["addon_status"], "UNAVAILABLE")
        self.assert_app_error(ErrCode.PARAM_INVALID, product_svc.update_addon, PRODUCT, ADDON_B, "0")
        self.assert_app_error(ErrCode.PARAM_INVALID, product_svc.update_addon, PRODUCT, ADDON_B, addon_status="BAD")
        # 非本商品选项：传有效改价，避免先被“没有可更新字段”拦截
        self.assert_app_error(
            ErrCode.NOT_FOUND, product_svc.update_addon, PRODUCT, "M0000001", addon_price="1.00"
        )
        self.assert_app_error(
            ErrCode.NOT_FOUND, product_svc.update_addon, "P0000002", "M0000001", addon_price="1.00"
        )

    def _usage_snapshot(self, order_id):
        self.cur.execute(
            "SELECT material_id, qty FROM dbo.order_material_usage "
            "WHERE order_id = ? ORDER BY material_id",
            order_id,
        )
        return [(str(row[0]).strip(), str(row[1])) for row in self.cur.fetchall()]

    def _order_addon_prices(self, order_id):
        self.cur.execute(
            "SELECT item_line, material_id, addon_price FROM dbo.order_item_addon "
            "WHERE order_id = ? ORDER BY item_line, material_id",
            order_id,
        )
        return [
            (int(row[0]), str(row[1]).strip(), str(row[2]))
            for row in self.cur.fetchall()
        ]

    def test_pending_snapshot_protection_real(self):
        if Config.DB_AUTH != "trusted":
            self.skipTest("缺耗用快照构造与回滚仅在 trusted 隔离库执行")
        self.login("manager")
        self.cur.execute(
            "SELECT TOP 1 oi.product_id FROM dbo.order_item AS oi "
            "JOIN dbo.shop_order AS o ON o.order_id = oi.order_id "
            "WHERE oi.order_id = ? AND o.order_status = 'PENDING' "
            "ORDER BY oi.item_line",
            SEED_PENDING_ORDER,
        )
        row = self.cur.fetchone()
        if row is None:
            self.skipTest("种子待支付单 202609160005 不存在或不是 PENDING")
        order_product = str(row[0]).strip()
        self.cur.execute(
            "SELECT TOP 1 material_id, qty FROM dbo.item_recipe "
            "WHERE product_id = ? ORDER BY material_id",
            order_product,
        )
        recipe_row = self.cur.fetchone()
        if recipe_row is None:
            self.skipTest("种子待支付单关联商品没有配方行，无法执行对照")
        recipe_material = str(recipe_row[0]).strip()
        original_qty = Decimal(str(recipe_row[1]))

        self.cur.execute(
            "SELECT TOP 1 a.material_id FROM dbo.order_item_addon AS a "
            "JOIN dbo.order_item AS i ON i.order_id = a.order_id AND i.item_line = a.item_line "
            "WHERE a.order_id = ? AND i.product_id = ? ORDER BY a.material_id",
            SEED_PENDING_ORDER,
            order_product,
        )
        addon_row = self.cur.fetchone()
        order_addon_material = str(addon_row[0]).strip() if addon_row else None

        usage_before = self._usage_snapshot(SEED_PENDING_ORDER)
        self.assertTrue(usage_before, "种子待支付单应有真实耗用快照")
        addon_prices_before = self._order_addon_prices(SEED_PENDING_ORDER)

        # 对照：正常维护后，既有待支付单的耗用快照与历史加料价快照保持不变
        next_qty = (original_qty + Decimal("1.00")).quantize(Decimal("0.01"))
        product_svc.update_recipe(order_product, recipe_material, str(next_qty))
        if order_addon_material:
            product_svc.update_addon(
                order_product, order_addon_material, addon_price="9.99"
            )
        self.assertEqual(self._usage_snapshot(SEED_PENDING_ORDER), usage_before)
        self.assertEqual(self._order_addon_prices(SEED_PENDING_ORDER), addon_prices_before)

        # 构造缺快照：删除该单真实耗用快照后，相关商品维护必须被拒绝；随后回滚构造
        self.cur.execute("SAVE TRANSACTION sp_missing_usage")
        try:
            self.cur.execute(
                "DELETE FROM dbo.order_material_usage WHERE order_id = ?",
                SEED_PENDING_ORDER,
            )
            self.assertGreater(self.cur.rowcount, 0)
            self.assertEqual(self._usage_snapshot(SEED_PENDING_ORDER), [])
            blocked_qty = (next_qty + Decimal("1.00")).quantize(Decimal("0.01"))
            self.assert_app_error(
                ErrCode.BUSINESS_RULE,
                product_svc.update_recipe,
                order_product,
                recipe_material,
                str(blocked_qty),
            )
            if order_addon_material:
                self.assert_app_error(
                    ErrCode.BUSINESS_RULE,
                    product_svc.update_addon,
                    order_product,
                    order_addon_material,
                    addon_price="8.88",
                )
        finally:
            self.cur.execute("ROLLBACK TRANSACTION sp_missing_usage")
        self.assertEqual(self._usage_snapshot(SEED_PENDING_ORDER), usage_before)
        self.assertEqual(self._order_addon_prices(SEED_PENDING_ORDER), addon_prices_before)

    def test_route_forms_and_error_rerender(self):
        self.login("manager")
        resp = self.client.post(
            f"/products/{PRODUCT}/addons/{ADDON_A}/edit",
            data={"addon_price": "1.20", "addon_qty": "25", "addon_status": "UNAVAILABLE"},
        )
        self.assertEqual(resp.status_code, 302)
        resp = self.client.post(
            f"/products/{PRODUCT}/recipe/{INGREDIENT}/edit", data={"qty": "0"}
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("必须大于 0", resp.get_data(as_text=True))
        resp = self.client.post(
            f"/products/{PRODUCT}/recipe/add", data={"material_id": ADDON_B, "qty": "2.50"}
        )
        self.assertEqual(resp.status_code, 302)


if __name__ == "__main__":
    unittest.main(verbosity=2)
