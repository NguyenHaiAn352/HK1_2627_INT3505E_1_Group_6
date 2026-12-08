"""Unit tests for DEAL_IMPROVED notifications and voucher selection."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from api.services.notification_services import NotificationService
from modules.vouchers.repository import (
    NotificationCandidate,
    VoucherRepository,
)


@pytest.fixture
def voucher():
    return SimpleNamespace(
        id=uuid4(),
        platform_id=uuid4(),
        title="Shopee electronics voucher",
        description="Discount for electronics products",
        code="SALE20",
        status="ACTIVE",
        discount_type="PERCENTAGE",
        discount_value=Decimal("20"),
        discount_version=2,
        min_order_value=Decimal("100000"),
        start_date=None,
        expiry_date=None,
    )


@pytest.fixture
def preference(voucher):
    return SimpleNamespace(
        user_id=uuid4(),
        is_active=True,
        platform_id=voucher.platform_id,
        keyword="electronics",
        discount_type="PERCENTAGE",
        min_discount=Decimal("10"),
        max_min_order_value=Decimal("200000"),
    )


@pytest.fixture
def candidate(voucher):
    return NotificationCandidate(
        voucher_id=voucher.id,
        platform_id=voucher.platform_id,
        notification_type="DEAL_IMPROVED",
        old_discount_value=Decimal("10"),
        new_discount_value=Decimal("20"),
    )


@pytest.fixture
def service(voucher, preference):
    repository = Mock()
    repository.create_many.side_effect = len

    preferences = Mock()
    preferences.find_active.return_value = [preference]

    vouchers = Mock()
    vouchers.find_by_id.return_value = voucher

    return NotificationService(
        repository=repository,
        preferences=preferences,
        vouchers=vouchers,
        users=Mock(),
    )


def notification_rows(service):
    return service.repository.create_many.call_args.args[0]


# ============================================================
# 1. Notification payload
# ============================================================


def test_deal_improved_creates_notification(
    service, candidate, voucher, preference
):
    result = service.process_candidates([candidate])

    assert result == 1

    rows = notification_rows(service)
    assert len(rows) == 1

    row = rows[0]

    assert row["user_id"] == preference.user_id
    assert row["voucher_id"] == voucher.id
    assert row["notification_type"] == "DEAL_IMPROVED"
    assert row["event_key"] == "DEAL_IMPROVED:2"
    assert row["old_discount_value"] == Decimal("10")
    assert row["new_discount_value"] == Decimal("20")
    assert row["is_read"] is False
    assert row["title"] == "A deal improved"
    assert voucher.title in row["message"]


@pytest.mark.parametrize("version", [2, 3, 5, 10])
def test_event_key_contains_discount_version(
    service, candidate, voucher, version
):
    voucher.discount_version = version

    service.process_candidates([candidate])

    row = notification_rows(service)[0]

    assert row["event_key"] == f"DEAL_IMPROVED:{version}"


def test_new_match_uses_different_event_key(service, voucher):
    candidate = NotificationCandidate(
        voucher_id=voucher.id,
        platform_id=voucher.platform_id,
        notification_type="NEW_MATCH",
        old_discount_value=None,
        new_discount_value=Decimal("20"),
    )

    result = service.process_candidates([candidate])

    assert result == 1

    row = notification_rows(service)[0]

    assert row["notification_type"] == "NEW_MATCH"
    assert row["event_key"] == "NEW_MATCH"
    assert row["old_discount_value"] is None


def test_improvement_from_null_discount(
    service, voucher
):
    candidate = NotificationCandidate(
        voucher_id=voucher.id,
        platform_id=voucher.platform_id,
        notification_type="DEAL_IMPROVED",
        old_discount_value=None,
        new_discount_value=Decimal("20"),
    )

    result = service.process_candidates([candidate])

    assert result == 1

    row = notification_rows(service)[0]

    assert row["old_discount_value"] is None
    assert row["new_discount_value"] == Decimal("20")


# ============================================================
# 2. Notification event identity
# ============================================================


def test_same_version_produces_same_event_key(
    service, candidate
):
    service.process_candidates([candidate])
    first_key = notification_rows(service)[0]["event_key"]

    service.process_candidates([candidate])
    second_key = notification_rows(service)[0]["event_key"]

    assert first_key == second_key


def test_different_versions_produce_different_event_keys(
    service, candidate, voucher
):
    voucher.discount_version = 2
    service.process_candidates([candidate])
    first_key = notification_rows(service)[0]["event_key"]

    voucher.discount_version = 3
    service.process_candidates([candidate])
    second_key = notification_rows(service)[0]["event_key"]

    assert first_key == "DEAL_IMPROVED:2"
    assert second_key == "DEAL_IMPROVED:3"
    assert first_key != second_key


def test_notification_service_returns_repository_insert_count(
    service, candidate
):
    service.repository.create_many.side_effect = None
    service.repository.create_many.return_value = 0

    result = service.process_candidates([candidate])

    assert result == 0
    service.repository.create_many.assert_called_once()


# ============================================================
# 3. Preference matching
# ============================================================


@pytest.mark.parametrize(
    "field,value",
    [
        ("keyword", "fashion"),
        ("discount_type", "FIXED_AMOUNT"),
        ("min_discount", Decimal("30")),
        ("max_min_order_value", Decimal("50000")),
        ("is_active", False),
    ],
)
def test_non_matching_preference_receives_no_notification(
    service, candidate, preference, field, value
):
    setattr(preference, field, value)

    result = service.process_candidates([candidate])

    assert result == 0
    assert notification_rows(service) == []


def test_different_platform_receives_no_notification(
    service, candidate, preference
):
    preference.platform_id = uuid4()

    result = service.process_candidates([candidate])

    assert result == 0
    assert notification_rows(service) == []


def test_discount_equal_to_preference_threshold(
    service, candidate, preference
):
    preference.min_discount = Decimal("20")

    result = service.process_candidates([candidate])

    assert result == 1


def test_order_value_equal_to_preference_threshold(
    service, candidate, preference
):
    preference.max_min_order_value = Decimal("100000")

    result = service.process_candidates([candidate])

    assert result == 1


def test_keyword_matching_is_case_insensitive(
    service, candidate, preference
):
    preference.keyword = "  ELECTRONICS  "

    result = service.process_candidates([candidate])

    assert result == 1


def test_matching_multiple_users(
    service, candidate, preference
):
    second_preference = SimpleNamespace(
        **vars(preference)
    )
    second_preference.user_id = uuid4()

    service.preferences.find_active.return_value = [
        preference,
        second_preference,
    ]

    result = service.process_candidates([candidate])

    assert result == 2

    rows = notification_rows(service)

    assert {row["user_id"] for row in rows} == {
        preference.user_id,
        second_preference.user_id,
    }


def test_multiple_preferences_of_same_user_create_one_row(
    service, candidate, preference
):
    second_preference = SimpleNamespace(
        **vars(preference)
    )
    second_preference.keyword = "Shopee"

    service.preferences.find_active.return_value = [
        preference,
        second_preference,
    ]

    result = service.process_candidates([candidate])

    assert result == 1
    assert len(notification_rows(service)) == 1


def test_no_active_preferences(service, candidate):
    service.preferences.find_active.return_value = []

    result = service.process_candidates([candidate])

    assert result == 0
    assert notification_rows(service) == []


# ============================================================
# 4. Voucher validity
# ============================================================


@pytest.mark.parametrize("status", ["EXPIRED", "INACTIVE"])
def test_inactive_voucher_creates_no_notification(
    service, candidate, voucher, status
):
    voucher.status = status

    result = service.process_candidates([candidate])

    assert result == 0
    assert notification_rows(service) == []


def test_expired_voucher_creates_no_notification(
    service, candidate, voucher
):
    voucher.expiry_date = (
        datetime.now(timezone.utc) - timedelta(days=1)
    )

    result = service.process_candidates([candidate])

    assert result == 0
    assert notification_rows(service) == []


def test_future_voucher_creates_no_notification(
    service, candidate, voucher
):
    voucher.start_date = (
        datetime.now(timezone.utc) + timedelta(days=1)
    )

    result = service.process_candidates([candidate])

    assert result == 0
    assert notification_rows(service) == []


def test_empty_candidates_do_not_query_repositories(service):
    result = service.process_candidates([])

    assert result == 0

    service.preferences.find_active.assert_not_called()
    service.vouchers.find_by_id.assert_not_called()
    service.repository.create_many.assert_not_called()


def test_missing_voucher_raises_lookup_error(
    service, candidate
):
    service.vouchers.find_by_id.return_value = None

    with pytest.raises(LookupError):
        service.process_candidates([candidate])

    service.repository.create_many.assert_not_called()


# ============================================================
# 5. Selecting duplicate vouchers within the same batch
# ============================================================


@pytest.mark.parametrize(
    "old_value,new_value,expected",
    [
        (10, 20, True),
        (20, 10, False),
        (None, 20, True),
        (20, None, False),
        (None, None, True),
        (20, 20, True),
    ],
)
def test_prefer_discount_value(
    old_value, new_value, expected
):
    current = {
        "discount_value": old_value,
        "min_order_value": Decimal("100000"),
    }

    incoming = {
        "discount_value": new_value,
        "min_order_value": Decimal("100000"),
    }

    assert VoucherRepository._prefer(
        incoming, current
    ) is expected


@pytest.mark.parametrize(
    "old_minimum,new_minimum,expected",
    [
        (200000, 100000, True),
        (100000, 200000, False),
        (100000, 100000, True),
    ],
)
def test_prefer_lower_minimum_when_discount_is_equal(
    old_minimum, new_minimum, expected
):
    current = {
        "discount_value": Decimal("20"),
        "min_order_value": Decimal(old_minimum),
    }

    incoming = {
        "discount_value": Decimal("20"),
        "min_order_value": Decimal(new_minimum),
    }

    assert VoucherRepository._prefer(
        incoming, current
    ) is expected


def test_higher_discount_has_priority_over_minimum_order():
    current = {
        "discount_value": Decimal("10"),
        "min_order_value": Decimal("100000"),
    }

    incoming = {
        "discount_value": Decimal("20"),
        "min_order_value": Decimal("300000"),
    }

    assert VoucherRepository._prefer(
        incoming, current
    ) is True