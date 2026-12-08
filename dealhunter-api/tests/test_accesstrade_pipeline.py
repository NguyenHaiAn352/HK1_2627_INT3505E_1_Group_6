"""Focused tests for the AccessTrade flattening and normalization pipeline."""

import re
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import Mock, patch

from modules.collectors.accesstrade_collector import AccesstradeAPICollector
from modules.collectors.normalizer import VoucherNormalizer, parse_vnd_amount


class AccessTradePipelineTests(unittest.TestCase):
    def test_normalizes_tiki_coupon_sample(self) -> None:
        offer = {
            "id": "tiki-79650804",
            "merchant": "tikivn",
            "domain": "tiki.vn",
            "name": "[Miley Lingerie]-Giảm 35K cho đơn hàng từ 399K",
            "content": (
                "Giảm 35K cho đơn hàng từ 399K.\n"
                "Áp dụng cho sản phẩm của Miley Lingerie."
            ),
            "coupons": [
                {
                    "coupon_code": "399K35K",
                    "coupon_desc": "Giảm 35K cho đơn hàng từ 399K",
                }
            ],
            "end_time": "2026-12-31",
            "aff_link": "https://go.isclix.com/example",
            "link": "https://tiki.vn/example",
        }

        flattened = AccesstradeAPICollector.flatten_offers([offer])
        normalized = VoucherNormalizer().normalize(flattened[0])

        self.assertEqual(normalized["platform_slug"], "tiki")
        self.assertEqual(normalized["code"], "399K35K")
        self.assertEqual(normalized["normalized_code"], "399K35K")
        self.assertEqual(normalized["source_external_id"], "tiki-79650804")
        self.assertEqual(normalized["dedup_key"], "ext:tiki-79650804")
        self.assertEqual(normalized["discount_type"], "FIXED_AMOUNT")
        self.assertEqual(normalized["discount_value"], Decimal("35000.00"))
        self.assertEqual(normalized["min_order_value"], Decimal("399000.00"))
        self.assertEqual(normalized["expiry_date"], datetime(
            2026, 12, 31, 16, 59, 59, tzinfo=timezone.utc
        ))
        self.assertEqual(normalized["source_url"], "https://go.isclix.com/example")
        self.assertEqual(parse_vnd_amount("1.5tr"), Decimal("1500000.00"))
        self.assertEqual(parse_vnd_amount("1.5 triệu"), Decimal("1500000.00"))
        self.assertEqual(parse_vnd_amount("35.000đ"), Decimal("35000.00"))

    def test_extracts_percentage_and_maximum_discount(self) -> None:
        normalized = VoucherNormalizer().normalize(
            {
                "id": "shopee-offer-1",
                "merchant": "shopeevn",
                "name": "Giảm 20% tối đa 100K cho đơn từ 200K",
                "coupons": [],
            }
        )

        self.assertEqual(normalized["discount_type"], "PERCENTAGE")
        self.assertEqual(normalized["discount_value"], Decimal("20.00"))
        self.assertEqual(normalized["min_order_value"], Decimal("200000.00"))
        self.assertEqual(normalized["max_discount"], Decimal("100000.00"))

    def test_extracts_minimum_order_with_minimum_phrase_and_grouped_amounts(self) -> None:
        normalizer = VoucherNormalizer()
        samples = (
            ("cho đơn tối thiểu 29,000,000 VNĐ", Decimal("29000000.00")),
            ("cho đơn hàng tối thiểu 29.000.000 VNĐ", Decimal("29000000.00")),
        )

        for description, expected in samples:
            with self.subTest(description=description):
                normalized = normalizer.normalize(
                    {
                        "merchant": "shopeevn",
                        "name": f"Giảm 8,500,000 VNĐ {description}",
                        "coupons": [],
                    }
                )

                self.assertEqual(normalized["min_order_value"], expected)

    def test_extracts_discount_and_minimum_with_leading_dong_symbol(self) -> None:
        normalized = VoucherNormalizer().normalize(
            {
                "id": "shopee-special-currency",
                "merchant": "shopeevn",
                "name": (
                    "[ElectronicMall01.vn]-Giảm ngay ₫17.000 "
                    "cho đơn hàng từ ₫300.000"
                ),
                "coupons": [],
            }
        )

        self.assertEqual(normalized["discount_value"], Decimal("17000.00"))
        self.assertEqual(normalized["min_order_value"], Decimal("300000.00"))

    def test_empty_coupons_create_a_deal_without_a_code(self) -> None:
        flattened = AccesstradeAPICollector.flatten_offers(
            [
                {
                    "id": "tiki-deal-1",
                    "merchant": "tikivn",
                    "name": "Giảm 35K",
                    "coupons": [],
                }
            ]
        )

        self.assertEqual(len(flattened), 1)
        self.assertIsNone(flattened[0]["coupon_code"])
        normalized = VoucherNormalizer().normalize(flattened[0])
        self.assertIsNone(normalized["code"])
        self.assertEqual(normalized["dedup_key"], "ext:tiki-deal-1")

    def test_flattens_multiple_coupon_codes_with_distinct_external_ids(self) -> None:
        offer = {
            "id": "tiki-offer-1",
            "merchant": "tikivn",
            "name": "Giảm 35K",
            "coupons": [
                {"coupon_code": "CODE1", "coupon_desc": "Giảm 35K"},
                {"coupon_code": "CODE2", "coupon_desc": "Giảm 35K"},
            ],
        }

        normalizer = VoucherNormalizer()
        normalized = [
            normalizer.normalize(row)
            for row in AccesstradeAPICollector.flatten_offers([offer])
        ]

        self.assertEqual(
            [row["source_external_id"] for row in normalized],
            ["tiki-offer-1_CODE1", "tiki-offer-1_CODE2"],
        )
        self.assertEqual(len({row["dedup_key"] for row in normalized}), 2)

    def test_dedup_key_falls_back_from_code_to_fingerprint(self) -> None:
        normalizer = VoucherNormalizer()
        code_only = normalizer.normalize(
            {
                "merchant": "tikivn",
                "name": "Giảm 35K",
                "coupon_code": " SAVE 35 ",
                "coupons": [],
            }
        )
        fingerprint = normalizer.normalize(
            {
                "merchant": "tikivn",
                "name": "Giảm 35K cho đơn từ 399K",
                "coupons": [],
            }
        )

        self.assertEqual(code_only["dedup_key"], "code:SAVE35")
        self.assertRegex(fingerprint["dedup_key"], r"^fp:[0-9a-f]{64}$")

    def test_fetches_pages_with_access_token_header(self) -> None:
        first_page = Mock()
        first_page.json.return_value = {"data": [{"id": "offer-1", "coupons": []}]}
        second_page = Mock()
        second_page.json.return_value = {"data": []}
        session = Mock()
        session.get.side_effect = [first_page, second_page]
        collector = AccesstradeAPICollector(
            "test-key", session=session, limit=1
        )

        result = collector.fetch_flattened()

        self.assertEqual(len(result), 1)
        self.assertEqual(session.get.call_count, 2)
        self.assertEqual(
            session.get.call_args_list[0].kwargs["headers"],
            {"Authorization": "Token test-key"},
        )
        self.assertEqual(session.get.call_args_list[1].kwargs["params"]["page"], 2)

    def test_retries_rate_limited_page_after_retry_after_delay(self) -> None:
        rate_limited = Mock()
        rate_limited.status_code = 429
        rate_limited.headers = {"Retry-After": "2"}
        successful = Mock()
        successful.status_code = 200
        successful.json.return_value = {"data": []}
        session = Mock()
        session.get.side_effect = [rate_limited, successful]
        collector = AccesstradeAPICollector(
            "test-key", session=session, limit=1
        )

        with patch(
            "modules.collectors.accesstrade_collector.time.sleep"
        ) as sleep:
            result = collector.fetch_flattened()

        self.assertEqual(result, [])
        self.assertEqual(session.get.call_count, 2)
        sleep.assert_called_once_with(2.0)


if __name__ == "__main__":
    unittest.main()
