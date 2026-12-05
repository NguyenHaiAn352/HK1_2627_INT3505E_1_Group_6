"""Focused tests for Connexion route registration and Admin authorization."""

import unittest
from types import SimpleNamespace
from uuid import uuid4

from api.factory import create_app
from flask_jwt_extended import create_access_token


class _AdminAuthService:
    @staticmethod
    def current_user_for_access_token(_subject):
        return SimpleNamespace(role="ADMIN")


class _CollectionService:
    @staticmethod
    def sync_access_trade_now(requested_by):
        return {
            "collection_run_id": str(uuid4()),
            "total_fetched": 2,
            "inserted_count": 1,
            "updated_count": 1,
            "skipped_count": 0,
        }


class ApiRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api = create_app(
            {
                "TESTING": True,
                "AUTO_CREATE_DB": False,
                "JWT_SECRET_KEY": "test-only-signing-key-that-is-at-least-32-bytes-long",
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            }
        )
        self.client = self.api.test_client()
        self.api.app.extensions["auth_service"] = _AdminAuthService()
        self.api.app.extensions["collection_service"] = _CollectionService()

    def test_collection_sync_route_is_registered_and_requires_admin_auth(self):
        response = self.client.post("/api/v1/collection-jobs/sync-now")

        self.assertEqual(response.status_code, 401)

    def test_users_route_is_registered_and_requires_auth(self):
        response = self.client.get("/api/v1/users")

        self.assertEqual(response.status_code, 401)

    def test_collection_sync_route_invokes_registered_service_for_admin(self):
        with self.api.app.app_context():
            token = create_access_token(identity=str(uuid4()))

        response = self.client.post(
            "/api/v1/collection-jobs/sync-now",
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["success"])
        self.assertEqual(payload["data"]["total_fetched"], 2)
        self.assertEqual(payload["data"]["inserted_count"], 1)


if __name__ == "__main__":
    unittest.main()
