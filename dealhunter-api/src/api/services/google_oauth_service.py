import secrets
import logging

from flask import current_app

LOGGER = logging.getLogger(__name__)


class GoogleOAuthService:
    def create_authorization_url(self, redirect_uri):
        from google_auth_oauthlib.flow import Flow

        flow = Flow.from_client_config(
            {
                "web": {
                    "client_id": current_app.config["GOOGLE_CLIENT_ID"],
                    "client_secret": current_app.config["GOOGLE_CLIENT_SECRET"],
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
            },
            scopes=current_app.config["GOOGLE_SCOPES"],
            redirect_uri=redirect_uri,
        )
        state = secrets.token_urlsafe(32)
        nonce = secrets.token_urlsafe(32)
        authorization_url, _ = flow.authorization_url(
            access_type="online",
            prompt="select_account",
            state=state,
            nonce=nonce,
        )
        return authorization_url, state, nonce, flow.code_verifier

    def exchange_and_verify(self, code, nonce, code_verifier=None):
        from google_auth_oauthlib.flow import Flow
        from google.oauth2 import id_token
        from google.auth.transport.requests import Request

        flow = Flow.from_client_config(
            {
                "web": {
                    "client_id": current_app.config["GOOGLE_CLIENT_ID"],
                    "client_secret": current_app.config["GOOGLE_CLIENT_SECRET"],
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
            },
            scopes=current_app.config["GOOGLE_SCOPES"],
            redirect_uri=current_app.config["GOOGLE_REDIRECT_URI"],
        )
        if code_verifier:
            flow.code_verifier = code_verifier
        flow.oauth2session.scope = None
        try:
            flow.fetch_token(code=code)
        except Exception as exc:
            LOGGER.warning("Google authorization-code exchange failed: %s", exc)
            raise ValueError("authorization code exchange failed") from exc
        credentials = flow.credentials
        claims = id_token.verify_oauth2_token(
            credentials.id_token,
            Request(),
            audience=current_app.config["GOOGLE_CLIENT_ID"],
        )
        if claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
            raise ValueError("invalid issuer")
        if claims.get("nonce") != nonce:
            raise ValueError("invalid nonce")
        if claims.get("email_verified") is not True:
            raise ValueError("email is not verified")
        if not claims.get("sub") or not claims.get("email"):
            raise ValueError("missing Google subject or email")
        return {
            "sub": claims["sub"],
            "email": str(claims["email"]).strip().lower(),
            "name": claims.get("name"),
        }
