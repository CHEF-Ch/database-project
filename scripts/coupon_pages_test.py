"""F02 券功能 + F03 充值：路由权限 + 业务层真库回归（可复跑，自带清理）。

用法（DB_NAME 指向 v2.5 验收库）：
    $env:DB_NAME = 'MilkTeaShop_week11_week13_acceptance'
    python scripts/coupon_pages_test.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest
from time import time
from decimal import Decimal
from flask import session

from app import create_app
from app.services import coupon_service, member_service
from app.dao import member
from app.dao.connection import db_cursor
from app.errors import AppError

MEMBER = "C0000002"              # 种子会员，无历史充值
CUSTOMER = "C0000001"            # customer1 的启用绑定
TEST_REF = "TESTRECHG20261201"
TEST_RULE_NAME = "F02测试券"


class PermissionTests(unittest.TestCase):
    """路由权限（只读 GET，不写库）。"""

    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()

    def login(self, role):
        with self.client.session_transaction() as s:
            s.clear()
            s["role"] = role
            if role == "customer":
                s.update(username="customer1", member_id=CUSTOMER, last_activity=int(time()))

    def test_coupon_rules_manager_only(self):
        self.login("manager")
        self.assertEqual(self.client.get("/coupons/").status_code, 200)
        self.login("clerk")
        self.assertEqual(self.client.get("/coupons/").status_code, 403)
        self.login("customer")
        self.assertEqual(self.client.get("/coupons/").status_code, 403)

    def test_my_coupons_customer_only(self):
        self.login("customer")
        self.assertEqual(self.client.get("/coupons/mine").status_code, 200)
        self.login("clerk")
        self.assertEqual(self.client.get("/coupons/mine").status_code, 403)

    def test_recharge_clerk_manager_only(self):
        self.login("clerk")
        self.assertEqual(self.client.get("/members/recharge").status_code, 200)
        self.login("manager")
        self.assertEqual(self.client.get("/members/recharge").status_code, 200)
        self.login("customer")
        self.assertEqual(self.client.get("/members/recharge").status_code, 403)


class ServiceTests(unittest.TestCase):
    """业务层真库回归，写库后回滚。"""

    def test_coupon_rule_and_issue(self):
        rule = coupon_service.create_coupon_rule(
            coupon_name=TEST_RULE_NAME, threshold_amount="30", discount_amount="5",
            valid_from="2026-01-01", valid_to="2027-12-31",
        )
        rid = rule["coupon_rule_id"]
        try:
            coupon_service.update_coupon_rule(rid, discount_amount="8")
            got = coupon_service.get_coupon_rule(rid)
            self.assertEqual(got["discount_amount"], Decimal("8.00"))

            issued = coupon_service.issue_coupon(coupon_rule_id=rid, member_id=CUSTOMER)
            self.assertEqual(issued["coupon_status"], "UNUSED")
            with create_app().test_request_context("/"):
                session.update(role="customer", username="customer1", member_id=CUSTOMER)
                mine = coupon_service.list_my_coupons(member_id=CUSTOMER)
            self.assertTrue(any(c["member_coupon_id"] == issued["member_coupon_id"] for c in mine))
        finally:
            with db_cursor("app", commit=True) as cur:
                cur.execute("DELETE dbo.mkt_member_coupon WHERE coupon_rule_id = ?", rid)
                cur.execute("DELETE dbo.mkt_coupon_rule WHERE coupon_rule_id = ?", rid)

    def test_recharge_and_idempotency(self):
        with db_cursor("app") as cur:
            before = member.get_member(cur, MEMBER)
        try:
            member_service.recharge(MEMBER, "50", external_ref=TEST_REF)
            with db_cursor("app") as cur:
                after = member.get_member(cur, MEMBER)
            self.assertEqual(after["balance"], before["balance"] + Decimal("50.00"))
            self.assertEqual(after["points"], before["points"] + 50)
            with self.assertRaises(AppError):
                member_service.recharge(MEMBER, "50", external_ref=TEST_REF)
        finally:
            with db_cursor("app", commit=True) as cur:
                cur.execute(
                    "UPDATE dbo.member_member SET balance = ?, points = ? WHERE member_id = ?",
                    before["balance"], before["points"], MEMBER,
                )
                cur.execute("DELETE dbo.member_balance_log WHERE external_ref = ?", TEST_REF)
                cur.execute(
                    "DELETE dbo.member_point_log WHERE member_id = ? "
                    "AND point_type = 'EARN_RECHARGE' AND created_at >= '2026-12-01'",
                    MEMBER,
                )

    def test_recharge_invalid(self):
        for bad in ("0", "-5", "abc"):
            with self.assertRaises(AppError):
                member_service.recharge(MEMBER, bad)
        with self.assertRaises(AppError):
            member_service.recharge("", "10")
        with self.assertRaises(AppError):
            member_service.recharge(MEMBER, "10", external_ref="RECHG202609150001")  # 撞种子已有流水

    def test_rule_validation(self):
        with self.assertRaises(AppError):
            coupon_service.create_coupon_rule(
                coupon_name="", threshold_amount="30", discount_amount="5",
                valid_from="2026-01-01", valid_to="2027-12-31",
            )
        with self.assertRaises(AppError):  # 优惠 > 门槛
            coupon_service.create_coupon_rule(
                coupon_name="x", threshold_amount="30", discount_amount="50",
                valid_from="2026-01-01", valid_to="2027-12-31",
            )
        with self.assertRaises(AppError):  # 失效早于生效
            coupon_service.create_coupon_rule(
                coupon_name="x", threshold_amount="30", discount_amount="5",
                valid_from="2027-01-01", valid_to="2026-01-01",
            )

    def test_issue_validation(self):
        with self.assertRaises(AppError):  # 规则不存在
            coupon_service.issue_coupon(coupon_rule_id="CP999999", member_id=MEMBER)
        with self.assertRaises(AppError):  # 会员不存在
            coupon_service.issue_coupon(coupon_rule_id="CP000001", member_id="C9999999")


if __name__ == "__main__":
    unittest.main(verbosity=2)
