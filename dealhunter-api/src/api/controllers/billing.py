"""Public API pricing, subscription, and usage controllers."""

from api.controllers.common import ok, require_principal, service, service_unavailable, success_envelope
from api.exceptions import ApiError, ErrorCode


def _billing_service():
    billing = service("billing_service")
    if billing is None:
        service_unavailable("billing_service")
    return billing


def list_plans():
    return ok(success_envelope({"items": _billing_service().list_plans()}))


def get_subscription(user=None, token_info=None):
    principal = require_principal(user, token_info)
    subscription, _ = _billing_service().get_or_create_subscription(principal["id"])
    return ok(success_envelope(subscription))


def subscribe(body, user=None, token_info=None):
    principal = require_principal(user, token_info)
    plan_code = str(body.get("plan_code", "")).strip().upper()
    if not plan_code:
        raise ApiError(ErrorCode.VALIDATION_ERROR, "plan_code là bắt buộc.")
    return ok(
        success_envelope(_billing_service().subscribe(principal["id"], plan_code)),
        200,
    )


def cancel_subscription(user=None, token_info=None):
    principal = require_principal(user, token_info)
    return ok(success_envelope(_billing_service().cancel(principal["id"])))


def get_usage(user=None, token_info=None):
    principal = require_principal(user, token_info)
    return ok(success_envelope(_billing_service().usage(principal["id"])))
