"""Read and update notification endpoints scoped to the authenticated user."""

from api.controllers.common import invoke_service, json_value, ok, require_principal
from api.exceptions import ErrorCode, problem_response


def list_notifications(is_read=None, user=None, token_info=None):
    principal, error = require_principal(user, token_info)
    if error:
        return error
    rows, error = invoke_service(
        "notification_service", "list_notifications",
        user_id=principal["id"], is_read=is_read,
    )
    if error:
        return error
    if not isinstance(rows, list):
        return problem_response(ErrorCode.INTERNAL_SERVER_ERROR, "Notification service trả về danh sách không hợp lệ.")
    return ok(json_value(rows))


def set_notification_read_status(notification_id, body, user=None, token_info=None):
    principal, error = require_principal(user, token_info)
    if error:
        return error
    notification, error = invoke_service(
        "notification_service", "set_read_status",
        user_id=principal["id"], notification_id=notification_id,
        is_read=body["is_read"],
    )
    if error:
        return error
    if notification is None:
        return problem_response(ErrorCode.NOT_FOUND, "Không tìm thấy thông báo.")
    return ok(json_value(notification))
