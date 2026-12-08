
"""Unit tests for Vietnamese currency parsing and discount extraction."""

from decimal import Decimal

import pytest

from modules.collectors.normalizer import (
    VoucherNormalizer,
    parse_vnd_amount,
)


@pytest.mark.parametrize(
    "raw, expected",
    [
        # Integer amounts
        ("0", "0.00"),
        ("50000", "50000.00"),

        # Thousands
        ("50K", "50000.00"),
        ("50k", "50000.00"),
        ("50 nghìn", "50000.00"),
        ("50 ngàn", "50000.00"),
        ("1,5k", "1500.00"),
        ("2.5K", "2500.00"),

        # Millions
        ("2tr", "2000000.00"),
        ("2 triệu", "2000000.00"),
        ("1,5 triệu", "1500000.00"),

        # Currency suffixes
        ("50000đ", "50000.00"),
        ("50000 đồng", "50000.00"),
        ("50000 VND", "50000.00"),
        ("50000 VNĐ", "50000.00"),

        # Grouped amounts
        ("1.000.000đ", "1000000.00"),
        ("1,000,000 VND", "1000000.00"),

        # Mixed separators
        ("1.234,56", "1234.56"),
        ("1,234.56", "1234.56"),

        # Decimal amounts
        ("99,50", "99.50"),
        ("99.50", "99.50"),

        # Whitespace and capitalization
        ("  25 K  ", "25000.00"),
        (" 100 VNĐ ", "100.00"),
    ],
)
def test_parse_valid_vnd_amount(raw, expected):
    result = parse_vnd_amount(raw)

    assert isinstance(result, Decimal)
    assert result == Decimal(expected)
    assert result.as_tuple().exponent == -2


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "abc",
        "50 USD",
        "-50000",
        "20%",
        "10..000",
        "1.2.3",
        "50kg",
        "100K extra",
    ],
)
def test_parse_invalid_vnd_amount(raw):
    with pytest.raises(ValueError):
        parse_vnd_amount(raw)


@pytest.mark.parametrize(
    "description, discount_type, discount, min_order, max_discount",
    [
        (
            "Giảm 50 nghìn cho đơn từ 200K",
            "FIXED_AMOUNT",
            "50000.00",
            "200000.00",
            None,
        ),
        (
            "Hoàn tiền 100K cho đơn từ 500K",
            "FIXED_AMOUNT",
            "100000.00",
            "500000.00",
            None,
        ),
        (
            "Giảm 12,5% tối đa 80K cho đơn từ 300K",
            "PERCENTAGE",
            "12.50",
            "300000.00",
            "80000.00",
        ),
        (
            "Freeship 30K cho đơn từ 150K",
            "FREE_SHIPPING",
            "30000.00",
            "150000.00",
            None,
        ),
        (
            "Miễn phí vận chuyển",
            "FREE_SHIPPING",
            "0.00",
            "0.00",
            None,
        ),
        (
            "Ưu đãi dành cho khách hàng mới",
            "FIXED_AMOUNT",
            "0.00",
            "0.00",
            None,
        ),
    ],
)
def test_extract_voucher_discount(
    description,
    discount_type,
    discount,
    min_order,
    max_discount,
):
    result = VoucherNormalizer().normalize(
        {
            "merchant": "shopeevn",
            "name": description,
            "coupons": [],
        }
    )

    assert result["discount_type"] == discount_type
    assert result["discount_value"] == Decimal(discount)
    assert result["min_order_value"] == Decimal(min_order)

    expected_max = (
        Decimal(max_discount)
        if max_discount is not None
        else None
    )

    assert result["max_discount"] == expected_max