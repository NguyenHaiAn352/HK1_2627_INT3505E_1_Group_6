"""Voucher search and administrator endpoints."""

from api.controllers.common import invoke_service, ok, require_admin, success_envelope
from api.exceptions import ErrorCode, problem_response


def list_vouchers(
    platform_id=None,
    status="ACTIVE",
    discount_type=None,
    q=None,
    min_discount=None,
    max_min_order=None,
    sort_by="created_at",
    sort_order="desc",
    page=1,
    page_size=20,
):
    page = max(int(page), 1)
    page_size = min(max(int(page_size), 1), 100)
    result, error = invoke_service(
        "voucher_service",
        "list_vouchers",
        platform_id=platform_id,
        status=status,
        discount_type=discount_type,
        keyword=q.strip() if q else None,
        min_discount=min_discount,
        max_min_order=max_min_order,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    if error:
        return error
    if not isinstance(result, dict) or not isinstance(result.get("items"), list):
        return problem_response(ErrorCode.INTERNAL_SERVER_ERROR, "Voucher service returned an invalid list.")
    return ok(
        success_envelope(
            result["items"],
            page=result["page"],
            page_size=result["page_size"],
            total=result["total"],
        )
    )


def get_voucher(voucher_id):
    voucher, error = invoke_service(
        "voucher_service", "get_voucher", voucher_id=voucher_id
    )
    if error:
        return error
    if voucher is None:
        return problem_response(ErrorCode.NOT_FOUND, "Voucher not found.")
    if not isinstance(voucher, dict):
        return problem_response(ErrorCode.INTERNAL_SERVER_ERROR, "Voucher service returned invalid data.")
    return ok(success_envelope(voucher))


def update_voucher(voucher_id, body, user=None, token_info=None):
    principal, error = require_admin(user, token_info)
    if error:
        return error
    voucher, error = invoke_service(
        "voucher_service",
        "update_voucher",
        voucher_id=voucher_id,
        updated_by=principal["id"],
        **body,
    )
    if error:
        return error
    if voucher is None:
        return problem_response(ErrorCode.NOT_FOUND, "Voucher not found.")
    if not isinstance(voucher, dict):
        return problem_response(ErrorCode.INTERNAL_SERVER_ERROR, "Voucher service returned invalid data.")
    return ok(success_envelope(voucher))


def deactivate_voucher(voucher_id, user=None, token_info=None):
    principal, error = require_admin(user, token_info)
    if error:
        return error
    voucher, error = invoke_service(
        "voucher_service",
        "deactivate_voucher",
        voucher_id=voucher_id,
        deactivated_by=principal["id"],
    )
    if error:
        return error
    if voucher is None:
        return problem_response(ErrorCode.NOT_FOUND, "Voucher not found.")
    if not isinstance(voucher, dict):
        return problem_response(ErrorCode.INTERNAL_SERVER_ERROR, "Voucher service returned invalid data.")
    return ok(success_envelope(voucher))
