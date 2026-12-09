"""Tests for the public Chrome-extension voucher matching endpoint."""

import unittest
import unicodedata
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from api.extensions import db
from api.factory import create_app
from api.models import Platform, Voucher
from sqlalchemy.pool import StaticPool


class ExtensionMatchTests(unittest.TestCase):
    def setUp(self):
        self.api = create_app(
            {
                "TESTING": True,
                "AUTO_CREATE_DB": False,
                "JWT_SECRET_KEY": "test-only-signing-key-that-is-at-least-32-bytes-long",
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "SQLALCHEMY_ENGINE_OPTIONS": {
                    "connect_args": {"check_same_thread": False},
                    "poolclass": StaticPool,
                },
            }
        )
        self.app = self.api.app
        self.client = self.api.test_client()
        with self.app.app_context():
            db.create_all()
            self.shopee = Platform(name="Shopee", slug="shopee", status="ACTIVE")
            self.tiki = Platform(name="Tiki", slug="tiki", status="ACTIVE")
            db.session.add_all([self.shopee, self.tiki])
            db.session.flush()
            self.shopee_id = self.shopee.id
            self.tiki_id = self.tiki.id
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()

    def _voucher(
        self,
        key,
        title,
        *,
        platform_id=None,
        discount_type="FIXED_AMOUNT",
        discount_value="10000",
        minimum="0",
        max_discount=None,
        status="ACTIVE",
        expiry_delta=timedelta(days=2),
        description="Ốp iphone Haigo",
    ):
        return Voucher(
            platform_id=platform_id or self.shopee_id,
            dedup_key=key,
            title=title,
            description=description,
            category_name="Ốp điện thoại",
            discount_type=discount_type,
            discount_value=Decimal(discount_value),
            min_order_value=Decimal(minimum),
            max_discount=(
                Decimal(max_discount) if max_discount is not None else None
            ),
            status=status,
            expiry_date=datetime.now(timezone.utc) + expiry_delta,
        )

    def _request_body(self, **overrides):
        body = {
            "url": "https://shopee.vn/product/123/456",
            "page_type": "PRODUCT",
            "product_title": "Ốp lưng Haigo Case cho iPhone",
            "shop_name": "Haigo Store",
            "cart_total": 200000,
        }
        body.update(overrides)
        return body

    def test_returns_eligible_and_near_minimum_vouchers_ranked_by_savings(self):
        with self.app.app_context():
            db.session.add_all(
                [
                    self._voucher(
                        "haigo-percent",
                        "Haigo Case giảm 20%",
                        discount_type="PERCENTAGE",
                        discount_value="20",
                        minimum="100000",
                        max_discount="50000",
                    ),
                    self._voucher(
                        "haigo-fixed",
                        "Haigo Case giảm 30.000đ",
                        discount_value="30000",
                        minimum="100000",
                    ),
                    self._voucher(
                        "haigo-near",
                        "Haigo Case giảm 30%",
                        discount_type="PERCENTAGE",
                        discount_value="30",
                        minimum="240000",
                    ),
                    self._voucher(
                        "haigo-too-far",
                        "Haigo Case giảm 50%",
                        discount_type="PERCENTAGE",
                        discount_value="50",
                        minimum="270000",
                    ),
                    self._voucher(
                        "haigo-expired",
                        "Haigo Case voucher hết hạn",
                        expiry_delta=timedelta(seconds=-1),
                    ),
                    self._voucher(
                        "haigo-inactive",
                        "Haigo Case voucher ngừng hoạt động",
                        status="INACTIVE",
                    ),
                    self._voucher(
                        "tiki-haigo",
                        "Haigo Case Tiki",
                        platform_id=self.tiki_id,
                    ),
                ]
            )
            db.session.commit()

        response = self.client.post(
            "/api/v1/extension/match-vouchers",
            json=self._request_body(),
        )

        self.assertEqual(response.status_code, 200, response.json())
        payload = response.json()
        self.assertTrue(payload["success"])
        data = payload["data"]
        self.assertEqual(data["page_type"], "PRODUCT")
        self.assertEqual(
            [item["title"] for item in data["eligible_vouchers"]],
            ["Haigo Case giảm 20%", "Haigo Case giảm 30.000đ"],
        )
        self.assertEqual(data["eligible_vouchers"][0]["estimated_saving"], 40000.0)
        self.assertEqual(
            [item["title"] for item in data["buy_more_vouchers"]],
            ["Haigo Case giảm 30%"],
        )
        self.assertEqual(data["buy_more_vouchers"][0]["missing_amount"], 40000.0)
        self.assertIn("Haigo Case giảm 50%", [item["title"] for item in data["matches"]])
        self.assertNotIn(
            "Haigo Case voucher hết hạn",
            [item["title"] for item in data["matches"]],
        )
        self.assertNotIn(
            "Haigo Case Tiki", [item["title"] for item in data["matches"]]
        )

    def test_percentage_saving_respects_max_discount(self):
        with self.app.app_context():
            db.session.add(
                self._voucher(
                    "haigo-capped",
                    "Haigo Case giảm 50%",
                    discount_type="PERCENTAGE",
                    discount_value="50",
                    minimum="0",
                    max_discount="25000",
                )
            )
            db.session.commit()

        response = self.client.post(
            "/api/v1/extension/match-vouchers",
            json=self._request_body(),
        )

        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(
            response.json()["data"]["matches"][0]["estimated_saving"], 25000.0
        )

    def test_cart_without_shop_name_does_not_match_using_product_title(self):
        with self.app.app_context():
            db.session.add(
                self._voucher(
                    "unrelated",
                    "[FEMARI Phụ Kiện Ô TÔ Cao Cấp] Giảm 16%",
                    description="Phụ kiện xe hơi cao cấp",
                )
            )
            db.session.commit()

        response = self.client.post(
            "/api/v1/extension/match-vouchers",
            json=self._request_body(
                url="https://shopee.vn/cart",
                page_type="CART",
                product_title="Ô TÔ Cao Cấp",
                shop_name=None,
                cart_total=330650,
            ),
        )

        self.assertEqual(response.status_code, 200, response.json())
        data = response.json()["data"]
        self.assertEqual(data["total_matches"], 0)
        self.assertEqual(data["matches"], [])
        self.assertEqual(data["eligible_vouchers"], [])

    def test_cart_context_matches_the_cart_shop_not_an_unrelated_shop(self):
        with self.app.app_context():
            db.session.add_all(
                [
                    self._voucher(
                        "sandbox",
                        "[SandBox Official] Giảm 15%",
                        discount_type="PERCENTAGE",
                        discount_value="15",
                        minimum="150000",
                        max_discount="60000",
                        description="Đơn tối thiểu 150.000 VNĐ",
                    ),
                    self._voucher(
                        "sandbox-second",
                        "[SandBox Official] Giảm 100.000 VNĐ",
                    ),
                    self._voucher(
                        "femari",
                        "[FEMARI Phụ Kiện Ô TÔ Cao Cấp] Giảm 16%",
                        description="Phụ kiện xe hơi cao cấp",
                    ),
                    self._voucher(
                        "angels-liquid",
                        "[Angel's Liquid Official Store] Giảm 150.000 VNĐ",
                    ),
                    self._voucher(
                        "bom-cosmetics",
                        "[B.O.M Cosmetics Official Store] Giảm 5%",
                        discount_type="PERCENTAGE",
                        discount_value="5",
                    ),
                ]
            )
            db.session.commit()

        response = self.client.post(
            "/api/v1/extension/match-vouchers",
            json=self._request_body(
                url="https://shopee.vn/cart",
                page_type="CART",
                product_title=(
                    "product image Đồ bộ nữ SANDBOX bộ pijama nữ "
                    "chất liệu Tuyết Nhung cao cấp"
                ),
                shop_name="SandBox Official",
                cart_total=330650,
            ),
        )

        self.assertEqual(response.status_code, 200, response.json())
        data = response.json()["data"]
        self.assertEqual(data["total_matches"], 2)
        self.assertEqual(
            [item["title"] for item in data["matches"]],
            [
                "[SandBox Official] Giảm 100.000 VNĐ",
                "[SandBox Official] Giảm 15%",
            ],
        )

    def test_vietnamese_shop_name_matches_voucher(self):
        with self.app.app_context():
            db.session.add(
                self._voucher(
                    "nhac-cu-tien-dat",
                    "[Nhạc cụ Tiến Đạt] Giảm 5%",
                    discount_type="PERCENTAGE",
                    discount_value="5",
                )
            )
            db.session.commit()

        response = self.client.post(
            "/api/v1/extension/match-vouchers",
            json=self._request_body(
                url="https://shopee.vn/cart",
                page_type="CART",
                product_title=None,
                shop_name=unicodedata.normalize("NFD", "Nhạc cụ Tiến Đạt"),
                cart_total=899000,
            ),
        )

        self.assertEqual(response.status_code, 200, response.json())
        data = response.json()["data"]
        self.assertEqual(data["total_matches"], 1)
        self.assertEqual(
            data["matches"][0]["title"],
            "[Nhạc cụ Tiến Đạt] Giảm 5%",
        )

    def test_rejects_non_shopee_urls(self):
        response = self.client.post(
            "/api/v1/extension/match-vouchers",
            json=self._request_body(url="https://evilshopee.vn/product/123/456"),
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("detail", response.json())

    def test_cors_allows_chrome_extension_origins_only(self):
        origin = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
        response = self.client.options(
            "/api/v1/extension/match-vouchers",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertEqual(
            response.headers.get("Access-Control-Allow-Origin"), origin
        )
        self.assertIn(
            "POST",
            response.headers.get("Access-Control-Allow-Methods", ""),
        )

        rejected = self.client.options(
            "/api/v1/extension/match-vouchers",
            headers={"Origin": "chrome-extension://not-a-chrome-id"},
        )
        self.assertIsNone(rejected.headers.get("Access-Control-Allow-Origin"))


if __name__ == "__main__":
    unittest.main()
