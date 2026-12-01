"""Administrator-only voucher collection run endpoints."""

from api.controllers.common import invoke_service, json_value, ok, require_admin
from api.exceptions import ErrorCode, problem_response


def list_collection_runs(platform_id=None, status=None, user=None, token_info=None):
    principal, error = require_admin(user, token_info)
    if error:
        return error
    rows, error = invoke_service(
        "collection_service", "list_runs",
        requested_by=principal["id"], platform_id=platform_id, status=status,
    )
    if error:
        return error
    if not isinstance(rows, list):
        return problem_response(ErrorCode.INTERNAL_SERVER_ERROR, "Collection service trả về danh sách không hợp lệ.")
    return ok(json_value(rows))


def trigger_collection_run(body=None, user=None, token_info=None):
    principal, error = require_admin(user, token_info)
    if error:
        return error
    body = body or {}
    run, error = invoke_service(
        "collection_service", "trigger_run",
        requested_by=principal["id"], platform_id=body.get("platform_id"),
    )
    if error:
        return error
    if not isinstance(run, dict) or not run.get("id"):
        return problem_response(ErrorCode.INTERNAL_SERVER_ERROR, "Collection service trả về phiên đồng bộ không hợp lệ.")
    return ok(json_value(run), 202, {"Location": f"/api/v1/collection-runs/{run['id']}"})


def get_collection_run(run_id, user=None, token_info=None):
    principal, error = require_admin(user, token_info)
    if error:
        return error
    run, error = invoke_service(
        "collection_service", "get_run",
        requested_by=principal["id"], run_id=run_id,
    )
    if error:
        return error
    if run is None:
        return problem_response(ErrorCode.NOT_FOUND, "Không tìm thấy phiên đồng bộ.")
    return ok(json_value(run))
