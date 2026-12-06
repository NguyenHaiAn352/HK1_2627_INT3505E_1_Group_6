"""Integration tests for voucher filtering, ordering, and scheduled expiry."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import unittest

from api.extensions import db
from api.factory import create_app
from api.models import Platform, Voucher
from api.services.voucher_services import VoucherService


class VoucherSearchTests(unittest.TestCase):
    def setUp(self):
        self.api = create_app(
            {
                "TESTING": True,
                "AUTO_CREATE_DB": False,
                "JWT_SECRET_KEY": "test-only-signing-key-that-is-at-least-32-bytes-long",
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            }
        )
        self.app = self.api.app
        self.client = self.api.test_client()
        with self.app.app_context():
            db.create_all()
            self.platform = Platform(name="Shopee", slug="shopee", status="ACTIVE")
            db.session.add(self.platform)
            db.session.flush()
            self.platform_id = self.platform.id
            db.session.add_all(
                [
                    self._voucher(
                        "percent-20",
                        "Shopee giảm 20%",
                        "PERCENTAGE",
                        "20",
                        "30000",
                    ),
                    self._voucher(
                        "percent-30",
                        "Shopee giảm 30%",
                        "PERCENTAGE",
                        "30",
                        "100000",
                    ),
                    self._voucher(
                        "fixed-50k",
                        "Shopee giảm 50K",
                        "FIXED_AMOUNT",
                        "50000",
                        "25000",
                    ),
                    self._voucher(
                        "percent-10",
                        "Shopee giảm 10%",
                        "PERCENTAGE",
                        "10",
                        "25000",
                    ),
                ]
            )
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()

    def _voucher(self, dedup_key, title, discount_type, discount_value, minimum):
        return Voucher(
            platform_id=self.platform_id,
            dedup_key=dedup_key,
            title=title,
            discount_type=discount_type,
            discount_value=Decimal(discount_value),
            min_order_value=Decimal(minimum),
            status="ACTIVE",
        )

    def test_api_filters_discount_and_minimum_order_and_sorts_stably(self):
        response = self.client.get(
            "/api/v1/vouchers?status=ALL&discount_type=PERCENTAGE"
            "&min_discount=15&max_min_order=50000"
            "&sort_by=discount_value&sort_order=desc"
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["meta"]["total"], 1)
        self.assertEqual(payload["data"][0]["title"], "Shopee giảm 20%")

    def test_api_orders_and_paginates_vouchers(self):
        response = self.client.get(
            "/api/v1/vouchers?status=ALL&sort_by=discount_value"
            "&sort_order=desc&page=1&page_size=1"
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["meta"]["total"], 4)
        self.assertEqual(payload["meta"]["page_size"], 1)
        self.assertEqual(payload["data"][0]["title"], "Shopee giảm 50K")

    def test_expiry_scan_marks_only_active_vouchers_past_expiry(self):
        now = datetime.now(timezone.utc)
        with self.app.app_context():
            expired = self._voucher(
                "expired", "Expired deal", "FIXED_AMOUNT", "1000", "0"
            )
            expired.expiry_date = now - timedelta(seconds=1)
            future = self._voucher(
                "future", "Future deal", "FIXED_AMOUNT", "1000", "0"
            )
            future.expiry_date = now + timedelta(days=1)
            no_expiry = self._voucher(
                "no-expiry", "No expiry", "FIXED_AMOUNT", "1000", "0"
            )
            inactive = self._voucher(
                "inactive", "Inactive deal", "FIXED_AMOUNT", "1000", "0"
            )
            inactive.expiry_date = now - timedelta(days=1)
            inactive.status = "INACTIVE"
            db.session.add_all([expired, future, no_expiry, inactive])
            db.session.commit()
            expired_id = expired.id
            future_id = future.id
            no_expiry_id = no_expiry.id
            inactive_id = inactive.id

            changed = VoucherService().expire_vouchers(now=now)
            db.session.expire_all()

            self.assertEqual(changed, 1)
            self.assertEqual(db.session.get(Voucher, expired_id).status, "EXPIRED")
            self.assertEqual(db.session.get(Voucher, future_id).status, "ACTIVE")
            self.assertEqual(db.session.get(Voucher, no_expiry_id).status, "ACTIVE")
            self.assertEqual(db.session.get(Voucher, inactive_id).status, "INACTIVE")


if __name__ == "__main__":
    unittest.main()
