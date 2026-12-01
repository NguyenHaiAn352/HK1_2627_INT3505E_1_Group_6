"""Public catalog endpoints backed by a configured ``catalog_service``."""

from api.controllers.common import invoke_service, ok, require_admin, success_envelope
from api.exceptions import ErrorCode, problem_response


def list_platforms(status=None):
    rows, error = invoke_service("catalog_service", "list_platforms", status=status)
    if error:
        return error
    if not isinstance(rows, list):
        return problem_response(ErrorCode.INTERNAL_SERVER_ERROR, "Catalog service trả về danh sách sàn không hợp lệ.")
    return ok(success_envelope(rows))


def get_platform(platform_id):
    platform, error = invoke_service("catalog_service", "get_platform", platform_id=platform_id)
    if error:
        return error
    if platform is None:
        return problem_response(ErrorCode.NOT_FOUND, "Không tìm thấy sàn thương mại điện tử.")
    if not isinstance(platform, dict):
        return problem_response(ErrorCode.INTERNAL_SERVER_ERROR, "Catalog service trả về sàn không hợp lệ.")
    return ok(success_envelope(platform))


def create_platform(body, user=None, token_info=None):
    principal, error = require_admin(user, token_info)
    if error:
        return error

    platform, error = invoke_service(
        "catalog_service",
        "create_platform",
        **body,
        created_by=principal["id"],
    )
    if error:
        return error
    if not isinstance(platform, dict):
        return problem_response(
            ErrorCode.INTERNAL_SERVER_ERROR,
            "Catalog service returned an invalid created platform.",
        )
    return ok(success_envelope(platform), 201)


def update_platform(platform_id, body, user=None, token_info=None):
    principal, error = require_admin(user, token_info)
    if error:
        return error

    platform, error = invoke_service(
        "catalog_service",
        "update_platform",
        platform_id=platform_id,
        updated_by=principal["id"],
        **body,
    )
    if error:
        return error
    if platform is None:
        return problem_response(ErrorCode.NOT_FOUND, "Platform not found.")
    if not isinstance(platform, dict):
        return problem_response(
            ErrorCode.INTERNAL_SERVER_ERROR,
            "Catalog service returned an invalid updated platform.",
        )
    return ok(success_envelope(platform))
