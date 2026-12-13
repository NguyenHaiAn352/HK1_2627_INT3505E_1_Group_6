"""Security regression tests for IDOR, token revocation, expiry, and limits."""

import unittest
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

from flask_jwt_extended import create_access_token

from api.factory import create_app


class _SecurityAuthService:
    def __init__(self):
        self.revoked_jtis = set()

    def current_user_for_access_token(self, subject):
        return SimpleNamespace(role="USER")

    def is_access_token_revoked(self, jti):
        return jti in self.revoked_jtis


class _OwnerScopedServices:
    def __init__(self, owner_id):
        self.owner_id = str(owner_id)

    def get_preference(self, user_id, preference_id):
        if str(user_id) == self.owner_id and preference_id.startswith("111"):
            return {"id": preference_id, "keyword": "A-only"}
        return None

    def update_preference(self, user_id, preference_id, values):
        return self.get_preference(user_id, preference_id)

    def delete_preference(self, user_id, preference_id):
        return self.get_preference(user_id, preference_id) is not None

    def list_preferences(self, user_id, is_active=None):
        return []

    def create_preference(self, user_id, values):
        return None


class _OwnerScopedSavedVouchers:
    def __init__(self, owner_id):
        self.owner_id = str(owner_id)

    def list_saved_vouchers(self, user_id):
        return [] if str(user_id) != self.owner_id else [{"id": "111e8400-e29b-41d4-a716-446655440004"}]

    def unsave_voucher(self, user_id, saved_voucher_id):
        return str(user_id) == self.owner_id and saved_voucher_id.startswith("111")


class _OwnerScopedNotifications:
    def __init__(self, owner_id):
        self.owner_id = str(owner_id)

    def list_notifications(self, user_id, is_read=None):
        return [] if str(user_id) != self.owner_id else [{"id": "111e8400-e29b-41d4-a716-446655440005"}]

    def set_read_status(self, user_id, notification_id, is_read):
        if str(user_id) == self.owner_id and notification_id.startswith("111"):
            return {"id": notification_id, "is_read": is_read}
        return None


class SecurityControlTests(unittest.TestCase):
    def setUp(self):
        self.user_a = uuid4()
        self.user_b = uuid4()
        self.auth = _SecurityAuthService()
        self.api = create_app({
            "TESTING": True,
            "AUTO_CREATE_DB": False,
            "JWT_SECRET_KEY": "security-test-key-that-is-at-least-32-characters",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "RATELIMIT_STORAGE_URI": "memory://",
        })
        self.client = self.api.test_client()
        self.api.app.extensions["auth_service"] = self.auth

    def _token(self, identity, expires_delta=None):
        with self.api.app.app_context():
            kwargs = {"identity": str(identity)}
            if expires_delta is not None:
                kwargs["expires_delta"] = expires_delta
            return create_access_token(**kwargs)

    def test_user_a_cannot_read_or_update_user_b_preference(self):
        scoped = _OwnerScopedServices(self.user_a)
        self.api.app.extensions["preference_service"] = scoped
        token = self._token(self.user_a)
        headers = {"Authorization": f"Bearer {token}"}
        preference_b = "222e8400-e29b-41d4-a716-446655440003"

        read = self.client.get(
            f"/api/v1/preferences/{preference_b}",
            headers=headers,
        )
        update = self.client.patch(
            f"/api/v1/preferences/{preference_b}",
            json={"keyword": "attacker-write"},
            headers=headers,
        )
        delete = self.client.delete(
            f"/api/v1/preferences/{preference_b}",
            headers=headers,
        )

        self.assertEqual(read.status_code, 404)
        self.assertEqual(update.status_code, 404)
        self.assertEqual(delete.status_code, 404)

    def test_user_a_cannot_unsave_user_b_saved_voucher(self):
        scoped = _OwnerScopedSavedVouchers(self.user_a)
        self.api.app.extensions["saved_voucher_service"] = scoped
        token = self._token(self.user_a)

        response = self.client.delete(
            "/api/v1/saved-vouchers/222e8400-e29b-41d4-a716-446655440004",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 404)

    def test_user_a_cannot_mark_user_b_notification(self):
        scoped = _OwnerScopedNotifications(self.user_a)
        self.api.app.extensions["notification_service"] = scoped
        token = self._token(self.user_a)

        response = self.client.patch(
            "/api/v1/notifications/222e8400-e29b-41d4-a716-446655440005",
            json={"is_read": True},
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 404)

    def test_revoked_access_token_is_rejected(self):
        token = self._token(self.user_a)
        with self.api.app.app_context():
            from flask_jwt_extended import decode_token
            jti = decode_token(token)["jti"]
        self.auth.revoked_jtis.add(jti)

        response = self.client.get(
            "/api/v1/users/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 401)

    def test_expired_access_token_is_rejected(self):
        token = self._token(self.user_a, timedelta(seconds=-1))
        response = self.client.get(
            "/api/v1/users/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 401)

    def test_login_and_voucher_endpoints_are_rate_limited(self):
        auth_response = None
        for _ in range(12):
            auth_response = self.client.post(
                "/api/v1/auth/login",
                json={"email": "test@example.com", "password": "wrong"},
            )
        self.assertEqual(auth_response.status_code, 429)

        voucher_response = None
        for _ in range(31):
            voucher_response = self.client.get(
                "/api/v1/vouchers",
            )
        self.assertEqual(voucher_response.status_code, 429)


if __name__ == "__main__":
    unittest.main()
