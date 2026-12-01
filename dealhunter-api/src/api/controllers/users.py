"""User profile and administration handlers backed by an injected user_service.

Configure ``app.extensions['user_service']`` with ``get_user(user_id)``,
``update_user(user_id, display_name)``, and ``list_users(page, per_page, search)``.
These controllers deliberately contain no persistence implementation.
"""

from api.controllers.common import ok, public_user, require_principal, service, service_unavailable
from api.exceptions import ApiError, ErrorCode, problem_response


def get_current_user(user=None, token_info=None):
    principal, error = require_principal(user, token_info)
    if error:
        return error
    users = service("user_service")
    if users is None or not callable(getattr(users, "get_user", None)):
        return service_unavailable("user_service")
    profile = public_user(users.get_user(user_id=principal["id"]))
    if profile is None:
        return problem_response(ErrorCode.NOT_FOUND, "Không tìm thấy hồ sơ người dùng.")
    return ok(profile)


def update_current_user(body, user=None, token_info=None):
    principal, error = require_principal(user, token_info)
    if error:
        return error
    users = service("user_service")
    if users is None or not callable(getattr(users, "update_user", None)):
        return service_unavailable("user_service")
    # Only the field allowed by UserUpdate is passed to the service.
    profile = public_user(users.update_user(
        user_id=principal["id"],
        display_name=body.get("display_name"),
    ))
    if profile is None:
        return problem_response(ErrorCode.NOT_FOUND, "Không tìm thấy hồ sơ người dùng.")
    return ok(profile)


def list_users(page=1, per_page=20, search=None, user=None, token_info=None):
    principal, error = require_principal(user, token_info)
    if error:
        return error
    if principal.get("role") != "ADMIN":
        return problem_response(ErrorCode.FORBIDDEN)
    users = service("user_service")
    if users is None or not callable(getattr(users, "list_users", None)):
        return service_unavailable("user_service")

    page = max(int(page), 1)
    per_page = min(max(int(per_page), 1), 100)
    result = users.list_users(page=page, per_page=per_page, search=search)
    if not isinstance(result, dict) or not isinstance(result.get("items"), list):
        raise ApiError(ErrorCode.INTERNAL_SERVER_ERROR, "User service trả về danh sách không hợp lệ.")
    items = [public_user(item) for item in result["items"]]
    if any(item is None for item in items):
        raise ApiError(ErrorCode.INTERNAL_SERVER_ERROR, "User service trả về hồ sơ không hợp lệ.")
    return ok({
        "items": items,
        "page": int(result.get("page", page)),
        "per_page": int(result.get("per_page", per_page)),
        "total": int(result.get("total", len(items))),
    })
