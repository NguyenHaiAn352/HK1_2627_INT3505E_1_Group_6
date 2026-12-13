"""Voucher search and administrator endpoints."""

from api.controllers.common import invoke_service, ok, require_admin, success_envelope
from api.exceptions import ApiError, ErrorCode
from api.extensions import limiter


@limiter.limit("30 per minute")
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
    result = invoke_service(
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
    if not isinstance(result, dict) or not isinstance(result.get("items"), list):
        raise ApiError(ErrorCode.INTERNAL_SERVER_ERROR, "Voucher service returned an invalid list.")
    return ok(
        success_envelope(
            result["items"],
            page=result["page"],
            page_size=result["page_size"],
            total=result["total"],
        )
    )


@limiter.limit("30 per minute")
def get_voucher(voucher_id):
    voucher = invoke_service(
        "voucher_service", "get_voucher", voucher_id=voucher_id
    )
    if voucher is None:
        raise ApiError(ErrorCode.NOT_FOUND, "Voucher not found.")
    if not isinstance(voucher, dict):
        raise ApiError(ErrorCode.INTERNAL_SERVER_ERROR, "Voucher service returned invalid data.")
    return ok(success_envelope(voucher))


def update_voucher(voucher_id, body, user=None, token_info=None):
    principal = require_admin(user, token_info)
    voucher = invoke_service(
        "voucher_service",
        "update_voucher",
        voucher_id=voucher_id,
        updated_by=principal["id"],
        **body,
    )
    if voucher is None:
        raise ApiError(ErrorCode.NOT_FOUND, "Voucher not found.")
    if not isinstance(voucher, dict):
        raise ApiError(ErrorCode.INTERNAL_SERVER_ERROR, "Voucher service returned invalid data.")
    return ok(success_envelope(voucher))


def deactivate_voucher(voucher_id, user=None, token_info=None):
    principal = require_admin(user, token_info)
    voucher = invoke_service(
        "voucher_service",
        "deactivate_voucher",
        voucher_id=voucher_id,
        deactivated_by=principal["id"],
    )
    if voucher is None:
        raise ApiError(ErrorCode.NOT_FOUND, "Voucher not found.")
    if not isinstance(voucher, dict):
        raise ApiError(ErrorCode.INTERNAL_SERVER_ERROR, "Voucher service returned invalid data.")
    return ok(success_envelope(voucher))
