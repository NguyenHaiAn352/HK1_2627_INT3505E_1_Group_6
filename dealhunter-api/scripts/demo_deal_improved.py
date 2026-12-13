"""Live defense demo script for DEAL_IMPROVED notification when a voucher's discount increases."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete, select

from api.extensions import db
from api.factory import create_app
from api.models import Notification, Platform, User, Voucher
from api.models.user_voucher import UserSavedVoucher
from api.services.notification_services import NotificationService
from modules.vouchers.repository import NotificationCandidate

DEMO_EMAIL = "demo_member2@dealhunter.vn"
DEMO_DEDUP_KEY = "demo:DEAL_IMPROVED_01"


def reset_demo() -> None:
    user = db.session.scalar(select(User).where(User.email == DEMO_EMAIL))
    voucher = db.session.scalar(select(Voucher).where(Voucher.dedup_key == DEMO_DEDUP_KEY))
    if user is not None:
        db.session.execute(delete(Notification).where(Notification.user_id == user.id))
        db.session.execute(delete(UserSavedVoucher).where(UserSavedVoucher.user_id == user.id))
    if voucher is not None:
        db.session.delete(voucher)
    db.session.commit()
    print("Reset demo DEAL_IMPROVED data.")


def run_demo() -> None:
    platform = db.session.scalar(select(Platform).where(Platform.slug == "shopee"))
    if platform is None:
        platform = Platform(
            name="Shopee", slug="shopee", base_url="https://shopee.vn", status="ACTIVE"
        )
        db.session.add(platform)
        db.session.flush()

    user = db.session.scalar(select(User).where(User.email == DEMO_EMAIL))
    if user is None:
        user = User(
            username="demo_member2",
            email=DEMO_EMAIL,
            display_name="Demo Bảo Vệ",
            role="USER",
        )
        db.session.add(user)
        db.session.flush()

    voucher = db.session.scalar(
        select(Voucher).where(
            Voucher.platform_id == platform.id,
            Voucher.dedup_key == DEMO_DEDUP_KEY,
        )
    )
    if voucher is None:
        voucher = Voucher(
            platform_id=platform.id,
            dedup_key=DEMO_DEDUP_KEY,
            code="DEALHOT35",
            normalized_code="DEALHOT35",
            title="[Demo Bảo Vệ] Giảm giá thiết bị điện tử",
            description="Voucher demo kịch bản DEAL_IMPROVED",
            category_name="Điện tử",
            discount_type="PERCENTAGE",
            discount_value=Decimal("15.00"),
            min_order_value=Decimal("100000.00"),
            max_discount=Decimal("50000.00"),
            status="ACTIVE",
            discount_version=0,
            expiry_date=datetime.now(timezone.utc) + timedelta(days=7),
        )
        db.session.add(voucher)
        db.session.flush()

    saved = db.session.scalar(
        select(UserSavedVoucher).where(
            UserSavedVoucher.user_id == user.id,
            UserSavedVoucher.voucher_id == voucher.id,
        )
    )
    if saved is None:
        db.session.add(UserSavedVoucher(user_id=user.id, voucher_id=voucher.id))
        db.session.flush()

    print(
        f"[TRƯỚC CẬP NHẬT] Voucher {voucher.code}: "
        f"discount_value={voucher.discount_value}%, discount_version={voucher.discount_version}"
    )

    # Simulate deal improvement: 15% -> 35%, bump discount_version
    old_discount = voucher.discount_value
    voucher.discount_value = Decimal("35.00")
    voucher.max_discount = Decimal("100000.00")
    voucher.discount_version += 1
    db.session.flush()

    candidate = NotificationCandidate(
        voucher_id=voucher.id,
        platform_id=platform.id,
        notification_type="DEAL_IMPROVED",
        old_discount_value=old_discount,
        new_discount_value=voucher.discount_value,
    )
    created_count = NotificationService().process_candidates([candidate])
    db.session.commit()

    print(
        f"[SAU CẬP NHẬT]   Voucher {voucher.code}: "
        f"discount_value={voucher.discount_value}%, discount_version={voucher.discount_version}"
    )
    print(f"[THÔNG BÁO]     Đã tạo {created_count} notification DEAL_IMPROVED:")
    notifs = db.session.scalars(
        select(Notification).where(Notification.user_id == user.id)
    ).all()
    for notif in notifs:
        print(f"  - id={notif.id} | type={notif.notification_type} | event_key={notif.event_key} | title={notif.title}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="Reset demo data before running.")
    args = parser.parse_args()

    app = create_app({"AUTO_CREATE_DB": False}).app
    with app.app_context():
        if args.reset:
            reset_demo()
        run_demo()


if __name__ == "__main__":
    main()
