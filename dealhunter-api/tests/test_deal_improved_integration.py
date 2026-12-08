"""PostgreSQL integration tests for voucher improvements and notifications."""

import os
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.engine import make_url

from api.extensions import db
from api.factory import create_app
from api.models import (
    CollectionRun,
    Notification,
    Platform,
    User,
    UserPreference,
    Voucher,
)
from api.services.notification_services import NotificationService
from modules.vouchers.repository import VoucherRepository


# ============================================================
# 1. PostgreSQL test fixtures
# ============================================================


@pytest.fixture
def pg_app():
    database_url = os.getenv("TEST_DATABASE_URL")

    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")

    url = make_url(database_url)

    if url.get_backend_name() != "postgresql":
        pytest.fail("Integration tests require PostgreSQL")

    if url.database != "dealhunter_test":
        pytest.fail("Only dealhunter_test database is allowed")

    api = create_app(
        {
            "TESTING": True,
            "AUTO_CREATE_DB": False,
            "JWT_SECRET_KEY": (
                "test-only-signing-key-at-least-32-bytes-long"
            ),
            "SQLALCHEMY_DATABASE_URI": database_url,
        }
    )

    app = api.app

    with app.app_context():
        database = db.session.execute(
            text("SELECT current_database()")
        ).scalar_one()

        db.session.remove()

        if database != "dealhunter_test":
            pytest.fail("Unsafe database connection")

        if inspect(db.engine).get_table_names():
            pytest.fail(
                "Test database must be empty before running tests"
            )

        db.create_all()

        try:
            yield app
        finally:
            db.session.remove()
            db.drop_all()
            db.engine.dispose()


@pytest.fixture
def seed(pg_app):
    platform_id = uuid4()
    user_id = uuid4()

    platform = Platform(
        id=platform_id,
        name="Shopee",
        slug="shopee",
        status="ACTIVE",
    )

    user = User(
        id=user_id,
        username="integration_user",
        email="integration@example.com",
        password_hash="unused-test-password-hash",
        role="USER",
    )

    db.session.add_all([platform, user])
    db.session.flush()

    preference = UserPreference(
        user_id=user_id,
        platform_id=platform_id,
        keyword="electronics",
        discount_type="PERCENTAGE",
        min_discount=Decimal("0"),
        max_min_order_value=Decimal("500000"),
        is_active=True,
    )

    db.session.add(preference)
    db.session.commit()
    db.session.remove()

    return {
        "platform_id": platform_id,
        "user_id": user_id,
    }


# ============================================================
# 2. Test helpers
# ============================================================


def make_voucher(discount="10", **overrides):
    voucher = {
        "platform_slug": "shopee",
        "dedup_key": "ext:INTEGRATION-001",
        "source_external_id": "INTEGRATION-001",
        "code": "SALE",
        "normalized_code": "SALE",
        "title": "Shopee electronics voucher",
        "description": "Discount for electronics products",
        "discount_type": "PERCENTAGE",
        "discount_value": (
            Decimal(str(discount))
            if discount is not None
            else None
        ),
        "min_order_value": Decimal("100000"),
        "status": "ACTIVE",
    }

    voucher.update(overrides)

    return voucher


def upsert(*vouchers):
    run_id = uuid4()

    run = CollectionRun(
        id=run_id,
        source_type="ACCESSTRADE",
        triggered_by="SCHEDULER",
        status="RUNNING",
    )

    db.session.add(run)
    db.session.commit()
    db.session.remove()

    result = VoucherRepository().upsert_batch(
        run_id,
        list(vouchers),
    )

    db.session.remove()

    return result


def get_voucher():
    voucher = db.session.scalars(
        select(Voucher)
    ).one()

    result = {
        "id": voucher.id,
        "discount_value": voucher.discount_value,
        "discount_version": voucher.discount_version,
        "description": voucher.description,
        "min_order_value": voucher.min_order_value,
        "status": voucher.status,
    }

    db.session.remove()

    return result


def get_notifications():
    rows = db.session.scalars(
        select(Notification)
    ).all()

    result = {
        row.event_key: {
            "user_id": row.user_id,
            "voucher_id": row.voucher_id,
            "notification_type": row.notification_type,
            "old_discount_value": row.old_discount_value,
            "new_discount_value": row.new_discount_value,
            "is_read": row.is_read,
        }
        for row in rows
    }

    # Do not hide duplicate event keys in the dictionary.
    assert len(result) == len(rows)

    db.session.remove()

    return result


# ============================================================
# 3. Voucher insertion and improvement
# ============================================================


def test_new_voucher_starts_at_version_one(seed):
    result = upsert(make_voucher("10"))

    voucher = get_voucher()
    notifications = get_notifications()

    assert result.total_fetched == 1
    assert result.inserted_count == 1
    assert result.updated_count == 0

    assert voucher["discount_version"] == 1
    assert voucher["discount_value"] == Decimal("10")

    assert len(result.notification_candidates) == 1

    candidate = result.notification_candidates[0]

    assert candidate.notification_type == "NEW_MATCH"
    assert candidate.old_discount_value is None

    assert set(notifications) == {"NEW_MATCH"}

    notification = notifications["NEW_MATCH"]

    assert notification["user_id"] == seed["user_id"]
    assert notification["voucher_id"] == voucher["id"]
    assert notification["is_read"] is False


def test_higher_discount_increments_version(seed):
    upsert(make_voucher("10"))

    original = get_voucher()

    result = upsert(make_voucher("20"))

    updated = get_voucher()
    notifications = get_notifications()

    assert result.inserted_count == 0
    assert result.updated_count == 1

    assert updated["id"] == original["id"]
    assert updated["discount_version"] == 2
    assert updated["discount_value"] == Decimal("20")

    assert len(result.notification_candidates) == 1

    candidate = result.notification_candidates[0]

    assert candidate.notification_type == "DEAL_IMPROVED"
    assert candidate.old_discount_value == Decimal("10")
    assert candidate.new_discount_value == Decimal("20")

    assert set(notifications) == {
        "NEW_MATCH",
        "DEAL_IMPROVED:2",
    }

    improved = notifications["DEAL_IMPROVED:2"]

    assert improved["old_discount_value"] == Decimal("10")
    assert improved["new_discount_value"] == Decimal("20")
    assert improved["notification_type"] == "DEAL_IMPROVED"
    assert improved["user_id"] == seed["user_id"]


def test_fixed_amount_improvement(seed):
    preference = db.session.scalars(
        select(UserPreference)
    ).one()

    preference.discount_type = "FIXED_AMOUNT"

    db.session.commit()
    db.session.remove()

    upsert(
        make_voucher(
            "30000",
            discount_type="FIXED_AMOUNT",
        )
    )

    result = upsert(
        make_voucher(
            "50000",
            discount_type="FIXED_AMOUNT",
        )
    )

    voucher = get_voucher()

    assert voucher["discount_version"] == 2
    assert voucher["discount_value"] == Decimal("50000")

    assert len(result.notification_candidates) == 1

    candidate = result.notification_candidates[0]

    assert candidate.notification_type == "DEAL_IMPROVED"
    assert candidate.old_discount_value == Decimal("30000")
    assert candidate.new_discount_value == Decimal("50000")

    assert "DEAL_IMPROVED:2" in get_notifications()


# ============================================================
# 4. Updates that are not improvements
# ============================================================


@pytest.mark.parametrize(
    "old_discount,new_discount",
    [
        ("20", "20"),
        ("20", "10"),
        ("20", None),
        (None, None),
    ],
)
def test_non_improvement_keeps_discount_version(
    seed, old_discount, new_discount
):
    upsert(make_voucher(old_discount))

    result = upsert(make_voucher(new_discount))

    voucher = get_voucher()

    assert voucher["discount_version"] == 1
    assert result.inserted_count == 0
    assert result.updated_count == 1
    assert result.notification_candidates == []

    expected = (
        Decimal(new_discount)
        if new_discount is not None
        else None
    )

    assert voucher["discount_value"] == expected

    assert not any(
        key.startswith("DEAL_IMPROVED:")
        for key in get_notifications()
    )


def test_null_to_known_discount_is_improvement(seed):
    upsert(make_voucher(None))

    result = upsert(make_voucher("20"))

    voucher = get_voucher()

    assert voucher["discount_version"] == 2
    assert voucher["discount_value"] == Decimal("20")

    assert len(result.notification_candidates) == 1

    candidate = result.notification_candidates[0]

    assert candidate.notification_type == "DEAL_IMPROVED"
    assert candidate.old_discount_value is None
    assert candidate.new_discount_value == Decimal("20")

    assert "DEAL_IMPROVED:2" in get_notifications()


def test_description_change_is_not_improvement(seed):
    upsert(make_voucher("20"))

    result = upsert(
        make_voucher(
            "20",
            description="Updated voucher description",
        )
    )

    voucher = get_voucher()

    assert voucher["discount_version"] == 1
    assert voucher["description"] == "Updated voucher description"

    assert result.notification_candidates == []
    assert set(get_notifications()) == {"NEW_MATCH"}


def test_lower_minimum_does_not_increment_version(seed):
    upsert(make_voucher("20"))

    result = upsert(
        make_voucher(
            "20",
            min_order_value=Decimal("50000"),
        )
    )

    voucher = get_voucher()

    assert voucher["discount_version"] == 1
    assert voucher["min_order_value"] == Decimal("50000")

    assert result.notification_candidates == []
    assert set(get_notifications()) == {"NEW_MATCH"}


# ============================================================
# 5. Version history and idempotency
# ============================================================


def test_multiple_improvements_increment_versions(seed):
    upsert(make_voucher("10"))
    upsert(make_voucher("20"))
    upsert(make_voucher("30"))

    voucher = get_voucher()

    assert voucher["discount_version"] == 3
    assert voucher["discount_value"] == Decimal("30")

    assert set(get_notifications()) == {
        "NEW_MATCH",
        "DEAL_IMPROVED:2",
        "DEAL_IMPROVED:3",
    }


def test_repeated_collection_does_not_duplicate_events(seed):
    upsert(make_voucher("10"))
    upsert(make_voucher("20"))

    for _ in range(3):
        result = upsert(make_voucher("20"))

        assert result.notification_candidates == []

    voucher = get_voucher()

    assert voucher["discount_version"] == 2

    assert set(get_notifications()) == {
        "NEW_MATCH",
        "DEAL_IMPROVED:2",
    }


def test_replaying_same_candidate_does_not_duplicate_notification(
    seed,
):
    upsert(make_voucher("10"))

    result = upsert(make_voucher("20"))

    candidate = result.notification_candidates[0]

    # Replay the same notification candidate.
    with db.session.begin():
        inserted = NotificationService().process_candidates(
            [candidate]
        )

    db.session.remove()

    assert inserted == 0

    assert set(get_notifications()) == {
        "NEW_MATCH",
        "DEAL_IMPROVED:2",
    }


# ============================================================
# 6. Deduplication and voucher status
# ============================================================


def test_batch_duplicates_keep_highest_discount(seed):
    result = upsert(
        make_voucher("10"),
        make_voucher("30"),
        make_voucher("20"),
    )

    voucher = get_voucher()

    assert result.total_fetched == 3
    assert result.inserted_count == 1
    assert result.updated_count == 0

    assert voucher["discount_value"] == Decimal("30")
    assert voucher["discount_version"] == 1

    assert set(get_notifications()) == {"NEW_MATCH"}


def test_inactive_voucher_is_not_overwritten(seed):
    upsert(make_voucher("10"))

    voucher = db.session.scalars(
        select(Voucher)
    ).one()

    voucher.status = "INACTIVE"

    db.session.commit()
    db.session.remove()

    result = upsert(make_voucher("30"))

    voucher = get_voucher()

    assert result.inserted_count == 0
    assert result.updated_count == 0
    assert result.notification_candidates == []

    assert voucher["status"] == "INACTIVE"
    assert voucher["discount_value"] == Decimal("10")
    assert voucher["discount_version"] == 1

    assert set(get_notifications()) == {"NEW_MATCH"}


def test_non_matching_user_receives_no_notification(seed):
    preference = db.session.scalars(
        select(UserPreference)
    ).one()

    preference.keyword = "fashion"

    db.session.commit()
    db.session.remove()

    upsert(make_voucher("10"))

    result = upsert(make_voucher("20"))

    voucher = get_voucher()

    assert voucher["discount_version"] == 2
    assert len(result.notification_candidates) == 1

    assert result.notification_candidates[0].notification_type == (
        "DEAL_IMPROVED"
    )

    assert get_notifications() == {}