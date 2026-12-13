"""Train the initial voucher ranker or retrain it from interaction logs."""

from __future__ import annotations

import argparse
import logging

from sqlalchemy import select

from api.extensions import db
from api.factory import create_app
from api.ml.recommender import (
    ARTIFACT_PATH,
    EMBEDDING_CACHE_PATH,
    VoucherRecommender,
    train_ranker,
)
from api.models import UserInteraction

LOGGER = logging.getLogger(__name__)
MIN_INTERACTIONS_FOR_RETRAIN = 50


def retrain_from_logs(
    recommender: VoucherRecommender,
    minimum_interactions: int = MIN_INTERACTIONS_FOR_RETRAIN,
) -> int:
    interactions = db.session.scalars(
        select(UserInteraction).order_by(UserInteraction.created_at.asc())
    ).all()
    if len(interactions) < minimum_interactions:
        raise RuntimeError(
            f"Need at least {minimum_interactions} interactions; "
            f"found {len(interactions)}."
        )
    examples, labels = recommender.interaction_training_data(interactions)
    if len(set(labels.tolist())) < 2:
        raise RuntimeError(
            "Retraining needs both VIEW events and COPY_CODE/CLICK_LINK events."
        )
    LOGGER.info(
        "Training ranker from %d interactions (%d positive, %d negative).",
        len(labels),
        int(labels.sum()),
        int(len(labels) - labels.sum()),
    )
    return train_ranker(examples, labels, ARTIFACT_PATH)


def train_bootstrap(retrain: bool = False) -> int:
    connexion_app = create_app({"AUTO_CREATE_DB": False})
    flask_app = connexion_app.app
    recommender = VoucherRecommender()
    with flask_app.app_context():
        indexed = recommender.rebuild_index()
        if not indexed:
            raise RuntimeError("No active, unexpired vouchers are available to train.")
        LOGGER.info(
            "Prepared %d voucher embeddings/index using %s.",
            indexed,
            recommender.active_semantic_backend,
        )
        if recommender.active_semantic_backend in {"onnx", "sentence-transformers"}:
            LOGGER.info("Voucher embedding cache: %s", EMBEDDING_CACHE_PATH)
        if retrain:
            rows = retrain_from_logs(recommender)
        else:
            examples, labels = recommender.bootstrap_training_data()
            if len(set(labels.tolist())) < 2:
                raise RuntimeError(
                    "Synthetic bootstrap did not produce both relevance classes."
                )
            LOGGER.info(
                "Training bootstrap ranker with %d examples (%d relevant, %d irrelevant).",
                len(labels),
                int(labels.sum()),
                int(len(labels) - labels.sum()),
            )
            rows = train_ranker(examples, labels, ARTIFACT_PATH)
    LOGGER.info(
        "Trained voucher ranker with %d examples from %d active vouchers: %s",
        rows,
        indexed,
        ARTIFACT_PATH,
    )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--retrain",
        action="store_true",
        help="Train from user_interactions instead of synthetic bootstrap data.",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    train_bootstrap(retrain=args.retrain)


if __name__ == "__main__":
    main()
