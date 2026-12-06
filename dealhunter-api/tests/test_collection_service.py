"""Tests for AccessTrade synchronization and legacy admin login compatibility."""

from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from argon2 import PasswordHasher
from flask import Flask
from flask_jwt_extended import JWTManager, decode_token
from werkzeug.security import generate_password_hash

from api.exceptions import ApiError
from api.services.auth_service import AuthService
from api.services.collection_service import CollectionService


class _CollectionRunRepository:
    def __init__(self):
        self.runs = {}

    def add(self, run):
        run.id = uuid4()
        self.runs[run.id] = run

    def get(self, run_id):
        return self.runs.get(run_id)


class _VoucherRepository:
    def __init__(self, runs):
        self.runs = runs
        self.rows = None

    def upsert_batch(self, run_id, vouchers, *, total_fetched):
        self.rows = list(vouchers)
        run = self.runs.get(run_id)
        run.total_fetched = total_fetched
        run.inserted_count = len(vouchers)
        run.updated_count = 0
        run.status = "SUCCESS"
        run.finished_at = datetime.now(timezone.utc)


class CollectionServiceTests(TestCase):
    def test_sync_captures_run_id_before_transaction_expires_model(self):
        class ExpiringRun:
            def __init__(self, **values):
                self.__dict__.update(values)
                self._id = None
                self.expired = False

            @property
            def id(self):
                if self.expired:
                    raise RuntimeError("run ID accessed after transaction commit")
                return self._id

            @id.setter
            def id(self, value):
                self._id = value

        class Repository(_CollectionRunRepository):
            def add(self, run):
                run.id = uuid4()
                self.runs[run.id] = run
                self.run = run

        repository = Repository()

        @contextmanager
        def expire_after_commit():
            try:
                yield
            finally:
                repository.run.expired = True

        service = CollectionService(
            repository=repository,
            unit_of_work=expire_after_commit,
        )

        def collect_and_store(run_id):
            self.assertEqual(run_id, repository.run._id)
            repository.run.total_fetched = 1
            repository.run.inserted_count = 1
            repository.run.updated_count = 0

        service._collect_and_store = collect_and_store
        with patch("api.services.collection_service.CollectionRun", ExpiringRun):
            result = service.sync_access_trade_now(requested_by="admin-id")

        self.assertEqual(result["collection_run_id"], repository.run._id)
        self.assertEqual(result["inserted_count"], 1)

    @patch("modules.collectors.accesstrade_collector.AccesstradeAPICollector")
    def test_sync_skips_unsupported_offers_and_upserts_supported_vouchers(
        self, collector_class
    ):
        collector_class.return_value.fetch_flattened.return_value = [
            {"id": "unknown-merchant", "merchant": "unsupported", "name": "Deal"},
            {
                "id": "tiki-1",
                "merchant": "tikivn",
                "name": "Giảm 35K cho đơn từ 399K",
                "coupons": [],
            },
        ]
        runs = _CollectionRunRepository()
        vouchers = _VoucherRepository(runs.runs)
        service = CollectionService(
            repository=runs,
            vouchers=vouchers,
            unit_of_work=nullcontext,
        )

        result = service.sync_access_trade_now(requested_by="admin-id")

        self.assertEqual(result["total_fetched"], 2)
        self.assertEqual(result["inserted_count"], 1)
        self.assertEqual(result["updated_count"], 0)
        self.assertEqual(result["skipped_count"], 1)
        self.assertEqual(len(vouchers.rows), 1)
        self.assertEqual(vouchers.rows[0]["platform_slug"], "tiki")
        self.assertEqual(runs.get(result["collection_run_id"]).status, "SUCCESS")

    def test_sync_maps_database_failure_to_service_unavailable(self):
        class FailingRepository:
            @staticmethod
            def add(_run):
                raise RuntimeError("database unavailable")

        service = CollectionService(
            repository=FailingRepository(),
            unit_of_work=nullcontext,
        )

        with self.assertRaises(ApiError) as raised:
            service.sync_access_trade_now(requested_by="admin-id")

        self.assertEqual(raised.exception.status, 503)

    def test_scheduled_collection_run_is_marked_and_queued(self):
        runs = _CollectionRunRepository()
        service = CollectionService(
            repository=runs,
            unit_of_work=nullcontext,
        )

        with patch("api.tasks.collection_tasks.collect_platforms.delay") as enqueue:
            result = service.trigger_run(
                requested_by=None,
                triggered_by="SCHEDULER",
            )

        run = runs.get(result["id"])
        self.assertEqual(run.triggered_by, "SCHEDULER")
        self.assertEqual(run.status, "PENDING")
        enqueue.assert_called_once_with(str(result["id"]))

    def test_login_upgrades_seeded_werkzeug_password_hash_and_issues_admin_jwt(self):
        admin = SimpleNamespace(
            id=uuid4(),
            email="admin@dealhunter.vn",
            role="ADMIN",
            password_hash=generate_password_hash("test-password"),
        )

        class Users:
            @staticmethod
            def get_by_email(email):
                return admin if email == admin.email else None

        class Tokens:
            @staticmethod
            def add(token):
                return token

        app = Flask(__name__)
        app.config.update(
            JWT_SECRET_KEY="test-only-secret-key-that-is-at-least-32-bytes",
            JWT_ACCESS_TOKEN_EXPIRES=900,
        )
        JWTManager(app)
        service = AuthService(
            users=Users(),
            tokens=Tokens(),
            unit_of_work=nullcontext,
        )

        with app.app_context():
            pair = service.login(admin.email, "test-password")
            claims = decode_token(pair["access_token"])

        self.assertEqual(claims["sub"], str(admin.id))
        self.assertEqual(claims["role"], "ADMIN")
        self.assertTrue(admin.password_hash.startswith("$argon2"))
        self.assertTrue(PasswordHasher().verify(admin.password_hash, "test-password"))
