"""PostgreSQL voucher persistence."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal, Mapping, Sequence
from uuid import UUID

from sqlalchemy import case, func, or_, select, tuple_
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.sql import literal_column

from api.extensions import db
from api.models import CollectionRun, Platform, Voucher
from api.services.notification_services import NotificationService

logger = logging.getLogger(__name__)

_VOUCHER_FIELDS = (
    "source_external_id",
    "campaign_id",
    "code",
    "normalized_code",
    "title",
    "description",
    "category_name",
    "discount_type",
    "discount_value",
    "min_order_value",
    "max_discount",
    "percentage_used",
    "start_date",
    "expiry_date",
    "source_url",
    "image_url",
    "status",
)


@dataclass(frozen=True)
class NotificationCandidate:
    voucher_id: UUID
    platform_id: UUID
    notification_type: Literal["NEW_MATCH", "DEAL_IMPROVED"]
    old_discount_value: Decimal | None
    new_discount_value: Decimal | None


@dataclass(frozen=True)
class UpsertBatchResult:
    total_fetched: int
    inserted_count: int
    updated_count: int
    notification_candidates: list[NotificationCandidate]


class VoucherRepository:
    """Deduplicate and atomically upsert normalized vouchers."""

    def upsert_batch(
        self,
        collection_run_id: UUID,
        vouchers: Sequence[Mapping[str, Any]],
        *,
        total_fetched: int | None = None,
    ) -> UpsertBatchResult:
        fetched_count = len(vouchers) if total_fetched is None else total_fetched
        if fetched_count < 0:
            raise ValueError("total_fetched cannot be negative.")

        with db.session.begin():
            run = db.session.get(CollectionRun, collection_run_id)
            if run is None:
                raise LookupError(f"Collection run {collection_run_id} does not exist.")

            slugs = {
                self._required_text(voucher, "platform_slug") for voucher in vouchers
            }
            platforms = db.session.scalars(
                select(Platform).where(
                    Platform.slug.in_(slugs), Platform.status == "ACTIVE"
                )
            ).all() if slugs else []
            platform_ids = {platform.slug: platform.id for platform in platforms}

            deduplicated: dict[tuple[UUID, str], dict[str, Any]] = {}
            for voucher in vouchers:
                slug = self._required_text(voucher, "platform_slug")
                platform_id = platform_ids.get(slug)
                if platform_id is None:
                    logger.warning(
                        "Skipping voucher for missing or inactive platform slug %r.",
                        slug,
                    )
                    continue
                self._required_text(voucher, "title")
                self._required_text(voucher, "discount_type")
                dedup_key = self._required_text(voucher, "dedup_key")
                row = {field: voucher.get(field) for field in _VOUCHER_FIELDS}
                row["min_order_value"] = voucher.get(
                    "min_order_value", Decimal("0.00")
                )
                row["status"] = voucher.get("status", "ACTIVE")
                row["platform_id"] = platform_id
                row["dedup_key"] = dedup_key
                key = (platform_id, dedup_key)
                existing = deduplicated.get(key)
                if existing is None or self._prefer(row, existing):
                    deduplicated[key] = row

            rows = list(deduplicated.values())
            previous: dict[tuple[UUID, str], Voucher] = {}
            if rows:
                keys = [(row["platform_id"], row["dedup_key"]) for row in rows]
                current = db.session.scalars(
                    select(Voucher)
                    .where(tuple_(Voucher.platform_id, Voucher.dedup_key).in_(keys))
                    .with_for_update()
                ).all()
                previous = {
                    (voucher.platform_id, voucher.dedup_key): voucher
                    for voucher in current
                }

                now = datetime.now(timezone.utc)
                insert_values = []
                for row in rows:
                    insert_values.append(
                        {
                            **row,
                            "discount_version": 1,
                            "last_verified_at": now,
                        }
                    )

                statement = postgresql_insert(Voucher).values(insert_values)
                excluded = statement.excluded
                improved = or_(
                    Voucher.discount_value.is_(None)
                    & excluded.discount_value.is_not(None),
                    excluded.discount_value > Voucher.discount_value,
                )
                updates = {
                    field: getattr(excluded, field)
                    for field in _VOUCHER_FIELDS
                }
                updates.update(
                    discount_version=case(
                        (improved, Voucher.discount_version + 1),
                        else_=Voucher.discount_version,
                    ),
                    last_verified_at=func.now(),
                    updated_at=func.now(),
                )
                statement = statement.on_conflict_do_update(
                    index_elements=[Voucher.platform_id, Voucher.dedup_key],
                    set_=updates,
                    where=Voucher.status != "INACTIVE",
                ).returning(
                    Voucher.id,
                    Voucher.platform_id,
                    Voucher.dedup_key,
                    Voucher.discount_version,
                    Voucher.discount_value,
                    Voucher.status,
                    literal_column("(xmax = 0)").label("was_inserted"),
                )
                returned = db.session.execute(statement).mappings().all()
            else:
                returned = []

            inserted_count = sum(bool(row["was_inserted"]) for row in returned)
            updated_count = len(returned) - inserted_count
            notification_candidates: list[NotificationCandidate] = []
            for row in returned:
                key = (row["platform_id"], row["dedup_key"])
                was_inserted = bool(row["was_inserted"])
                old = previous.get(key)
                improved_existing = (
                    row["discount_version"] > old.discount_version
                    if old is not None
                    else not was_inserted and row["discount_version"] > 1
                )
                if row["status"] != "ACTIVE" or not (
                    was_inserted or improved_existing
                ):
                    continue
                notification_candidates.append(
                    NotificationCandidate(
                        voucher_id=row["id"],
                        platform_id=row["platform_id"],
                        notification_type=(
                            "NEW_MATCH" if was_inserted else "DEAL_IMPROVED"
                        ),
                        old_discount_value=(
                            old.discount_value if old is not None else None
                        ),
                        new_discount_value=row["discount_value"],
                    )
                )

            created_notifications = (
                NotificationService().process_candidates(
                    notification_candidates
                )
            )

            logger.info(
                "Created %d NEW_MATCH notifications.",
                created_notifications,
            )

            run.total_fetched = fetched_count
            run.inserted_count = inserted_count
            run.updated_count = updated_count
            run.status = "SUCCESS"
            run.error_message = None
            run.finished_at = datetime.now(timezone.utc)

        return UpsertBatchResult(
            total_fetched=fetched_count,
            inserted_count=inserted_count,
            updated_count=updated_count,
            notification_candidates=notification_candidates,
        )

    @staticmethod
    def _required_text(voucher: Mapping[str, Any], field: str) -> str:
        value = voucher.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Normalized voucher is missing {field!r}.")
        return value.strip()

    @staticmethod
    def _prefer(candidate: Mapping[str, Any], current: Mapping[str, Any]) -> bool:
        candidate_discount = candidate.get("discount_value")
        current_discount = current.get("discount_value")
        if candidate_discount != current_discount:
            if candidate_discount is None:
                return False
            if current_discount is None:
                return True
            return candidate_discount > current_discount

        candidate_minimum = candidate.get("min_order_value") or Decimal("0.00")
        current_minimum = current.get("min_order_value") or Decimal("0.00")
        if candidate_minimum != current_minimum:
            return candidate_minimum < current_minimum
        return True
