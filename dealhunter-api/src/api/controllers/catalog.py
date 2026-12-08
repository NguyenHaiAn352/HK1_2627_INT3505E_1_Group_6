"""Public catalog endpoints backed by a configured ``catalog_service``."""

from api.controllers.common import invoke_service, ok, require_admin, success_envelope
from api.exceptions import ApiError, ErrorCode


def list_platforms(status=None):
    rows = invoke_service("catalog_service", "list_platforms", status=status)
    if not isinstance(rows, list):
        raise ApiError(ErrorCode.INTERNAL_SERVER_ERROR, "Catalog service trả về danh sách sàn không hợp lệ.")
    return ok(success_envelope(rows))


def get_platform(platform_id):
    platform = invoke_service("catalog_service", "get_platform", platform_id=platform_id)
    if platform is None:
        raise ApiError(ErrorCode.NOT_FOUND, "Không tìm thấy sàn thương mại điện tử.")
    if not isinstance(platform, dict):
        raise ApiError(ErrorCode.INTERNAL_SERVER_ERROR, "Catalog service trả về sàn không hợp lệ.")
    return ok(success_envelope(platform))


def create_platform(body, user=None, token_info=None):
    principal = require_admin(user, token_info)

    platform = invoke_service(
        "catalog_service",
        "create_platform",
        **body,
        created_by=principal["id"],
    )
    if not isinstance(platform, dict):
        raise ApiError(
            ErrorCode.INTERNAL_SERVER_ERROR,
            "Catalog service returned an invalid created platform.",
        )
    return ok(success_envelope(platform), 201)


def update_platform(platform_id, body, user=None, token_info=None):
    principal = require_admin(user, token_info)

    platform = invoke_service(
        "catalog_service",
        "update_platform",
        platform_id=platform_id,
        updated_by=principal["id"],
        **body,
    )
    if platform is None:
        raise ApiError(ErrorCode.NOT_FOUND, "Platform not found.")
    if not isinstance(platform, dict):
        raise ApiError(
            ErrorCode.INTERNAL_SERVER_ERROR,
            "Catalog service returned an invalid updated platform.",
        )
    return ok(success_envelope(platform))
