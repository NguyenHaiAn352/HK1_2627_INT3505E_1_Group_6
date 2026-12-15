"""Subscription and usage metering for the public API."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from flask import current_app
from sqlalchemy import inspect, select

from api.database.connection import get_session
from api.exceptions import ApiError, ErrorCode
from api.extensions import db
from api.models import ApiPlan, ApiSubscription, ApiUsage, User


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _period_start(now: datetime) -> datetime:
    return now.astimezone(timezone.utc).replace(
        day=1,
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )


class BillingService:
    DEFAULT_PLANS = (
        ("FREE", "Free", 1000, 30, "0.00"),
        ("DEVELOPER", "Developer", 10000, 120, "490000.00"),
        ("PRO", "Pro", 100000, 300, "1990000.00"),
    )

    def ensure_default_plans(self) -> None:
        session = get_session()
        if db.engine is None or "api_plans" not in inspect(db.engine).get_table_names():
            return
        for code, name, quota, rpm, price in self.DEFAULT_PLANS:
            plan = session.scalar(select(ApiPlan).where(ApiPlan.code == code))
            if plan is None:
                session.add(
                    ApiPlan(
                        code=code,
                        name=name,
                        monthly_quota=quota,
                        requests_per_minute=rpm,
                        price_monthly=price,
                        currency="VND",
                        active=True,
                    )
                )
        session.commit()

    def list_plans(self) -> list[dict]:
        plans = get_session().scalars(
            select(ApiPlan).where(ApiPlan.active.is_(True)).order_by(ApiPlan.price_monthly)
        ).all()
        return [self._plan_data(plan) for plan in plans]

    def get_or_create_subscription(self, user_id) -> tuple[dict, ApiPlan]:
        session = get_session()
        user_uuid = uuid.UUID(str(user_id))
        subscription = session.scalar(
            select(ApiSubscription).where(ApiSubscription.user_id == user_uuid)
        )
        if subscription is None:
            plan = session.scalar(select(ApiPlan).where(ApiPlan.code == "FREE"))
            if plan is None:
                self.ensure_default_plans()
                plan = session.scalar(select(ApiPlan).where(ApiPlan.code == "FREE"))
            subscription = ApiSubscription(
                user_id=user_uuid,
                plan_id=plan.id,
                status="ACTIVE",
                provider="SANDBOX",
                started_at=_utcnow(),
            )
            session.add(subscription)
            session.commit()
        else:
            plan = session.get(ApiPlan, subscription.plan_id)
        if subscription.status != "ACTIVE" or plan is None:
            plan = session.scalar(select(ApiPlan).where(ApiPlan.code == "FREE"))
            subscription.plan_id = plan.id
            subscription.status = "ACTIVE"
            session.commit()
        return self._subscription_data(subscription, plan), plan

    def subscribe(self, user_id, plan_code: str) -> dict:
        session = get_session()
        user_uuid = uuid.UUID(str(user_id))
        plan = session.scalar(
            select(ApiPlan).where(
                ApiPlan.code == plan_code.upper(),
                ApiPlan.active.is_(True),
            )
        )
        if plan is None:
            raise ApiError(ErrorCode.NOT_FOUND, "API plan không tồn tại.")
        subscription = session.scalar(
            select(ApiSubscription).where(ApiSubscription.user_id == user_uuid)
        )
        if subscription is None:
            subscription = ApiSubscription(
                user_id=user_uuid,
                plan_id=plan.id,
                status="ACTIVE",
                provider="SANDBOX",
                provider_subscription_id=f"sandbox-{uuid.uuid4()}",
                started_at=_utcnow(),
            )
            session.add(subscription)
        else:
            subscription.plan_id = plan.id
            subscription.status = "ACTIVE"
            subscription.provider = "SANDBOX"
            subscription.provider_subscription_id = (
                f"sandbox-{uuid.uuid4()}"
            )
            subscription.started_at = _utcnow()
            subscription.ends_at = None
        session.commit()
        return self._subscription_data(subscription, plan)

    def cancel(self, user_id) -> dict:
        session = get_session()
        user_uuid = uuid.UUID(str(user_id))
        subscription = session.scalar(
            select(ApiSubscription).where(ApiSubscription.user_id == user_uuid)
        )
        if subscription is None:
            raise ApiError(ErrorCode.NOT_FOUND, "Subscription không tồn tại.")
        subscription.status = "CANCELED"
        subscription.ends_at = _utcnow()
        session.commit()
        plan = session.get(ApiPlan, subscription.plan_id)
        return self._subscription_data(subscription, plan)

    def usage(self, user_id) -> dict:
        session = get_session()
        now = _utcnow()
        period = _period_start(now)
        subscription, plan = self.get_or_create_subscription(user_id)
        usage = session.scalar(
            select(ApiUsage).where(
                ApiUsage.user_id == uuid.UUID(str(user_id)),
                ApiUsage.period_start == period,
            )
        )
        request_count = usage.request_count if usage is not None else 0
        return {
            "period_start": period,
            "period_end": datetime(
                now.year + (1 if now.month == 12 else 0),
                1 if now.month == 12 else now.month + 1,
                1,
                tzinfo=timezone.utc,
            ),
            "plan": subscription["plan"],
            "request_count": request_count,
            "monthly_quota": plan.monthly_quota,
            "remaining": max(plan.monthly_quota - request_count, 0),
        }

    def check_quota(self, user_id) -> dict:
        session = get_session()
        subscription, plan = self.get_or_create_subscription(user_id)
        now = _utcnow()
        period = _period_start(now)
        usage = session.scalar(
            select(ApiUsage).where(
                ApiUsage.user_id == uuid.UUID(str(user_id)),
                ApiUsage.period_start == period,
            )
        )
        count = usage.request_count if usage is not None else 0
        if count >= plan.monthly_quota:
            raise ApiError(
                ErrorCode.QUOTA_EXCEEDED,
                "Đã vượt quota API theo tháng của gói đăng ký.",
            )
        return {"plan": plan, "subscription": subscription}

    def record_successful_request(self, user_id) -> None:
        session = get_session()
        now = _utcnow()
        period = _period_start(now)
        user_uuid = uuid.UUID(str(user_id))
        usage = session.scalar(
            select(ApiUsage).where(
                ApiUsage.user_id == user_uuid,
                ApiUsage.period_start == period,
            )
        )
        if usage is None:
            usage = ApiUsage(
                user_id=user_uuid,
                period_start=period,
                request_count=1,
            )
            session.add(usage)
        else:
            usage.request_count += 1
        session.commit()

    @staticmethod
    def _plan_data(plan: ApiPlan) -> dict:
        return {
            "code": plan.code,
            "name": plan.name,
            "monthly_quota": plan.monthly_quota,
            "requests_per_minute": plan.requests_per_minute,
            "price_monthly": float(plan.price_monthly),
            "currency": plan.currency,
        }

    def _subscription_data(self, subscription: ApiSubscription, plan: ApiPlan) -> dict:
        return {
            "id": str(subscription.id),
            "status": subscription.status,
            "provider": subscription.provider,
            "sandbox": subscription.provider == "SANDBOX",
            "started_at": subscription.started_at,
            "ends_at": subscription.ends_at,
            "plan": self._plan_data(plan),
        }
