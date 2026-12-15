from datetime import timedelta
from uuid import uuid4

import pytest
from flask import Flask
from flask_jwt_extended import create_access_token

from api.exceptions import ApiError
from api.extensions import db, jwt
from api.models import User
from api.services.billing_service import BillingService


@pytest.fixture
def app():
    app = Flask(__name__)
    app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        JWT_SECRET_KEY="billing-test-secret-key-at-least-32-chars",
        JWT_ACCESS_TOKEN_EXPIRES=timedelta(minutes=15),
    )
    db.init_app(app)
    jwt.init_app(app)
    app.extensions["billing_service"] = BillingService()
    with app.app_context():
        db.create_all()
        app.extensions["billing_service"].ensure_default_plans()
    return app


@pytest.fixture
def user(app):
    with app.app_context():
        account = User(
            id=uuid4(),
            username="billing-user",
            email="billing@example.com",
            password_hash="hash",
            role="USER",
        )
        db.session.add(account)
        db.session.commit()
        return str(account.id)


def token(app, user_id):
    with app.app_context():
        return create_access_token(identity=user_id)


def test_default_plans_and_free_subscription(app, user):
    billing = app.extensions["billing_service"]
    with app.app_context():
        plans = billing.list_plans()
        assert [plan["code"] for plan in plans] == ["FREE", "DEVELOPER", "PRO"]

        subscription, plan = billing.get_or_create_subscription(user)
        assert subscription["status"] == "ACTIVE"
        assert subscription["plan"]["code"] == "FREE"
        assert subscription["sandbox"] is True
        assert plan.monthly_quota == 1000


def test_subscribe_cancel_and_usage(app, user):
    billing = app.extensions["billing_service"]
    with app.app_context():
        subscription = billing.subscribe(user, "PRO")
        assert subscription["plan"]["code"] == "PRO"
        assert subscription["sandbox"] is True
        assert subscription["status"] == "ACTIVE"

        for _ in range(3):
            billing.record_successful_request(user)
        usage = billing.usage(user)
        assert usage["request_count"] == 3
        assert usage["remaining"] == 99997

        canceled = billing.cancel(user)
        assert canceled["status"] == "CANCELED"


def test_quota_exceeded(app, user, monkeypatch):
    billing = app.extensions["billing_service"]
    with app.app_context():
        subscription, plan = billing.get_or_create_subscription(user)
        monkeypatch.setattr(plan, "monthly_quota", 0)

        with pytest.raises(ApiError) as exc:
            billing.check_quota(user)
        assert exc.value.status == 429
        assert exc.value.code.value == "QUOTA_EXCEEDED"
