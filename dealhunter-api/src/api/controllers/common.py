"""Shared controller helpers. Persistence stays behind injected services."""

from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

from flask import current_app, has_app_context

from api.exceptions import ErrorCode, problem_response


def ok(data, status=200, headers=None):
    response_headers = {"Content-Type": "application/json"}
    response_headers.update(headers or {})
    return data, status, response_headers


def service(name):
    """Get an application service adapter without coupling controllers to a DB."""
    if not has_app_context():
        return None
    return current_app.extensions.get(name)


def service_unavailable(name):
    return problem_response(
        ErrorCode.SERVICE_UNAVAILABLE,
        f"Dịch vụ {name} chưa được cấu hình.",
    )


def invoke_service(service_name, method_name, **kwargs):
    """Call a configured application service; controllers never query storage."""
    adapter = service(service_name)
    method = getattr(adapter, method_name, None) if adapter is not None else None
    if not callable(method):
        return None, service_unavailable(service_name)
    return method(**kwargs), None


def request_principal(user=None, token_info=None):
    """Return the principal from Connexion security output or request context."""
    context = {}
    try:
        from connexion.context import context as connexion_context
        if isinstance(connexion_context, dict):
            context = connexion_context
    except (ImportError, RuntimeError):
        pass

    claims = {}
    if isinstance(token_info, dict):
        claims.update(token_info)
    if isinstance(context.get("token_info"), dict):
        claims.update(context["token_info"])
    if isinstance(user, dict):
        claims.update(user)
    if isinstance(context.get("user"), dict):
        claims.update(context["user"])

    user_id = claims.get("sub") or claims.get("identity")
    role = claims.get("role")
    if user_id is None and isinstance(user, str):
        user_id = user
    return {"id": str(user_id), "role": role, **claims} if user_id is not None else None


def require_principal(user=None, token_info=None):
    principal = request_principal(user, token_info)
    if principal is None:
        return None, problem_response(ErrorCode.UNAUTHORIZED)
    return principal, None


def require_admin(user=None, token_info=None):
    principal, error = require_principal(user, token_info)
    if error:
        return None, error
    if principal.get("role") != "ADMIN":
        return None, problem_response(ErrorCode.FORBIDDEN)
    return principal, None


def public_user(user):
    """Whitelist profile response fields so secrets never cross the API boundary."""
    if not isinstance(user, dict):
        return None
    result = {}
    for field in ("id", "email", "display_name", "role", "created_at", "updated_at"):
        if field in user:
            result[field] = json_value(user[field])
    required = ("id", "email", "role", "created_at", "updated_at")
    return result if all(field in result for field in required) else None


def json_value(value):
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (UUID,)):
        return str(value)
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {key: json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_value(item) for item in value]
    return value
