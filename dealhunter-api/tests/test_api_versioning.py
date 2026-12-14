"""Regression and integration tests for voucher API versioning."""

import sys
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import event


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from api.factory import create_app
from api.extensions import db
from api.models import Platform, Voucher


V1 = "/api/v1/vouchers"
V2 = "/api/v2/vouchers"
KEYWORD = "VERSIONTEST"


@pytest.fixture
def app():
    application = create_app({
        "TESTING": True,
        "SECRET_KEY": "versioning-test-secret",
        "JWT_SECRET_KEY": "versioning-test-jwt-secret",
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "AUTO_CREATE_DB": True,
        "RATELIMIT_ENABLED": True,
        "RATELIMIT_STORAGE_URI": "memory://",
    })

    with application.app.app_context():
        platform = Platform(
            id=uuid.uuid4(),
            name="Test Shopee",
            slug="test-shopee",
            status="ACTIVE",
        )

        db.session.add(platform)
        db.session.flush()

        now = datetime.now(timezone.utc)

        for i in range(1, 13):
            created_at = now - timedelta(
                minutes=(i - 1) // 4
            )

            db.session.add(Voucher(
                id=uuid.UUID(int=i),
                platform_id=platform.id,
                dedup_key=f"version-test-{i}",
                code=f"{KEYWORD}{i:03d}",
                normalized_code=f"{KEYWORD}{i:03d}",
                title=f"{KEYWORD} Voucher {i}",
                discount_type="FIXED_AMOUNT",
                discount_value=Decimal(i * 10000),
                min_order_value=Decimal("200000"),
                status="ACTIVE",
                discount_version=1,
                created_at=created_at,
                updated_at=created_at,
                start_date=now,
                expiry_date=now + timedelta(days=30),
            ))

        db.session.commit()

    yield application

    with application.app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    with app.test_client() as test_client:
        yield test_client


def first_page(client):
    response = client.get(
        V2,
        params={"q": KEYWORD, "limit": 5},
    )

    assert response.status_code == 200

    return response.json()


def test_v1_backward_compatibility(client):
    response = client.get(
        V1,
        params={
            "q": KEYWORD,
            "page": 1,
            "page_size": 5,
        },
    )

    assert response.status_code == 200

    body = response.json()

    assert body["success"] is True
    assert len(body["data"]) == 5
    assert body["meta"]["page"] == 1
    assert body["meta"]["page_size"] == 5
    assert body["meta"]["total"] == 12


def test_v2_first_page(client):
    body = first_page(client)

    assert body["success"] is True
    assert len(body["data"]) == 5
    assert body["meta"]["limit"] == 5
    assert body["meta"]["has_more"] is True
    assert body["meta"]["next_cursor"]

    assert "page" not in body["meta"]
    assert "page_size" not in body["meta"]
    assert "total" not in body["meta"]


def test_v2_all_pages(client):
    cursor = None
    records = []
    page_sizes = []

    for _ in range(3):
        params = {
            "q": KEYWORD,
            "limit": 5,
        }

        if cursor:
            params["cursor"] = cursor

        response = client.get(V2, params=params)

        assert response.status_code == 200

        body = response.json()
        items = body["data"]
        meta = body["meta"]

        page_sizes.append(len(items))
        records.extend(items)

        cursor = meta["next_cursor"]

        if not meta["has_more"]:
            break

        assert cursor

    assert page_sizes == [5, 5, 2]
    assert len(records) == 12

    ids = [item["id"] for item in records]

    assert len(set(ids)) == 12

    expected_ids = {
        str(uuid.UUID(int=i))
        for i in range(1, 13)
    }

    assert set(ids) == expected_ids
    assert cursor is None
    assert meta["has_more"] is False

    positions = [
        (
            datetime.fromisoformat(item["created_at"]),
            uuid.UUID(item["id"]),
        )
        for item in records
    ]

    assert positions == sorted(
        positions, reverse=True
    )


def test_v2_uuid_tie_breaker(client):
    body = first_page(client)

    ids = [
        uuid.UUID(item["id"]).int
        for item in body["data"]
    ]

    assert ids == [4, 3, 2, 1, 8]

    response = client.get(
        V2,
        params={
            "q": KEYWORD,
            "limit": 5,
            "cursor": body["meta"]["next_cursor"],
        },
    )

    assert response.status_code == 200

    ids = [
        uuid.UUID(item["id"]).int
        for item in response.json()["data"]
    ]

    assert ids == [7, 6, 5, 12, 11]


def test_v2_invalid_cursor(client):
    response = client.get(
        V2,
        params={"cursor": "invalid"},
    )

    assert response.status_code == 400
    assert response.json()["code"] == "BAD_REQUEST"


def test_v2_tampered_cursor(client):
    cursor = first_page(client)["meta"]["next_cursor"]

    payload, signature = cursor.rsplit(".", 1)

    replacement = (
        "A" if signature[0] != "A" else "B"
    )

    tampered = (
        f"{payload}.{replacement}{signature[1:]}"
    )

    response = client.get(
        V2,
        params={
            "q": KEYWORD,
            "limit": 5,
            "cursor": tampered,
        },
    )

    assert response.status_code == 400


def test_v2_cursor_filter_mismatch(client):
    cursor = first_page(client)["meta"]["next_cursor"]

    response = client.get(
        V2,
        params={
            "q": KEYWORD,
            "status": "ALL",
            "limit": 5,
            "cursor": cursor,
        },
    )

    assert response.status_code == 400


def test_v2_rejects_legacy_parameters(client):
    response = client.get(
        V2,
        params={"page": 1, "page_size": 5},
    )

    assert response.status_code == 422


@pytest.mark.parametrize("limit", [0, -1, 101])
def test_v2_invalid_limit(client, limit):
    response = client.get(
        V2,
        params={"limit": limit},
    )

    assert response.status_code == 400


def test_v2_empty_result(client):
    response = client.get(
        V2,
        params={
            "q": "NO_MATCH_VERSION_TEST",
            "limit": 5,
        },
    )

    assert response.status_code == 200

    body = response.json()

    assert body["data"] == []
    assert body["meta"]["has_more"] is False
    assert body["meta"]["next_cursor"] is None


def test_v2_exact_page_size(client):
    response = client.get(
        V2,
        params={"q": KEYWORD, "limit": 12},
    )

    assert response.status_code == 200

    body = response.json()

    assert len(body["data"]) == 12
    assert body["meta"]["has_more"] is False
    assert body["meta"]["next_cursor"] is None


def test_v2_discount_filter(client):
    response = client.get(
        V2,
        params={
            "q": KEYWORD,
            "min_discount": 100000,
            "limit": 10,
        },
    )

    assert response.status_code == 200

    items = response.json()["data"]

    assert len(items) == 3

    assert all(
        item["discount_value"] >= 100000
        for item in items
    )


def test_v2_no_count_query(app, client):
    statements = []

    with app.app.app_context():
        engine = db.engine

    def capture(
        conn, cursor, statement,
        parameters, context, executemany,
    ):
        statements.append(statement.upper())

    event.listen(
        engine,
        "before_cursor_execute",
        capture,
    )

    try:
        response = client.get(
            V2,
            params={"q": KEYWORD, "limit": 5},
        )

        assert response.status_code == 200

    finally:
        event.remove(
            engine,
            "before_cursor_execute",
            capture,
        )

    assert any(
        "SELECT" in sql and "VOUCHERS" in sql
        for sql in statements
    )

    assert not any(
        "COUNT(" in sql
        for sql in statements
    )


def test_v2_openapi_specification(client):
    response = client.get(
        "/api/v2/openapi.json"
    )

    assert response.status_code == 200

    spec = response.json()

    assert "/vouchers" in spec["paths"]

    operation = spec["paths"]["/vouchers"]["get"]

    parameters = {
        parameter["name"]
        for parameter in operation["parameters"]
    }

    assert "cursor" in parameters
    assert "limit" in parameters

    assert "page" not in parameters
    assert "page_size" not in parameters