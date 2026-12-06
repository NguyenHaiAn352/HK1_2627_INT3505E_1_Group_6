"""Integration tests for paginated collection-job listing."""

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

from api.extensions import db
from api.factory import create_app
from api.models import CollectionRun
from flask_jwt_extended import create_access_token


class _AdminAuthService:
    @staticmethod
    def current_user_for_access_token(_subject):
        return SimpleNamespace(role="ADMIN")


class CollectionJobPaginationTests(unittest.TestCase):
    def setUp(self):
        self.api = create_app(
            {
                "TESTING": True,
                "AUTO_CREATE_DB": False,
                "JWT_SECRET_KEY": "test-only-signing-key-that-is-at-least-32-bytes-long",
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            }
        )
        self.app = self.api.app
        self.client = self.api.test_client()
        self.app.extensions["auth_service"] = _AdminAuthService()
        with self.app.app_context():
            db.create_all()
            started_at = datetime(2026, 12, 1, tzinfo=timezone.utc)
            for index in range(5):
                run = CollectionRun(
                    triggered_by="ADMIN",
                    status="SUCCESS",
                    total_fetched=index,
                    started_at=started_at + timedelta(minutes=index),
                )
                db.session.add(run)
            db.session.add(
                CollectionRun(
                    triggered_by="ADMIN",
                    status="FAILED",
                    started_at=started_at + timedelta(minutes=10),
                )
            )
            db.session.commit()
            self.token = create_access_token(identity=str(uuid4()))

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()

    def test_collection_jobs_are_filtered_and_paginated(self):
        response = self.client.get(
            "/api/v1/collection-jobs?status=SUCCESS&page=2&page_size=2",
            headers={"Authorization": f"Bearer {self.token}"},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["success"])
        self.assertEqual(payload["meta"]["page"], 2)
        self.assertEqual(payload["meta"]["page_size"], 2)
        self.assertEqual(payload["meta"]["total"], 5)
        self.assertEqual(
            [row["total_fetched"] for row in payload["data"]],
            [2, 1],
        )

    def test_legacy_collection_runs_route_still_returns_full_list(self):
        with self.app.app_context():
            token = create_access_token(identity=str(uuid4()))

        response = self.client.get(
            "/api/v1/collection-runs",
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIsInstance(response.json(), list)
        self.assertEqual(len(response.json()), 6)


if __name__ == "__main__":
    unittest.main()
