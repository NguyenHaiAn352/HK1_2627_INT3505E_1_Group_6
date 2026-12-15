import unittest
from types import SimpleNamespace
from uuid import uuid4

from api.factory import create_app


class _GoogleOAuthService:
    @staticmethod
    def create_authorization_url(_redirect_uri):
        return (
            "https://accounts.google.com/o/oauth2/auth",
            "test-state",
            "test-nonce",
            "test-code-verifier",
        )

    @staticmethod
    def exchange_and_verify(code, nonce, code_verifier=None):
        if code != "test-code" or nonce != "test-nonce":
            raise ValueError("invalid nonce")
        return {
            "sub": "google-subject-123",
            "email": "google@example.com",
            "name": "Google User",
        }


class _SuccessfulAuthService:
    def google_login(self, profile, *, issue_tokens=True):
        return SimpleNamespace(id=uuid4())

    @staticmethod
    def create_login_ticket(user_id):
        return "ticket-" + "a" * 48

    @staticmethod
    def exchange_login_ticket(ticket):
        if ticket != "ticket-" + "a" * 48:
            raise RuntimeError("invalid ticket")
        return {
            "access_token": "access",
            "refresh_token": "refresh",
            "token_type": "Bearer",
            "expires_in": 900,
            "refresh_expires_in": 2592000,
        }


class _FailedExchangeOAuthService:
    @staticmethod
    def create_authorization_url(_redirect_uri):
        return (
            "https://accounts.google.com/o/oauth2/auth",
            "test-state",
            "test-nonce",
            "test-code-verifier",
        )

    @staticmethod
    def exchange_and_verify(code, nonce, code_verifier=None):
        raise ValueError("authorization code exchange failed")


class GoogleOAuthRouteTests(unittest.TestCase):
    def setUp(self):
        self.api = create_app(
            {
                "TESTING": True,
                "AUTO_CREATE_DB": False,
                "JWT_SECRET_KEY": "test-only-signing-key-that-is-at-least-32-bytes-long",
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "GOOGLE_REDIRECT_URI": "https://hk1-2627-int3505e-1-group-6.onrender.com/api/v1/auth/google/callback",
                "GOOGLE_EXTENSION_REDIRECT_ALLOWLIST": [
                    "chrome-extension://test-extension-id/"
                ],
            }
        )
        self.client = self.api.test_client()
        self.api.app.extensions["google_oauth_service"] = _GoogleOAuthService()

    def test_google_initiate_redirects_and_stores_signed_session_state(self):
        response = self.client.get("/api/v1/auth/google", follow_redirects=False)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"],
            "https://accounts.google.com/o/oauth2/auth",
        )

    def test_public_google_callback_redirect_is_exact(self):
        self.assertEqual(
            self.api.app.config["GOOGLE_REDIRECT_URI"],
            "https://hk1-2627-int3505e-1-group-6.onrender.com/api/v1/auth/google/callback",
        )
    def test_google_callback_rejects_invalid_state(self):
        self.client.get("/api/v1/auth/google", follow_redirects=False)
        response = self.client.get(
            "/api/v1/auth/google/callback?code=test-code&state=wrong-state"
        )

        self.assertEqual(response.status_code, 400)

    def test_google_callback_accepts_google_extra_query_parameters(self):
        response = self.client.get(
            "/api/v1/auth/google/callback"
            "?code=test-code&state=wrong-state"
            "&iss=https%3A%2F%2Faccounts.google.com"
            "&scope=email+profile+openid"
            "&authuser=0&hd=vnu.edu.vn&prompt=consent"
            "&error_description=Test&error_uri=https%3A%2F%2Faccounts.google.com%2F"
        )

        self.assertEqual(response.status_code, 400)
        self.assertNotEqual(response.status_code, 422)

    def test_redirect_outside_allowlist_is_rejected(self):
        response = self.client.get(
            "/api/v1/auth/google?redirect_uri=https://attacker.example/callback"
        )

        self.assertEqual(response.status_code, 400)

    def test_failed_authorization_code_exchange_has_specific_error(self):
        self.api.app.extensions["google_oauth_service"] = _FailedExchangeOAuthService()
        self.client.get("/api/v1/auth/google", follow_redirects=False)
        response = self.client.get(
            "/api/v1/auth/google/callback"
            "?code=fake-code&state=test-state",
            follow_redirects=False,
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["code"], "INVALID_OAUTH_CODE")

    def test_successful_google_callback_creates_one_time_ticket(self):
        self.api.app.extensions["auth_service"] = _SuccessfulAuthService()
        response = self.client.get("/api/v1/auth/google", follow_redirects=False)
        response = self.client.get(
            "/api/v1/auth/google/callback"
            "?code=test-code&state=test-state",
            follow_redirects=False,
        )

        self.assertEqual(response.status_code, 302)
        self.assertIn("ticket=ticket-", response.headers["Location"])
        self.assertNotIn("access_token", response.headers["Location"])
        self.assertNotIn("refresh_token", response.headers["Location"])


if __name__ == "__main__":
    unittest.main()
