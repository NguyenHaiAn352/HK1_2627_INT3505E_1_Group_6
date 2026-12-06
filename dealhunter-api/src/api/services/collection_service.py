"""Collection run orchestration for scheduled, queued, and immediate runs."""

import logging
from datetime import datetime, timezone

from api.database.connection import transaction
from api.exceptions import ApiError, ErrorCode
from api.models import CollectionRun
from api.repositories.catalog_repository import CatalogRepository
from api.repositories.collection_run_repository import CollectionRunRepository
from api.repositories.voucher_repository import VoucherRepository
from api.services.saved_voucher_services import parse_uuid
from modules.collectors.normalizer import UnsupportedPlatformError

logger = logging.getLogger(__name__)


def _run_data(run):
    return {
        "id": run.id,
        "platform_id": run.platform_id,
        "source_type": run.source_type,
        "triggered_by": run.triggered_by,
        "status": run.status,
        "total_fetched": run.total_fetched,
        "inserted_count": run.inserted_count,
        "updated_count": run.updated_count,
        "error_message": run.error_message,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
    }


class CollectionService:
    def __init__(
        self, repository=None, platforms=None, vouchers=None, unit_of_work=transaction
    ):
        self.repository = repository or CollectionRunRepository()
        self.platforms = platforms or CatalogRepository()
        self.vouchers = vouchers or VoucherRepository()
        self.unit_of_work = unit_of_work

    def list_runs(self, requested_by=None, platform_id=None, status=None):
        platform_id, status = self._validate_run_filters(platform_id, status)
        rows = self.repository.list(platform_id=platform_id, status=status)
        return [_run_data(row) for row in rows]

    def list_runs_page(
        self, requested_by=None, platform_id=None, status=None, page=1, page_size=20
    ):
        platform_id, status = self._validate_run_filters(platform_id, status)
        page = max(int(page), 1)
        page_size = min(max(int(page_size), 1), 100)
        offset = (page - 1) * page_size
        rows = self.repository.list(
            platform_id=platform_id,
            status=status,
            limit=page_size,
            offset=offset,
        )
        total = self.repository.count(platform_id=platform_id, status=status)
        return {
            "items": [_run_data(row) for row in rows],
            "page": page,
            "page_size": page_size,
            "total": total,
        }

    @staticmethod
    def _validate_run_filters(platform_id, status):
        if platform_id is not None:
            platform_id = parse_uuid(platform_id)
        if status is not None and status not in {
            "PENDING", "RUNNING", "SUCCESS", "FAILED"
        }:
            raise ApiError(ErrorCode.BAD_REQUEST, "Invalid collection run status.")
        return platform_id, status

    def get_run(self, requested_by=None, run_id=None):
        run = self.repository.get(parse_uuid(run_id))
        return _run_data(run) if run is not None else None

    def trigger_run(self, requested_by, platform_id=None, *, triggered_by="ADMIN"):
        if triggered_by not in {"ADMIN", "SCHEDULER"}:
            raise ApiError(ErrorCode.BAD_REQUEST, "Invalid collection run trigger.")
        if platform_id is not None:
            platform_id = parse_uuid(platform_id)
            if self.platforms.get_platform(platform_id) is None:
                raise ApiError(ErrorCode.NOT_FOUND, "Platform not found.")
        started_at = datetime.now(timezone.utc)
        run = CollectionRun(
            platform_id=platform_id,
            source_type="ACCESSTRADE",
            triggered_by=triggered_by,
            status="PENDING",
            started_at=started_at,
        )
        with self.unit_of_work():
            self.repository.add(run)
            run_id = run.id
            queued_run = _run_data(run)

        try:
            from api.tasks.collection_tasks import collect_platforms
            collect_platforms.delay(str(run_id))
        except Exception as exc:
            with self.unit_of_work():
                persisted = self.repository.get(run_id)
                if persisted is not None:
                    persisted.status = "FAILED"
                    persisted.error_message = "Collection queue is unavailable."
                    persisted.finished_at = datetime.now(timezone.utc)
            raise ApiError(
                ErrorCode.SERVICE_UNAVAILABLE,
                "The collection job could not be queued.",
            ) from exc
        return queued_run

    def sync_access_trade_now(self, requested_by):
        run = CollectionRun(
            platform_id=None,
            source_type="ACCESSTRADE",
            triggered_by="ADMIN",
            status="RUNNING",
            started_at=datetime.now(timezone.utc),
        )
        run_id = None
        try:
            with self.unit_of_work():
                self.repository.add(run)
                run_id = run.id
            if run_id is None:
                raise RuntimeError("Collection run was not assigned an ID.")
            self._collect_and_store(run_id)
        except Exception as exc:
            logger.exception("AccessTrade sync failed for collection run %s.", run_id)
            if run_id is not None:
                try:
                    self._mark_failed(run_id, "AccessTrade collection failed.")
                except Exception:
                    logger.exception(
                        "Could not mark AccessTrade collection run %s as failed.",
                        run_id,
                    )
            raise ApiError(
                ErrorCode.SERVICE_UNAVAILABLE,
                "The AccessTrade collection is temporarily unavailable.",
            ) from exc
        final_run = self.repository.get(run_id)
        fetched = final_run.total_fetched if final_run else 0
        inserted = final_run.inserted_count if final_run else 0
        updated = final_run.updated_count if final_run else 0
        return {
            "collection_run_id": run_id,
            "total_fetched": fetched,
            "inserted_count": inserted,
            "updated_count": updated,
            "skipped_count": max(fetched - inserted - updated, 0),
        }

    def execute_queued_run(self, run_id):
        run_id = parse_uuid(run_id)
        with self.unit_of_work():
            run = self.repository.get(run_id)
            if run is None or run.status not in {"PENDING", "RUNNING"}:
                return None
            run.status = "RUNNING"
            run.started_at = datetime.now(timezone.utc)
            platform_id = run.platform_id
            platform = self.platforms.get_platform(platform_id) if platform_id else None
            platform_slug = platform.slug if platform is not None else None
        try:
            self._collect_and_store(run_id, platform_slug=platform_slug)
        except Exception:
            self._mark_failed(run_id, "AccessTrade collection failed.")
            raise
        final_run = self.repository.get(run_id)
        return {"id": str(run_id), "status": final_run.status if final_run else "FAILED"}

    def _collect_and_store(self, run_id, *, platform_slug=None):
        from modules.collectors.accesstrade_collector import AccesstradeAPICollector
        from modules.collectors.normalizer import VoucherNormalizer
        raw_rows = AccesstradeAPICollector().fetch_flattened()
        normalizer = VoucherNormalizer()
        normalized = []
        for row in raw_rows:
            try:
                normalized.append(normalizer.normalize(row))
            except UnsupportedPlatformError as exc:
                logger.info("Skipping unsupported AccessTrade offer: %s", exc)
            except ValueError as exc:
                logger.warning("Skipping invalid AccessTrade offer: %s", exc)
        if platform_slug is not None:
            normalized = [
                row for row in normalized
                if row["platform_slug"] == platform_slug
            ]
        self.vouchers.upsert_batch(run_id, normalized, total_fetched=len(raw_rows))

    def _mark_failed(self, run_id, message):
        with self.unit_of_work():
            run = self.repository.get(run_id)
            if run is not None:
                run.status = "FAILED"
                run.error_message = message
                run.finished_at = datetime.now(timezone.utc)
