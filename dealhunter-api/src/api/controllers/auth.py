"""Authentication HTTP handlers; credential storage is supplied by auth_service.

Configure ``app.extensions['auth_service']`` with an adapter implementing:
``register(email, password, display_name)``, ``login(email, password)``,
``refresh(refresh_token)`` and ``logout(user_id, refresh_token)``. The adapter
owns password hashing, persistence, refresh-token rotation and revocation.
"""

from flask import current_app, has_app_context, redirect, request, session
from flask_jwt_extended import decode_token
import hmac
import logging

from api.controllers.common import ok, public_user, require_principal, service, service_unavailable
from api.exceptions import ApiError, ErrorCode
from api.extensions import limiter


_security_flask_app = None
LOGGER = logging.getLogger(__name__)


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


@limiter.limit("10 per minute")
def register(body):
    auth = _auth_service()
    if auth is None or not callable(getattr(auth, "register", None)):
        service_unavailable("auth_service")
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


@limiter.limit("10 per minute")
def login(body):
    auth = _auth_service()
    if auth is None or not callable(getattr(auth, "login", None)):
        service_unavailable("auth_service")
    pair = auth.login(email=body["email"].strip().lower(), password=body["password"])
    return ok(_token_pair(pair))


@limiter.limit("10 per minute")
def refresh_tokens(body):
    auth = _auth_service()
    if auth is None or not callable(getattr(auth, "refresh", None)):
        service_unavailable("auth_service")
    if body.get("grant_type") != "refresh_token":
        raise ApiError(ErrorCode.BAD_REQUEST, "grant_type phải là refresh_token.")
    pair = auth.refresh(refresh_token=body["refresh_token"])
    return ok(_token_pair(pair))


def logout(body, user=None, token_info=None):
    principal = require_principal(user, token_info)
    auth = _auth_service()
    if auth is None or not callable(getattr(auth, "logout", None)):
        service_unavailable("auth_service")
    auth.logout(
        user_id=principal["id"],
        refresh_token=body["refresh_token"],
        access_jti=token_info.get("jti") if isinstance(token_info, dict) else None,
        access_exp=token_info.get("exp") if isinstance(token_info, dict) else None,
    )
    return "", 204


@limiter.limit("10 per minute")
def google_login():
    auth = _auth_service()
    google = getattr(auth, "google_oauth", None)
    if google is None:
        oauth = service("google_oauth_service")
        if oauth is None:
            service_unavailable("google_oauth_service")
        google = oauth
    redirect_uri = request.args.get("redirect_uri")
    allowlist = current_app.config.get("GOOGLE_EXTENSION_REDIRECT_ALLOWLIST", [])
    if redirect_uri:
        if redirect_uri not in allowlist:
            raise ApiError(ErrorCode.BAD_REQUEST, "Redirect OAuth không nằm trong allowlist.")
    else:
        redirect_uri = allowlist[0] if allowlist else "/api/v1/users/me"
    authorization_url, state, nonce, code_verifier = google.create_authorization_url(
        current_app.config["GOOGLE_REDIRECT_URI"]
    )
    session["google_oauth_state"] = state
    session["google_oauth_nonce"] = nonce
    session["google_oauth_code_verifier"] = code_verifier
    session["google_oauth_redirect_uri"] = redirect_uri
    return redirect(authorization_url, code=302)


@limiter.limit("10 per minute")
def google_callback(code=None, state=None, error=None):
    expected_state = session.get("google_oauth_state")
    nonce = session.get("google_oauth_nonce")
    code_verifier = session.get("google_oauth_code_verifier")
    success_redirect = session.get("google_oauth_redirect_uri")
    if error:
        session.pop("google_oauth_state", None)
        session.pop("google_oauth_nonce", None)
        session.pop("google_oauth_code_verifier", None)
        session.pop("google_oauth_redirect_uri", None)
        raise ApiError(ErrorCode.INVALID_OAUTH_TOKEN, "Google OAuth đã từ chối authorization.")
    if (
        not state
        or not expected_state
        or not hmac.compare_digest(str(state), str(expected_state))
        or not nonce
        or not code_verifier
        or not code
    ):
        raise ApiError(ErrorCode.INVALID_OAUTH_STATE)
    session.pop("google_oauth_state", None)
    session.pop("google_oauth_nonce", None)
    session.pop("google_oauth_code_verifier", None)
    session.pop("google_oauth_redirect_uri", None)

    oauth = service("google_oauth_service")
    if oauth is None:
        service_unavailable("google_oauth_service")
    try:
        profile = oauth.exchange_and_verify(
            code=code,
            nonce=nonce,
            code_verifier=code_verifier,
        )
    except ValueError as exc:
        message = str(exc)
        if "authorization code exchange failed" in message:
            raise ApiError(
                ErrorCode.INVALID_OAUTH_CODE,
                "Authorization code Google không hợp lệ, đã dùng hoặc đã hết hạn.",
            ) from exc
        if "nonce" in message:
            raise ApiError(ErrorCode.INVALID_OAUTH_TOKEN, "Nonce Google không hợp lệ.") from exc
        if "email is not verified" in message:
            raise ApiError(ErrorCode.OAUTH_EMAIL_NOT_VERIFIED) from exc
        raise ApiError(ErrorCode.INVALID_OAUTH_TOKEN) from exc
    except Exception as exc:
        LOGGER.warning("Google OAuth verification failed: %s", exc)
        raise ApiError(ErrorCode.INVALID_OAUTH_TOKEN) from exc

    auth = _auth_service()
    user = auth.google_login(profile, issue_tokens=False)
    ticket = auth.create_login_ticket(str(user.id))

    allowlist = current_app.config.get("GOOGLE_EXTENSION_REDIRECT_ALLOWLIST", [])
    if success_redirect not in allowlist and success_redirect != "/api/v1/users/me":
        raise ApiError(ErrorCode.BAD_REQUEST, "Redirect OAuth không nằm trong allowlist.")
    separator = "&" if "?" in success_redirect else "?"
    return redirect(f"{success_redirect}{separator}ticket={ticket}", code=302)


@limiter.limit("10 per minute")
def exchange_google_login_ticket(body):
    auth = _auth_service()
    if auth is None or not callable(getattr(auth, "exchange_login_ticket", None)):
        service_unavailable("auth_service")
    pair = auth.exchange_login_ticket(body["ticket"])
    return ok(_token_pair(pair))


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
    jti = claims.get("jti")
    is_revoked = getattr(auth, "is_access_token_revoked", None)
    if callable(is_revoked) and is_revoked(jti):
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
