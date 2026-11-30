"""Focused tests for API route registration and Admin authorization."""

import unittest

from src.api.factory import create_app


class ApiRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = create_app(
            {
                "TESTING": True,
                "JWT_SECRET_KEY": "test-only-signing-key",
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            }
        )
        self.client = self.app.test_client()

    def test_requested_routes_are_registered(self) -> None:
        routes = {
            (rule.rule, method)
            for rule in self.app.url_map.iter_rules()
            for method in rule.methods
            if method not in {"HEAD", "OPTIONS"}
        }
        self.assertTrue(
            {
                ("/api/v1/platforms", "GET"),
                ("/api/v1/platforms", "POST"),
                ("/api/v1/platforms/<platform_id>", "PATCH"),
                ("/api/v1/vouchers", "GET"),
                ("/api/v1/vouchers/<voucher_id>", "GET"),
                ("/api/v1/vouchers/<voucher_id>", "PATCH"),
                ("/api/v1/vouchers/<voucher_id>", "DELETE"),
                ("/api/v1/collection-jobs/sync-now", "POST"),
            }.issubset(routes)
        )

    def test_admin_endpoint_requires_jwt_and_returns_api_envelope(self) -> None:
        response = self.client.post(
            "/api/v1/platforms",
            json={"name": "Test", "slug": "test"},
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            set(response.json),
            {"success", "data", "error", "meta"},
        )
        self.assertFalse(response.json["success"])


if __name__ == "__main__":
    unittest.main()
