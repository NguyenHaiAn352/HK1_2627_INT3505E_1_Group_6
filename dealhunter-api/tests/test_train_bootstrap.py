from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

import api.ml.train_bootstrap as bootstrap


class FakeScalars:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self, statement):
        return FakeScalars(self.rows)


def test_retrain_from_logs_requires_enough_interactions():
    session = FakeSession([SimpleNamespace(id=1)])
    recommender = SimpleNamespace()
    with patch.object(bootstrap.db, "session", session):
        with pytest.raises(RuntimeError, match="Need at least 50"):
            bootstrap.retrain_from_logs(recommender, 50)


def test_retrain_from_logs_requires_both_classes():
    interactions = [SimpleNamespace(id=index) for index in range(50)]
    session = FakeSession(interactions)
    recommender = SimpleNamespace(
        interaction_training_data=lambda rows: (
            ["example"] * len(rows),
            np.array([1] * len(rows)),
        )
    )
    with patch.object(bootstrap.db, "session", session):
        with pytest.raises(RuntimeError, match="both VIEW"):
            bootstrap.retrain_from_logs(recommender)


def test_retrain_from_logs_trains_successfully():
    interactions = [SimpleNamespace(id=index) for index in range(50)]
    session = FakeSession(interactions)
    recommender = SimpleNamespace(
        interaction_training_data=lambda rows: (
            ["example"] * len(rows),
            np.array([1] * 25 + [0] * 25),
        )
    )
    with patch.object(bootstrap.db, "session", session), patch.object(
        bootstrap, "train_ranker", return_value=50
    ) as train:
        assert bootstrap.retrain_from_logs(recommender) == 50
        train.assert_called_once()


def test_train_bootstrap_no_active_vouchers():
    flask_app = SimpleNamespace(app_context=lambda: null_context())
    app = SimpleNamespace(app=flask_app)
    recommender = SimpleNamespace(rebuild_index=lambda: 0)

    with patch.object(bootstrap, "create_app", return_value=app), patch.object(
        bootstrap, "VoucherRecommender", return_value=recommender
    ):
        with pytest.raises(RuntimeError, match="No active"):
            bootstrap.train_bootstrap()


class null_context:
    def __enter__(self):
        return None

    def __exit__(self, exc_type, exc, tb):
        return False


def test_train_bootstrap_synthetic_success():
    flask_app = SimpleNamespace(app_context=lambda: null_context())
    app = SimpleNamespace(app=flask_app)
    recommender = SimpleNamespace(
        rebuild_index=lambda: 10,
        active_semantic_backend="tfidf",
        bootstrap_training_data=lambda: (
            ["example"] * 20,
            np.array([1] * 10 + [0] * 10),
        ),
    )
    with patch.object(bootstrap, "create_app", return_value=app), patch.object(
        bootstrap, "VoucherRecommender", return_value=recommender
    ), patch.object(
        bootstrap, "train_ranker", return_value=20
    ) as train:
        assert bootstrap.train_bootstrap(retrain=False) == 20
        train.assert_called_once()


def test_train_bootstrap_rejects_single_class_synthetic():
    flask_app = SimpleNamespace(app_context=lambda: null_context())
    app = SimpleNamespace(app=flask_app)
    recommender = SimpleNamespace(
        rebuild_index=lambda: 10,
        active_semantic_backend="tfidf",
        bootstrap_training_data=lambda: (
            ["example"] * 20,
            np.array([1] * 20),
        ),
    )
    with patch.object(bootstrap, "create_app", return_value=app), patch.object(
        bootstrap, "VoucherRecommender", return_value=recommender
    ):
        with pytest.raises(RuntimeError, match="did not produce"):
            bootstrap.train_bootstrap(retrain=False)
