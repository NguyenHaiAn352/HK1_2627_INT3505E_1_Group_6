
"""Unit tests for the three-level voucher deduplication algorithm."""

import re
import unicodedata

import pytest

from modules.collectors.normalizer import VoucherNormalizer


@pytest.fixture
def normalizer():
    return VoucherNormalizer()


def make_offer(**overrides):
    offer = {
        "merchant": "shopeevn",
        "name": "Giảm 50K cho đơn từ 200K",
        "link": "https://shopee.vn/deal-1",
    }
    offer.update(overrides)
    return offer


# Level 1: External ID


def test_external_id_has_priority_over_coupon_code(normalizer):
    result = normalizer.normalize(
        make_offer(id="AT01", coupon_code="SALE10")
    )

    assert result["dedup_key"] == "ext:AT01"


def test_external_id_is_trimmed(normalizer):
    result = normalizer.normalize(
        make_offer(id="  AT01  ")
    )

    assert result["dedup_key"] == "ext:AT01"


def test_external_key_remains_stable_after_discount_change(normalizer):
    first = normalizer.normalize(
        make_offer(id="AT01", name="Giảm 30K")
    )
    second = normalizer.normalize(
        make_offer(id="AT01", name="Giảm 50K")
    )

    assert first["dedup_key"] == second["dedup_key"]


# Level 2: Coupon code


@pytest.mark.parametrize(
    "external_id",
    [None, "", "   "],
)
def test_missing_external_id_falls_back_to_code(
    normalizer, external_id
):
    result = normalizer.normalize(
        make_offer(
            id=external_id,
            coupon_code="  tet 2026 ",
        )
    )

    assert result["normalized_code"] == "TET2026"
    assert result["dedup_key"] == "code:TET2026"


def test_coupon_code_case_and_whitespace_are_normalized(normalizer):
    first = normalizer.normalize(
        make_offer(coupon_code=" sale 50k ")
    )
    second = normalizer.normalize(
        make_offer(coupon_code="SALE50K")
    )

    assert first["dedup_key"] == second["dedup_key"]


def test_different_coupon_codes_have_different_keys(normalizer):
    first = normalizer.normalize(
        make_offer(coupon_code="SALE10")
    )
    second = normalizer.normalize(
        make_offer(coupon_code="SALE20")
    )

    assert first["dedup_key"] != second["dedup_key"]


# Level 3: Fingerprint


@pytest.mark.parametrize("code", [None, "", "   "])
def test_missing_id_and_code_produce_fingerprint(normalizer, code):
    result = normalizer.normalize(
        make_offer(id=None, coupon_code=code)
    )

    assert re.fullmatch(
        r"fp:[0-9a-f]{64}",
        result["dedup_key"],
    )
    assert len(result["dedup_key"]) == 67


def test_fingerprint_is_deterministic(normalizer):
    offer = make_offer()

    first = normalizer.normalize(offer)
    second = normalizer.normalize(offer)

    assert first["dedup_key"] == second["dedup_key"]


def test_fingerprint_ignores_title_case_and_whitespace(normalizer):
    first = normalizer.normalize(
        make_offer(name="Giảm 50K cho đơn từ 200K")
    )
    second = normalizer.normalize(
        make_offer(name="  GIẢM  50K  CHO ĐƠN TỪ 200K  ")
    )

    assert first["dedup_key"] == second["dedup_key"]


def test_fingerprint_normalizes_unicode(normalizer):
    title = "Giảm 50K cho đơn từ 200K"

    first = normalizer.normalize(
        make_offer(name=unicodedata.normalize("NFC", title))
    )
    second = normalizer.normalize(
        make_offer(name=unicodedata.normalize("NFD", title))
    )

    assert first["dedup_key"] == second["dedup_key"]


def test_fingerprint_normalizes_source_url(normalizer):
    first = normalizer.normalize(
        make_offer(link="https://shopee.vn/deal-1")
    )
    second = normalizer.normalize(
        make_offer(link="  HTTPS://SHOPEE.VN/DEAL-1  ")
    )

    assert first["dedup_key"] == second["dedup_key"]


@pytest.mark.parametrize(
    "changes",
    [
        {"merchant": "lazadavn"},
        {"name": "Giảm 70K cho đơn từ 200K"},
        {"name": "Giảm 50K cho đơn từ 300K"},
        {"link": "https://shopee.vn/deal-2"},
        {"name": "Giảm 20% cho đơn từ 200K"},
    ],
)
def test_fingerprint_changes_when_identity_changes(
    normalizer, changes
):
    first = normalizer.normalize(make_offer())
    second = normalizer.normalize(make_offer(**changes))

    assert first["dedup_key"] != second["dedup_key"]
