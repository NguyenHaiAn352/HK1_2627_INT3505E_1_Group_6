"""Public catalog endpoints backed by a configured ``catalog_service``."""

from api.controllers.common import invoke_service, json_value, ok
from api.exceptions import ErrorCode, problem_response


def list_platforms(status=None):
    rows, error = invoke_service("catalog_service", "list_platforms", status=status)
    if error:
        return error
    if not isinstance(rows, list):
        return problem_response(ErrorCode.INTERNAL_SERVER_ERROR, "Catalog service trả về danh sách sàn không hợp lệ.")
    return ok(json_value(rows))


def get_platform(platform_id):
    platform, error = invoke_service("catalog_service", "get_platform", platform_id=platform_id)
    if error:
        return error
    if platform is None:
        return problem_response(ErrorCode.NOT_FOUND, "Không tìm thấy sàn thương mại điện tử.")
    if not isinstance(platform, dict):
        return problem_response(ErrorCode.INTERNAL_SERVER_ERROR, "Catalog service trả về sàn không hợp lệ.")
    return ok(json_value(platform))
