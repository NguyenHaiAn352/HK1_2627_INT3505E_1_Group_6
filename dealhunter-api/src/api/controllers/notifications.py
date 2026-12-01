"""Read and update notification endpoints scoped to the authenticated user."""

from api.controllers.common import invoke_service, json_value, ok, require_principal
from api.exceptions import ApiError, ErrorCode


def list_notifications(is_read=None, user=None, token_info=None):
    principal = require_principal(user, token_info)
    rows = invoke_service(
        "notification_service", "list_notifications",
        user_id=principal["id"], is_read=is_read,
    )
    if not isinstance(rows, list):
        raise ApiError(ErrorCode.INTERNAL_SERVER_ERROR, "Notification service trả về danh sách không hợp lệ.")
    return ok(json_value(rows))


def set_notification_read_status(notification_id, body, user=None, token_info=None):
    principal = require_principal(user, token_info)
    notification = invoke_service(
        "notification_service", "set_read_status",
        user_id=principal["id"], notification_id=notification_id,
        is_read=body["is_read"],
    )
    if notification is None:
        raise ApiError(ErrorCode.NOT_FOUND, "Không tìm thấy thông báo.")
    return ok(json_value(notification))
