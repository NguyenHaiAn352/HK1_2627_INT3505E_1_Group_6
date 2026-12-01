"""Voucher search endpoints backed by ``voucher_service``."""

from api.controllers.common import invoke_service, json_value, ok
from api.exceptions import ErrorCode, problem_response


def list_vouchers(platform_id=None, status=None, discount_type=None, keyword=None,
                  expiry_from=None, limit=20, offset=0):
    limit = min(max(int(limit), 1), 100)
    offset = max(int(offset), 0)
    rows, error = invoke_service(
        "voucher_service", "list_vouchers",
        platform_id=platform_id,
        status=status,
        discount_type=discount_type,
        keyword=keyword.strip() if keyword else None,
        expiry_from=expiry_from,
        limit=limit,
        offset=offset,
    )
    if error:
        return error
    if not isinstance(rows, list):
        return problem_response(ErrorCode.INTERNAL_SERVER_ERROR, "Voucher service trả về danh sách không hợp lệ.")
    return ok(json_value(rows))


def get_voucher(voucher_id):
    voucher, error = invoke_service("voucher_service", "get_voucher", voucher_id=voucher_id)
    if error:
        return error
    if voucher is None:
        return problem_response(ErrorCode.NOT_FOUND, "Không tìm thấy voucher.")
    if not isinstance(voucher, dict):
        return problem_response(ErrorCode.INTERNAL_SERVER_ERROR, "Voucher service trả về dữ liệu không hợp lệ.")
    return ok(json_value(voucher))
