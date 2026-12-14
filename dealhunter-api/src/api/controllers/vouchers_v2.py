"""Version 2 voucher API using cursor pagination."""

from api.controllers.common import (
    invoke_service,
    ok,
    success_envelope,
)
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
    cursor=None,
    limit=20,
):
    result = invoke_service(
        "voucher_service",
        "list_vouchers_cursor",
        platform_id=platform_id,
        status=status,
        discount_type=discount_type,
        keyword=q.strip() if q else None,
        min_discount=min_discount,
        max_min_order=max_min_order,
        cursor=cursor,
        limit=limit,
    )

    if (
        not isinstance(result, dict)
        or not isinstance(result.get("items"), list)
    ):
        raise ApiError(
            ErrorCode.INTERNAL_SERVER_ERROR,
            "Voucher service returned an invalid list.",
        )

    return ok(
        success_envelope(
            result["items"],
            limit=result["limit"],
            has_more=result["has_more"],
            next_cursor=result["next_cursor"],
        )
    )