import secrets

from flask import current_app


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
            include_granted_scopes="true",
            prompt="select_account",
            state=state,
            nonce=nonce,
        )
        return authorization_url, state, nonce

    def exchange_and_verify(self, code, nonce):
        from google_auth_oauthlib.flow import Flow
        from google.oauth2 import id_token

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
        flow.fetch_token(code=code)
        credentials = flow.credentials
        claims = id_token.verify_oauth2_token(
            credentials.id_token,
            None,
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
