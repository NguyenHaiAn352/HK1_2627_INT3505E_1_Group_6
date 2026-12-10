"""Public endpoint for matching live Shopee vouchers."""

from api.controllers.common import invoke_service, ok, success_envelope
from api.exceptions import ApiError, ErrorCode


def match_vouchers(body=None):
    if not isinstance(body, dict):
        raise ApiError(ErrorCode.VALIDATION_ERROR, "Request body must be an object.")

    try:
        result = invoke_service(
            "extension_match_service",
            "match_vouchers",
            url=body.get("url"),
            page_type=body.get("page_type"),
            product_title=body.get("product_title"),
            shop_name=body.get("shop_name"),
            cart_total=body.get("cart_total"),
            query=body.get("query"),
        )
    except ValueError as exc:
        raise ApiError(ErrorCode.VALIDATION_ERROR, str(exc)) from exc

    return ok(success_envelope(result))
