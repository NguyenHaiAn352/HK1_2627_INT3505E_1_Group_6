"""Focused tests for Connexion route registration and Admin authorization."""

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from api.factory import create_app
from flask_jwt_extended import create_access_token
from api.services.saved_voucher_services import parse_uuid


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


class _UserService:
    deleted = []

    @classmethod
    def delete_user(cls, user_id):
        cls.deleted.append(str(user_id))
        return str(user_id) != "00000000-0000-0000-0000-000000000000"


class _CatalogService:
    @staticmethod
    def get_platform(platform_id):
        parse_uuid(platform_id)
        return None

    @staticmethod
    def create_platform(created_by=None, **values):
        now = datetime.now(timezone.utc)
        return {
            "id": uuid4(),
            "external_merchant_id": values.get("external_merchant_id"),
            "name": values["name"],
            "slug": values["slug"],
            "logo_url": values.get("logo_url"),
            "base_url": values.get("base_url"),
            "status": values.get("status", "ACTIVE"),
            "created_at": now,
            "updated_at": now,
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
        self.api.app.extensions["user_service"] = _UserService()
        self.api.app.extensions["catalog_service"] = _CatalogService()
        _UserService.deleted = []

    def test_collection_sync_route_is_registered_and_requires_admin_auth(self):
        response = self.client.post("/api/v1/collection-jobs/sync-now")

        self.assertEqual(response.status_code, 401)

    def test_users_route_is_registered_and_requires_auth(self):
        response = self.client.get("/api/v1/users")

        self.assertEqual(response.status_code, 401)

    def test_delete_user_route_requires_auth(self):
        response = self.client.delete(f"/api/v1/users/{uuid4()}")

        self.assertEqual(response.status_code, 401)

    def test_admin_can_delete_user(self):
        user_id = uuid4()
        with self.api.app.app_context():
            token = create_access_token(identity=str(uuid4()))

        response = self.client.delete(
            f"/api/v1/users/{user_id}",
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 204)
        self.assertIn(str(user_id), _UserService.deleted)

    def test_delete_current_user_route_invokes_service(self):
        user_id = uuid4()
        with self.api.app.app_context():
            token = create_access_token(identity=str(user_id))

        response = self.client.delete(
            "/api/v1/users/me",
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 204)
        self.assertIn(str(user_id), _UserService.deleted)

    def test_admin_can_create_platform(self):
        with self.api.app.app_context():
            token = create_access_token(identity=str(uuid4()))

        response = self.client.post(
            "/api/v1/platforms",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={
                "name": "Shopee Test",
                "slug": "shopee-test",
                "status": "ACTIVE",
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["data"]["name"], "Shopee Test")

    def test_get_platform_rejects_invalid_uuid_as_400_not_422(self):
        response = self.client.get("/api/v1/platforms/not-a-uuid")

        self.assertEqual(response.status_code, 400)
        self.assertNotEqual(response.status_code, 422)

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

    def test_spa_root_serves_index_when_dist_is_available(self):
        response = self.client.get("/")
        if response.status_code == 404:
            self.skipTest("Frontend dist is not built in this test environment")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("content-type"), "text/html; charset=utf-8")


if __name__ == "__main__":
    unittest.main()
