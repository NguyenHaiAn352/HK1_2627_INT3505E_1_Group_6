"""HTTP endpoints for hybrid voucher recommendations."""

from api.controllers.common import invoke_service, ok, success_envelope
from api.exceptions import ApiError, ErrorCode


def recommend(body=None):
    if not isinstance(body, dict):
        raise ApiError(ErrorCode.VALIDATION_ERROR, "Request body must be an object.")
    try:
        result = invoke_service(
            "recommendation_service",
            "recommend",
            product_title=body.get("product_title"),
            shop_name=body.get("shop_name"),
            cart_total=body.get("cart_total", 0),
            query=body.get("query"),
            page_type=body.get("page_type", "OTHER"),
            platform_slug=body.get("platform_slug"),
            limit=body.get("limit", 10),
            offset=body.get("offset", 0),
        )
    except ValueError as exc:
        raise ApiError(ErrorCode.VALIDATION_ERROR, str(exc)) from exc
    return ok(success_envelope(result))
