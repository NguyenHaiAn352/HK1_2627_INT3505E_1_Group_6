"""Focused tests for Connexion route registration and Admin authorization."""

import unittest
from datetime import datetime, timezone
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
    def list_runs(requested_by, platform_id=None, status=None):
        return []

    @staticmethod
    def list_runs_page(
        requested_by,
        platform_id=None,
        status=None,
        page=1,
        page_size=20,
    ):
        return {
            "items": [],
            "page": page,
            "page_size": page_size,
            "total": 0,
        }

    @staticmethod
    def get_run(requested_by, run_id):
        return {
            "id": run_id,
            "platform_id": None,
            "source_type": "ACCESSTRADE",
            "triggered_by": "ADMIN",
            "status": "SUCCESS",
            "total_fetched": 2,
            "inserted_count": 1,
            "updated_count": 1,
            "error_message": None,
            "started_at": datetime.now(timezone.utc),
            "finished_at": datetime.now(timezone.utc),
        }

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

    def test_collection_jobs_routes_require_admin_auth(self):
        self.assertEqual(
            self.client.get("/api/v1/collection-jobs").status_code,
            401,
        )
        self.assertEqual(
            self.client.get(f"/api/v1/collection-jobs/{uuid4()}").status_code,
            401,
        )

    def test_collection_jobs_list_route_uses_service_for_admin(self):
        with self.api.app.app_context():
            token = create_access_token(identity=str(uuid4()))

        response = self.client.get(
            "/api/v1/collection-jobs?status=SUCCESS&page=3&page_size=7",
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["success"])
        self.assertEqual(payload["data"], [])
        self.assertEqual(payload["meta"]["page"], 3)
        self.assertEqual(payload["meta"]["page_size"], 7)
        self.assertEqual(payload["meta"]["total"], 0)

    def test_collection_job_detail_route_returns_service_result_for_admin(self):
        run_id = str(uuid4())
        with self.api.app.app_context():
            token = create_access_token(identity=str(uuid4()))

        response = self.client.get(
            f"/api/v1/collection-jobs/{run_id}",
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], run_id)
        self.assertEqual(response.json()["status"], "SUCCESS")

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
