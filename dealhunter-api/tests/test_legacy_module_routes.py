from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import pytest
from flask import Flask
from flask_jwt_extended import create_access_token

from api.extensions import db, jwt
from api.models import Platform, User, Voucher
from modules.collection_jobs.routes import collection_jobs_bp
from modules.platforms.routes import platforms_bp
from modules.vouchers.repository import UpsertBatchResult
from modules.vouchers.routes import vouchers_bp


@pytest.fixture
def app():
    app = Flask(__name__)
    app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        JWT_SECRET_KEY="legacy-route-test-secret-at-least-32-chars",
        JWT_ACCESS_TOKEN_EXPIRES=timedelta(minutes=15),
    )
    db.init_app(app)
    jwt.init_app(app)
    app.register_blueprint(platforms_bp)
    app.register_blueprint(vouchers_bp)
    app.register_blueprint(collection_jobs_bp)
    with app.app_context():
        db.create_all()
    return app


@pytest.fixture
def seed(app):
    with app.app_context():
        admin = User(
            id=uuid4(),
            username="admin",
            email="admin@example.com",
            password_hash="hash",
            role="ADMIN",
        )
        user = User(
            id=uuid4(),
            username="user",
            email="user@example.com",
            password_hash="hash",
            role="USER",
        )
        platform = Platform(
            id=uuid4(),
            name="Shopee",
            slug="shopee",
            status="ACTIVE",
        )
        voucher = Voucher(
            id=uuid4(),
            platform_id=platform.id,
            dedup_key="shopee-1",
            code="SAVE50",
            normalized_code="SAVE50",
            title="Save 50K",
            discount_type="FIXED_AMOUNT",
            discount_value=Decimal("50000"),
            min_order_value=Decimal("100000"),
            status="ACTIVE",
        )
        db.session.add_all([admin, user, platform, voucher])
        db.session.commit()
        return {
            "admin": str(admin.id),
            "user": str(user.id),
            "platform": str(platform.id),
            "voucher": str(voucher.id),
        }


def auth_headers(app, subject):
    with app.app_context():
        token = create_access_token(identity=subject)
    return {"Authorization": f"Bearer {token}"}


def test_platform_list_get_create_patch(app, seed):
    client = app.test_client()

    response = client.get("/api/v1/platforms")
    assert response.status_code == 200
    assert response.json["data"][0]["slug"] == "shopee"

    response = client.get("/api/v1/platforms?status=INACTIVE")
    assert response.status_code == 200
    assert response.json["data"] == []

    response = client.get("/api/v1/platforms?status=UNKNOWN")
    assert response.status_code == 400

    response = client.get(f"/api/v1/platforms/{seed['platform']}")
    assert response.status_code == 200

    response = client.get("/api/v1/platforms/not-a-uuid")
    assert response.status_code == 400

    response = client.get("/api/v1/platforms/" + str(uuid4()))
    assert response.status_code == 404

    response = client.post(
        "/api/v1/platforms",
        json={"name": "Lazada", "slug": "lazada"},
        headers=auth_headers(app, seed["user"]),
    )
    assert response.status_code == 403

    response = client.post(
        "/api/v1/platforms",
        json={"name": "Lazada", "slug": "lazada"},
        headers=auth_headers(app, seed["admin"]),
    )
    assert response.status_code == 201

    response = client.patch(
        f"/api/v1/platforms/{seed['platform']}",
        json={"status": "INACTIVE"},
        headers=auth_headers(app, seed["admin"]),
    )
    assert response.status_code == 200
    assert response.json["data"]["status"] == "INACTIVE"


def test_platform_validation_branches(app, seed):
    client = app.test_client()
    headers = auth_headers(app, seed["admin"])

    assert client.post(
        "/api/v1/platforms",
        data="not-json",
        content_type="text/plain",
        headers=headers,
    ).status_code == 415
    assert client.post(
        "/api/v1/platforms",
        json=[],
        headers=headers,
    ).status_code == 400
    assert client.post(
        "/api/v1/platforms",
        json={"name": "Missing slug"},
        headers=headers,
    ).status_code == 422
    assert client.post(
        "/api/v1/platforms",
        json={"name": "Bad", "slug": "bad", "unknown": True},
        headers=headers,
    ).status_code == 422
    assert client.patch(
        "/api/v1/platforms/not-a-uuid",
        json={"name": "Bad"},
        headers=headers,
    ).status_code == 400
    assert client.patch(
        f"/api/v1/platforms/{seed['platform']}",
        json={},
        headers=headers,
    ).status_code == 422


def test_voucher_list_filters_validation_and_detail(app, seed):
    client = app.test_client()

    response = client.get("/api/v1/vouchers")
    assert response.status_code == 200
    assert response.json["meta"]["total"] == 1

    assert client.get("/api/v1/vouchers?page=abc").status_code == 400
    assert client.get("/api/v1/vouchers?page=0").status_code == 400
    assert client.get("/api/v1/vouchers?status=UNKNOWN").status_code == 400
    assert client.get("/api/v1/vouchers?discount_type=UNKNOWN").status_code == 400
    assert client.get("/api/v1/vouchers?platform_id=bad").status_code == 400

    response = client.get(
        "/api/v1/vouchers?status=ACTIVE&discount_type=FIXED_AMOUNT&q=Save&page_size=10"
    )
    assert response.status_code == 200
    assert len(response.json["data"]) == 1

    assert client.get(f"/api/v1/vouchers/{seed['voucher']}").status_code == 200
    assert client.get("/api/v1/vouchers/not-a-uuid").status_code == 400
    assert client.get(f"/api/v1/vouchers/{uuid4()}").status_code == 404


def test_voucher_patch_and_deactivate(app, seed):
    client = app.test_client()
    user_headers = auth_headers(app, seed["user"])
    admin_headers = auth_headers(app, seed["admin"])

    response = client.patch(
        f"/api/v1/vouchers/{seed['voucher']}",
        json={"discount_value": "75000"},
        headers=user_headers,
    )
    assert response.status_code == 403

    response = client.patch(
        f"/api/v1/vouchers/{seed['voucher']}",
        json={
            "code": " SAVE100 ",
            "discount_value": "75000",
            "min_order_value": "150000",
            "percentage_used": 20,
            "expiry_date": "2027-01-31",
            "source_url": "https://example.com/deal",
            "status": "ACTIVE",
        },
        headers=admin_headers,
    )
    assert response.status_code == 200
    assert response.json["data"]["normalized_code"] == "SAVE100"
    assert response.json["data"]["discount_version"] == 1

    assert client.patch(
        f"/api/v1/vouchers/{seed['voucher']}",
        json={"percentage_used": 101},
        headers=admin_headers,
    ).status_code == 422
    assert client.patch(
        f"/api/v1/vouchers/{seed['voucher']}",
        json={"source_url": "ftp://example.com"},
        headers=admin_headers,
    ).status_code == 422
    assert client.patch(
        f"/api/v1/vouchers/{seed['voucher']}",
        json={},
        headers=admin_headers,
    ).status_code == 422

    response = client.delete(
        f"/api/v1/vouchers/{seed['voucher']}",
        headers=admin_headers,
    )
    assert response.status_code == 200
    assert response.json["data"]["status"] == "INACTIVE"


def test_collection_sync_success(app, seed):
    client = app.test_client()
    headers = auth_headers(app, seed["admin"])

    with patch(
        "modules.collection_jobs.routes.AccesstradeAPICollector"
    ) as collector_cls, patch(
        "modules.collection_jobs.routes.VoucherNormalizer"
    ) as normalizer_cls, patch(
        "modules.collection_jobs.routes.VoucherRepository"
    ) as repository_cls:
        collector_cls.return_value.fetch_flattened.return_value = [
            {"platform": "shopee"}
        ]
        normalizer_cls.return_value.normalize.return_value = {
            "platform_slug": "shopee",
            "dedup_key": "deal-1",
        }
        repository_cls.return_value.upsert_batch.return_value = UpsertBatchResult(
            total_fetched=1,
            inserted_count=1,
            updated_count=0,
            notification_candidates=[],
        )

        response = client.post(
            "/api/v1/collection-jobs/sync-now",
            headers=headers,
        )
    assert response.status_code == 200
    assert response.json["data"]["total_fetched"] == 1


def test_collection_sync_upstream_and_forbidden(app, seed):
    client = app.test_client()

    response = client.post(
        "/api/v1/collection-jobs/sync-now",
        headers=auth_headers(app, seed["user"]),
    )
    assert response.status_code == 403

    with patch(
        "modules.collection_jobs.routes.AccesstradeAPICollector"
    ) as collector_cls:
        from modules.collectors.accesstrade_collector import AccessTradeAPIError

        collector_cls.return_value.fetch_flattened.side_effect = AccessTradeAPIError(
            "upstream unavailable"
        )
        response = client.post(
            "/api/v1/collection-jobs/sync-now",
            headers=auth_headers(app, seed["admin"]),
        )
    assert response.status_code == 502
