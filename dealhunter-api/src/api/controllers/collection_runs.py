"""Administrator-only voucher collection run endpoints."""

from api.controllers.common import invoke_service, json_value, ok, require_admin, success_envelope
from api.exceptions import ApiError, ErrorCode


def list_collection_runs(platform_id=None, status=None, user=None, token_info=None):
    principal = require_admin(user, token_info)
    rows = invoke_service(
        "collection_service", "list_runs",
        requested_by=principal["id"], platform_id=platform_id, status=status,
    )
    if not isinstance(rows, list):
        raise ApiError(ErrorCode.INTERNAL_SERVER_ERROR, "Collection service trả về danh sách không hợp lệ.")
    return ok(json_value(rows))


def trigger_collection_run(body=None, user=None, token_info=None):
    principal = require_admin(user, token_info)
    body = body or {}
    run = invoke_service(
        "collection_service", "trigger_run",
        requested_by=principal["id"], platform_id=body.get("platform_id"),
    )
    if not isinstance(run, dict) or not run.get("id"):
        raise ApiError(ErrorCode.INTERNAL_SERVER_ERROR, "Collection service trả về phiên đồng bộ không hợp lệ.")
    return ok(json_value(run), 202, {"Location": f"/api/v1/collection-runs/{run['id']}"})


def get_collection_run(run_id, user=None, token_info=None):
    principal = require_admin(user, token_info)
    run = invoke_service(
        "collection_service", "get_run",
        requested_by=principal["id"], run_id=run_id,
    )
    if run is None:
        raise ApiError(ErrorCode.NOT_FOUND, "Không tìm thấy phiên đồng bộ.")
    return ok(json_value(run))


def sync_access_trade_now(user=None, token_info=None):
    principal = require_admin(user, token_info)

    result = invoke_service(
        "collection_service",
        "sync_access_trade_now",
        requested_by=principal["id"],
    )
    required_fields = (
        "collection_run_id",
        "total_fetched",
        "inserted_count",
        "updated_count",
        "skipped_count",
    )
    if not isinstance(result, dict) or not all(field in result for field in required_fields):
        raise ApiError(
            ErrorCode.INTERNAL_SERVER_ERROR,
            "Collection service returned an invalid sync result.",
        )
    return ok(success_envelope(result))
