"""Per-user voucher preference endpoints backed by ``preference_service``."""

from api.controllers.common import invoke_service, json_value, ok, require_principal
from api.exceptions import ApiError, ErrorCode

_WRITABLE_FIELDS = (
    "platform_id", "keyword", "discount_type", "min_discount",
    "max_min_order_value", "is_active",
)


def list_preferences(is_active=None, user=None, token_info=None):
    principal = require_principal(user, token_info)
    rows = invoke_service(
        "preference_service", "list_preferences",
        user_id=principal["id"], is_active=is_active,
    )
    if not isinstance(rows, list):
        raise ApiError(ErrorCode.INTERNAL_SERVER_ERROR, "Preference service trả về danh sách không hợp lệ.")
    return ok(json_value(rows))


def create_preference(body, user=None, token_info=None):
    principal = require_principal(user, token_info)
    values = {key: body[key] for key in _WRITABLE_FIELDS if key in body}
    preference = invoke_service(
        "preference_service", "create_preference",
        user_id=principal["id"], values=values,
    )
    if not isinstance(preference, dict) or not preference.get("id"):
        raise ApiError(ErrorCode.INTERNAL_SERVER_ERROR, "Preference service trả về dữ liệu không hợp lệ.")
    return ok(json_value(preference), 201, {"Location": f"/api/v1/preferences/{preference['id']}"})


def get_preference(preference_id, user=None, token_info=None):
    principal = require_principal(user, token_info)
    preference = invoke_service(
        "preference_service", "get_preference",
        user_id=principal["id"], preference_id=preference_id,
    )
    if preference is None:
        raise ApiError(ErrorCode.NOT_FOUND, "Không tìm thấy tiêu chí săn mã.")
    return ok(json_value(preference))


def update_preference(preference_id, body, user=None, token_info=None):
    principal = require_principal(user, token_info)
    values = {key: body[key] for key in _WRITABLE_FIELDS if key in body}
    preference = invoke_service(
        "preference_service", "update_preference",
        user_id=principal["id"], preference_id=preference_id, values=values,
    )
    if preference is None:
        raise ApiError(ErrorCode.NOT_FOUND, "Không tìm thấy tiêu chí săn mã.")
    return ok(json_value(preference))


def delete_preference(preference_id, user=None, token_info=None):
    principal = require_principal(user, token_info)
    deleted = invoke_service(
        "preference_service", "delete_preference",
        user_id=principal["id"], preference_id=preference_id,
    )
    if not deleted:
        raise ApiError(ErrorCode.NOT_FOUND, "Không tìm thấy tiêu chí săn mã.")
    return "", 204
