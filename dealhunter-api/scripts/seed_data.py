"""Idempotently seed admin user, platforms, vouchers and notifications."""

from __future__ import annotations

import os
from decimal import Decimal

from sqlalchemy import select
from werkzeug.security import generate_password_hash

from api.extensions import db
from api.factory import create_app
from api.models import (
    Notification,
    Platform,
    User,
    Voucher,
)

ADMIN_EMAIL = "admin@dealhunter.vn"

PLATFORMS = (
    ("Shopee", "shopee", "https://shopee.vn"),
    ("Tiki", "tiki", "https://tiki.vn"),
    ("Lazada", "lazada", "https://www.lazada.vn"),
)


def seed_data() -> None:
    app = create_app()
    flask_app = app
    while not hasattr(flask_app, "app_context"):
        flask_app = flask_app.app

    with flask_app.app_context():
        # ------------------------------------------------------------------
        # Admin
        # ------------------------------------------------------------------
        admin = db.session.scalar(
            select(User).where(User.email == ADMIN_EMAIL)
        )

        if admin is None:
            password = os.getenv("DEALHUNTER_ADMIN_PASSWORD")

            if not password:
                raise RuntimeError(
                    "Set DEALHUNTER_ADMIN_PASSWORD before creating the default admin."
                )

            username_taken = db.session.scalar(
                select(User.id).where(User.username == "admin")
            )

            if username_taken is not None:
                raise RuntimeError(
                    "Username 'admin' is already used by another account."
                )

            admin = User(
                username="admin",
                email=ADMIN_EMAIL,
                password_hash=generate_password_hash(password),
                role="ADMIN",
            )

            db.session.add(admin)

        elif admin.role != "ADMIN":
            raise RuntimeError(
                f"Account {ADMIN_EMAIL} exists but does not have the ADMIN role."
            )

        # ------------------------------------------------------------------
        # Platforms
        # ------------------------------------------------------------------
        platforms_by_slug = {}

        for name, slug, base_url in PLATFORMS:
            platform = db.session.scalar(
                select(Platform).where(Platform.slug == slug)
            )

            if platform is None:
                platform = Platform(
                    name=name,
                    slug=slug,
                    base_url=base_url,
                    status="ACTIVE",
                )

                db.session.add(platform)

            platforms_by_slug[slug] = platform

        db.session.flush()

        # ------------------------------------------------------------------
        # Seed Voucher
        # ------------------------------------------------------------------
        shopee = platforms_by_slug["shopee"]

        voucher = db.session.scalar(
            select(Voucher).where(
                Voucher.platform_id == shopee.id,
                Voucher.dedup_key == "seed:SALE50",
            )
        )

        if voucher is None:
            voucher = Voucher(
                platform_id=shopee.id,
                dedup_key="seed:SALE50",
                source_external_id="AT-SALE50",
                code="SALE50",
                normalized_code="SALE50",
                title="Giảm 50.000đ cho đơn từ 200.000đ",
                description="Voucher seeded for development/testing",
                discount_type="FIXED_AMOUNT",
                discount_value=Decimal("50000.00"),
                min_order_value=Decimal("200000.00"),
                status="ACTIVE",
                discount_version=1,
            )

            db.session.add(voucher)
            db.session.flush()

        # ------------------------------------------------------------------
        # Seed Notification
        # ------------------------------------------------------------------
        notification = db.session.scalar(
            select(Notification).where(
                Notification.user_id == admin.id,
                Notification.voucher_id == voucher.id,
                Notification.event_key == "DEAL_IMPROVED:1",
            )
        )

        if notification is None:
            notification = Notification(
                user_id=admin.id,
                voucher_id=voucher.id,
                notification_type="DEAL_IMPROVED",
                event_key="DEAL_IMPROVED:1",
                old_discount_value=Decimal("30000.00"),
                new_discount_value=Decimal("50000.00"),
                title="Ưu đãi vừa tăng",
                message="Voucher SALE50 đã tăng mức giảm từ 30.000đ lên 50.000đ.",
                is_read=False,
            )

            db.session.add(notification)

        db.session.commit()


if __name__ == "__main__":
    seed_data()