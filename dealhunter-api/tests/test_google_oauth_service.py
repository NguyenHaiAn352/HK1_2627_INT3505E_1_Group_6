from types import SimpleNamespace
from unittest.mock import patch

import pytest
from flask import Flask

from api.services.google_oauth_service import GoogleOAuthService


@pytest.fixture
def app():
    app = Flask(__name__)
    app.config.update(
        GOOGLE_CLIENT_ID="client-id",
        GOOGLE_CLIENT_SECRET="client-secret",
        GOOGLE_REDIRECT_URI="http://localhost/callback",
        GOOGLE_SCOPES=["openid", "email", "profile"],
    )
    return app


def test_create_authorization_url(app):
    flow = SimpleNamespace(
        authorization_url=lambda **kwargs: ("https://accounts.google.com/auth", "unused"),
        code_verifier="pkce-verifier",
    )
    with app.app_context(), patch(
        "google_auth_oauthlib.flow.Flow.from_client_config",
        return_value=flow,
    ):
        url, state, nonce, verifier = GoogleOAuthService().create_authorization_url(
            "http://localhost/callback"
        )
        assert url.startswith("https://")
        assert len(state) >= 40
        assert len(nonce) >= 40
        assert verifier == "pkce-verifier"


def test_exchange_and_verify_success(app):
    flow = SimpleNamespace(
        code_verifier=None,
        oauth2session=SimpleNamespace(scope=[]),
        credentials=SimpleNamespace(id_token="id-token"),
        fetch_token=lambda **kwargs: None,
    )
    claims = {
        "iss": "https://accounts.google.com",
        "nonce": "expected-nonce",
        "email_verified": True,
        "sub": "google-sub",
        "email": " User@Example.COM ",
        "name": "Test User",
    }
    with app.app_context(), patch(
        "google_auth_oauthlib.flow.Flow.from_client_config",
        return_value=flow,
    ), patch(
        "google.oauth2.id_token.verify_oauth2_token",
        return_value=claims,
    ), patch(
        "google.auth.transport.requests.Request",
        return_value=object(),
    ):
        profile = GoogleOAuthService().exchange_and_verify(
            "code", "expected-nonce", "pkce-verifier"
        )
        assert profile["sub"] == "google-sub"
        assert profile["email"] == "user@example.com"
        assert flow.code_verifier == "pkce-verifier"


@pytest.mark.parametrize(
    "claims, message",
    [
        ({"iss": "evil.example", "nonce": "n", "email_verified": True, "sub": "1", "email": "a@b.com"}, "invalid issuer"),
        ({"iss": "accounts.google.com", "nonce": "wrong", "email_verified": True, "sub": "1", "email": "a@b.com"}, "invalid nonce"),
        ({"iss": "accounts.google.com", "nonce": "n", "email_verified": False, "sub": "1", "email": "a@b.com"}, "email is not verified"),
        ({"iss": "accounts.google.com", "nonce": "n", "email_verified": True, "sub": "", "email": "a@b.com"}, "missing Google subject or email"),
    ],
)
def test_exchange_and_verify_rejects_claims(app, claims, message):
    flow = SimpleNamespace(
        code_verifier=None,
        oauth2session=SimpleNamespace(scope=[]),
        credentials=SimpleNamespace(id_token="id-token"),
        fetch_token=lambda **kwargs: None,
    )
    with app.app_context(), patch(
        "google_auth_oauthlib.flow.Flow.from_client_config",
        return_value=flow,
    ), patch(
        "google.oauth2.id_token.verify_oauth2_token",
        return_value=claims,
    ), patch(
        "google.auth.transport.requests.Request",
        return_value=object(),
    ):
        with pytest.raises(ValueError, match=message):
            GoogleOAuthService().exchange_and_verify("code", "n")


def test_exchange_authorization_code_failure(app):
    def failed_fetch(**kwargs):
        raise RuntimeError("network failure")

    flow = SimpleNamespace(
        code_verifier=None,
        oauth2session=SimpleNamespace(scope=[]),
        credentials=SimpleNamespace(id_token="id-token"),
        fetch_token=failed_fetch,
    )
    with app.app_context(), patch(
        "google_auth_oauthlib.flow.Flow.from_client_config",
        return_value=flow,
    ):
        with pytest.raises(ValueError, match="authorization code exchange failed"):
            GoogleOAuthService().exchange_and_verify("bad-code", "nonce")
