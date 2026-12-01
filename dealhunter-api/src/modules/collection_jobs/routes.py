"""Admin endpoint for running an AccessTrade synchronization immediately."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from uuid import UUID

import requests
from flask import Blueprint, current_app
from sqlalchemy.exc import SQLAlchemyError

from src.api.extensions import db
from src.api.models import CollectionRun
from src.modules.collectors.accesstrade_collector import (
    AccessTradeAPIError,
    AccesstradeAPICollector,
)
from src.modules.collectors.normalizer import (
    UnsupportedPlatformError,
    VoucherNormalizer,
)
from src.modules.http import error_response, success_response
from src.modules.security import role_required
from src.modules.vouchers.repository import VoucherRepository

logger = logging.getLogger(__name__)

collection_jobs_bp = Blueprint(
    "collection_jobs", __name__, url_prefix="/api/v1/collection-jobs"
)


def _mark_failed(run_id: UUID, message: str) -> None:
    db.session.rollback()
    run = db.session.get(CollectionRun, run_id)
    if run is None:
        logger.error("Collection run %s disappeared before failure could be recorded.", run_id)
        return
    run.status = "FAILED"
    run.error_message = message[:2000]
    run.finished_at = datetime.now(timezone.utc)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        logger.exception("Could not mark collection run %s as failed.", run_id)


@collection_jobs_bp.post("/sync-now")
@role_required("ADMIN")
def sync_now():
    run = CollectionRun()
    run.source_type = "ACCESSTRADE"
    run.triggered_by = "ADMIN"
    run.status = "RUNNING"
    run.started_at = datetime.now(timezone.utc)
    db.session.add(run)
    try:
        db.session.flush()
        run_id = run.id
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        logger.exception("Could not create an AccessTrade collection run.")
        return error_response("DATABASE_ERROR", "Could not start collection.", 500)

    try:
        collector = AccesstradeAPICollector(
            limit=int(current_app.config.get("ACCESSTRADE_PAGE_SIZE", 100)),
            max_pages=current_app.config.get("ACCESSTRADE_MAX_PAGES"),
        )
        flattened = collector.fetch_flattened()
        normalizer = VoucherNormalizer()
        normalized = []
        skipped_count = 0
        for raw in flattened:
            try:
                normalized.append(normalizer.normalize(raw))
            except UnsupportedPlatformError as exc:
                skipped_count += 1
                logger.info("Skipping unsupported AccessTrade offer: %s", exc)
            except ValueError as exc:
                skipped_count += 1
                logger.warning("Skipping invalid AccessTrade offer: %s", exc)

        result = VoucherRepository().upsert_batch(
            run_id,
            normalized,
            total_fetched=len(flattened),
        )
    except (AccessTradeAPIError, requests.RequestException) as exc:
        _mark_failed(run_id, str(exc))
        logger.warning("AccessTrade synchronization failed: %s", exc)
        return error_response("UPSTREAM_ERROR", "AccessTrade synchronization failed.", 502)
    except (SQLAlchemyError, LookupError, ValueError) as exc:
        _mark_failed(run_id, str(exc))
        logger.exception("AccessTrade synchronization failed.")
        return error_response("SYNC_FAILED", "Could not complete synchronization.", 500)

    return success_response(
        {
            "collection_run_id": run_id,
            "total_fetched": result.total_fetched,
            "inserted_count": result.inserted_count,
            "updated_count": result.updated_count,
            "skipped_count": skipped_count,
        }
    )
