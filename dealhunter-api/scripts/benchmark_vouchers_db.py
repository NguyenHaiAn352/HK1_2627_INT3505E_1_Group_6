"""Seed 5,000-10,000 benchmark vouchers and run EXPLAIN ANALYZE before/after indexes."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import random
from time import perf_counter

from sqlalchemy import delete, select, text

from api.extensions import db
from api.factory import create_app
from api.models import Platform, Voucher

BENCH_PREFIX = "bench:"

QUERIES = (
    (
        "Q1: Default active listing (ORDER BY created_at DESC)",
        """
        SELECT id, title, discount_type, discount_value, min_order_value
        FROM vouchers
        WHERE status = 'ACTIVE'
        ORDER BY created_at DESC, id ASC
        LIMIT 20 OFFSET 0
        """,
    ),
    (
        "Q2: Filter by discount_type + discount_value + min_order_value",
        """
        SELECT id, title, discount_value, min_order_value
        FROM vouchers
        WHERE status = 'ACTIVE'
          AND discount_type = 'PERCENTAGE'
          AND discount_value >= 15
          AND min_order_value <= 200000
        ORDER BY discount_value DESC NULLS LAST, id ASC
        LIMIT 20
        """,
    ),
    (
        "Q3: Keyword search (ILIKE on title/code)",
        """
        SELECT id, title, code
        FROM vouchers
        WHERE status = 'ACTIVE'
          AND (title ILIKE '%shopee%' OR code ILIKE '%shopee%')
        ORDER BY created_at DESC, id ASC
        LIMIT 20
        """,
    ),
    (
        "Q4: Expiry batch scan",
        """
        SELECT id
        FROM vouchers
        WHERE status = 'ACTIVE'
          AND expiry_date IS NOT NULL
          AND expiry_date <= NOW()
        """,
    ),
)

NEW_INDEXES = (
    "ix_vouchers_status_created_at_id",
    "ix_vouchers_status_discount_type_value",
    "ix_vouchers_status_min_order",
    "ix_vouchers_title_trgm",
    "ix_vouchers_code_trgm",
)


def seed_benchmark_vouchers(count: int) -> int:
    platform = db.session.scalar(select(Platform).where(Platform.slug == "shopee"))
    if platform is None:
        platform = Platform(
            name="Shopee",
            slug="shopee",
            base_url="https://shopee.vn",
            status="ACTIVE",
        )
        db.session.add(platform)
        db.session.flush()

    now = datetime.now(timezone.utc)
    rng = random.Random(42)
    categories = (
        "Phụ kiện điện thoại",
        "Thời trang nam",
        "Thời trang nữ",
        "Mỹ phẩm",
        "Thực phẩm & Đồ uống",
        "Gia dụng",
    )
    discount_types = ("FIXED_AMOUNT", "PERCENTAGE", "FREE_SHIPPING")
    rows = []
    for i in range(count):
        dtype = discount_types[i % 3]
        dval = (
            Decimal(rng.choice((10, 15, 20, 25, 30, 50)))
            if dtype == "PERCENTAGE"
            else (
                Decimal(rng.choice((15000, 25000, 50000, 100000)))
                if dtype == "FIXED_AMOUNT"
                else Decimal("0.00")
            )
        )
        rows.append(
            {
                "platform_id": platform.id,
                "dedup_key": f"{BENCH_PREFIX}{i:06d}",
                "code": f"SHOPEE{i:05d}",
                "normalized_code": f"SHOPEE{i:05d}",
                "title": f"[Benchmark Shop {i % 200}] Voucher Shopee giảm {dval} ({categories[i % len(categories)]})",
                "description": "Dữ liệu benchmark hiệu năng truy vấn",
                "category_name": categories[i % len(categories)],
                "discount_type": dtype,
                "discount_value": dval,
                "min_order_value": Decimal(rng.choice((0, 50000, 100000, 200000, 500000))),
                "status": "ACTIVE" if i % 10 != 0 else "EXPIRED",
                "expiry_date": now + timedelta(days=rng.randint(-5, 30)),
                "created_at": now - timedelta(minutes=i),
                "updated_at": now - timedelta(minutes=i),
            }
        )

    db.session.execute(
        delete(Voucher).where(Voucher.dedup_key.like(f"{BENCH_PREFIX}%"))
    )
    db.session.bulk_insert_mappings(Voucher, rows)
    db.session.commit()
    return count


def cleanup_benchmark_vouchers() -> int:
    res = db.session.execute(
        delete(Voucher).where(Voucher.dedup_key.like(f"{BENCH_PREFIX}%"))
    )
    db.session.commit()
    return int(res.rowcount or 0)


def run_explain(compare: bool = False) -> None:
    dialect = db.engine.dialect.name
    if dialect != "postgresql":
        print(f"[INFO] Dialect is {dialect}; running SQLite EXPLAIN QUERY PLAN + timing.")
        for label, sql in QUERIES:
            sqlite_sql = sql.replace("ILIKE", "LIKE").replace("NOW()", "CURRENT_TIMESTAMP").replace("NULLS LAST", "")
            t0 = perf_counter()
            plan = db.session.execute(text(f"EXPLAIN QUERY PLAN {sqlite_sql}")).all()
            db.session.execute(text(sqlite_sql)).all()
            ms = (perf_counter() - t0) * 1000
            print(f"\n=== {label} ({ms:.2f} ms) ===")
            for row in plan:
                print(" ", row)
        return

    db.session.execute(text("ANALYZE vouchers"))
    db.session.commit()

    def _print_plans(header: str) -> None:
        print(f"\n==================== {header} ====================")
        for label, sql in QUERIES:
            print(f"\n--- {label} ---")
            rows = db.session.execute(text(f"EXPLAIN (ANALYZE, BUFFERS) {sql}")).scalars().all()
            for line in rows:
                print(line)

    if not compare:
        _print_plans("CURRENT INDEXES (AFTER OPTIMIZATION)")
        return

    _print_plans("AFTER OPTIMIZATION (WITH NEW INDEXES)")
    # Temporarily drop indexes inside a rolled-back transaction to capture BEFORE plan safely
    with db.engine.connect() as conn:
        trans = conn.begin()
        try:
            for idx_name in NEW_INDEXES:
                conn.execute(text(f"DROP INDEX IF EXISTS {idx_name}"))
            conn.execute(text("ANALYZE vouchers"))
            print("\n==================== BEFORE OPTIMIZATION (WITHOUT NEW INDEXES) ====================")
            for label, sql in QUERIES:
                print(f"\n--- {label} ---")
                rows = conn.execute(text(f"EXPLAIN (ANALYZE, BUFFERS) {sql}")).scalars().all()
                for line in rows:
                    print(line)
        finally:
            trans.rollback()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0, help="Insert N benchmark vouchers (e.g. 10000).")
    parser.add_argument("--cleanup", action="store_true", help="Remove benchmark vouchers.")
    parser.add_argument("--explain", action="store_true", help="Run EXPLAIN ANALYZE on voucher queries.")
    parser.add_argument("--compare", action="store_true", help="Compare EXPLAIN ANALYZE before vs after indexes.")
    args = parser.parse_args()

    app = create_app({"AUTO_CREATE_DB": False}).app
    with app.app_context():
        if args.cleanup:
            removed = cleanup_benchmark_vouchers()
            print(f"Removed {removed} benchmark vouchers.")
        if args.seed > 0:
            t0 = perf_counter()
            inserted = seed_benchmark_vouchers(args.seed)
            print(f"Seeded {inserted} benchmark vouchers in {perf_counter() - t0:.2f}s.")
        if args.explain or args.compare:
            run_explain(compare=args.compare)


if __name__ == "__main__":
    main()
