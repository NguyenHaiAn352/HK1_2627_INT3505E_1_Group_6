"""HTTP endpoint for anonymous voucher interaction feedback."""

from api.controllers.common import invoke_service, ok, success_envelope
from api.exceptions import ApiError, ErrorCode


def create_interaction(body=None):
    if not isinstance(body, dict):
        raise ApiError(ErrorCode.VALIDATION_ERROR, "Request body must be an object.")
    try:
        result = invoke_service(
            "interaction_service",
            "create_interaction",
            session_id=body.get("session_id"),
            voucher_id=body.get("voucher_id"),
            product_title=body.get("product_title"),
            cart_total=body.get("cart_total"),
            action_type=body.get("action_type"),
        )
    except ValueError as exc:
        raise ApiError(ErrorCode.VALIDATION_ERROR, str(exc)) from exc
    return ok(success_envelope(result), 201)
