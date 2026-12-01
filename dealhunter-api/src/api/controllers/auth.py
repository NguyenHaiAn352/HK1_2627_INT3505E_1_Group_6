"""Authentication HTTP handlers; credential storage is supplied by auth_service.

Configure ``app.extensions['auth_service']`` with an adapter implementing:
``register(email, password, display_name)``, ``login(email, password)``,
``refresh(refresh_token)`` and ``logout(user_id, refresh_token)``. The adapter
owns password hashing, persistence, refresh-token rotation and revocation.
"""

from flask import current_app, has_app_context
from flask_jwt_extended import decode_token

from api.controllers.common import ok, public_user, require_principal, service, service_unavailable
from api.exceptions import ApiError, ErrorCode, problem_response


_security_flask_app = None


def configure_security_app(flask_app):
    """Provide an app context for Connexion's bearer-info callback."""
    global _security_flask_app
    _security_flask_app = flask_app


def _auth_service():
    return service("auth_service")


def _token_pair(value):
    required = ("access_token", "refresh_token", "token_type", "expires_in", "refresh_expires_in")
    if not isinstance(value, dict) or not all(key in value for key in required):
        raise ApiError(ErrorCode.INTERNAL_SERVER_ERROR, "Auth service trả về token pair không hợp lệ.")
    return {key: value[key] for key in required}


def register(body):
    auth = _auth_service()
    if auth is None or not callable(getattr(auth, "register", None)):
        return service_unavailable("auth_service")
    email = body["email"].strip().lower()
    user = auth.register(
        email=email,
        password=body["password"],
        display_name=body.get("display_name"),
    )
    profile = public_user(user)
    if profile is None:
        raise ApiError(ErrorCode.INTERNAL_SERVER_ERROR, "Auth service trả về hồ sơ không hợp lệ.")
    return ok(profile, 201, {"Location": "/api/v1/users/me"})


def login(body):
    auth = _auth_service()
    if auth is None or not callable(getattr(auth, "login", None)):
        return service_unavailable("auth_service")
    pair = auth.login(email=body["email"].strip().lower(), password=body["password"])
    return ok(_token_pair(pair))


def refresh_tokens(body):
    auth = _auth_service()
    if auth is None or not callable(getattr(auth, "refresh", None)):
        return service_unavailable("auth_service")
    if body.get("grant_type") != "refresh_token":
        return problem_response(ErrorCode.BAD_REQUEST, "grant_type phải là refresh_token.")
    pair = auth.refresh(refresh_token=body["refresh_token"])
    return ok(_token_pair(pair))


def logout(body, user=None, token_info=None):
    principal, error = require_principal(user, token_info)
    if error:
        return error
    auth = _auth_service()
    if auth is None or not callable(getattr(auth, "logout", None)):
        return service_unavailable("auth_service")
    auth.logout(user_id=principal["id"], refresh_token=body["refresh_token"])
    return "", 204


def validate_bearer_token(token, required_scopes=None, request=None):
    """Connexion bearerInfoFunc: verify JWT signature/expiry without persistence."""
    if not has_app_context():
        if _security_flask_app is None:
            return {"active": False}
        with _security_flask_app.app_context():
            return _decode_bearer_token(token)
    return _decode_bearer_token(token)


def _decode_bearer_token(token):
    try:
        claims = decode_token(token)
    except Exception:
        return {"active": False}
    if claims.get("type") != "access":
        return {"active": False}
    subject = claims.get("sub")
    if not subject:
        return {"active": False}
    auth = service("auth_service")
    if auth is None or not callable(getattr(auth, "current_user_for_access_token", None)):
        return {"active": False}
    try:
        account = auth.current_user_for_access_token(subject)
    except ApiError:
        return {"active": False}
    if account is None:
        return {"active": False}
    return {
        "active": True,
        "sub": str(subject),
        # Read the live role so a demoted user cannot keep ADMIN access until expiry.
        "role": account.role,
        "exp": claims.get("exp"),
        "iat": claims.get("iat"),
        "jti": claims.get("jti"),
    }
