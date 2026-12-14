"""Seed isolated voucher data for API versioning demonstrations."""

import argparse
import sys
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select, delete, func


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from api.factory import create_app
from api.extensions import db
from api.models import Voucher, Platform


PREFIX = "demo-api-v2-"
KEYWORD = "W15CURSORDEMO"
TOTAL = 12


def seed():
    platform = db.session.scalars(
        select(Platform).where(
            Platform.slug == "shopee"
        )
    ).first()

    if platform is None:
        raise RuntimeError("Shopee platform not found.")

    now = datetime.now(timezone.utc)

    inserted = 0

    for i in range(1, TOTAL + 1):
        dedup_key = f"{PREFIX}{i:03d}"

        existing = db.session.scalars(
            select(Voucher).where(
                Voucher.platform_id == platform.id,
                Voucher.dedup_key == dedup_key,
            )
        ).first()

        if existing is not None:
            continue

        # Four vouchers share the same timestamp.
        # This tests UUID tie-breaking across pages.
        created_at = now - timedelta(
            minutes=(i - 1) // 4
        )

        code = f"W15CURSORDEMO{i:03d}"

        voucher = Voucher(
            id=uuid.uuid4(),
            platform_id=platform.id,
            dedup_key=dedup_key,
            code=code,
            normalized_code=code,
            title=f"{KEYWORD} Voucher {i:02d}",
            description="Week 15 API versioning demo",
            discount_type="FIXED_AMOUNT",
            discount_value=Decimal(10000 * i),
            min_order_value=Decimal("200000"),
            status="ACTIVE",
            discount_version=1,
            start_date=now,
            expiry_date=now + timedelta(days=30),
            created_at=created_at,
            updated_at=created_at,
        )

        db.session.add(voucher)
        inserted += 1

    db.session.commit()

    print(f"Inserted: {inserted}")
    show()


def show():
    count = db.session.scalar(
        select(func.count(Voucher.id)).where(
            Voucher.dedup_key.startswith(PREFIX)
        )
    )

    print(f"Demo vouchers: {count}")


def cleanup():
    result = db.session.execute(
        delete(Voucher).where(
            Voucher.dedup_key.startswith(PREFIX)
        )
    )

    db.session.commit()

    print(f"Deleted: {result.rowcount}")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "action",
        choices=["seed", "show", "cleanup"],
    )

    args = parser.parse_args()

    app = create_app({
        "TESTING": True,
        "AUTO_CREATE_DB": False,
    })

    with app.app.app_context():
        if args.action == "seed":
            seed()
        elif args.action == "show":
            show()
        elif args.action == "cleanup":
            cleanup()


if __name__ == "__main__":
    main()