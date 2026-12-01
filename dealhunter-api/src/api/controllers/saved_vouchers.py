"""Save and unsave operations scoped to the authenticated user."""

from api.controllers.common import invoke_service, json_value, ok, require_principal
from api.exceptions import ErrorCode, problem_response


def list_saved_vouchers(user=None, token_info=None):
    principal, error = require_principal(user, token_info)
    if error:
        return error
    rows, error = invoke_service(
        "saved_voucher_service", "list_saved_vouchers", user_id=principal["id"]
    )
    if error:
        return error
    if not isinstance(rows, list):
        return problem_response(ErrorCode.INTERNAL_SERVER_ERROR, "Saved-voucher service trả về danh sách không hợp lệ.")
    return ok(json_value(rows))


def save_voucher(body, user=None, token_info=None):
    principal, error = require_principal(user, token_info)
    if error:
        return error
    saved, error = invoke_service(
        "saved_voucher_service", "save_voucher",
        user_id=principal["id"], voucher_id=body["voucher_id"],
    )
    if error:
        return error
    if not isinstance(saved, dict) or not saved.get("id"):
        return problem_response(ErrorCode.INTERNAL_SERVER_ERROR, "Saved-voucher service trả về dữ liệu không hợp lệ.")
    return ok(json_value(saved), 201, {"Location": f"/api/v1/saved-vouchers/{saved['id']}"})


def unsave_voucher(saved_voucher_id, user=None, token_info=None):
    principal, error = require_principal(user, token_info)
    if error:
        return error
    deleted, error = invoke_service(
        "saved_voucher_service", "unsave_voucher",
        user_id=principal["id"], saved_voucher_id=saved_voucher_id,
    )
    if error:
        return error
    if not deleted:
        return problem_response(ErrorCode.NOT_FOUND, "Không tìm thấy voucher đã lưu.")
    return "", 204
