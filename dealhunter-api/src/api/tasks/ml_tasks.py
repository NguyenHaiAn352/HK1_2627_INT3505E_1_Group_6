"""Scheduled model retraining from collected voucher interactions."""

import logging

from sqlalchemy import func, select

from api.tasks.celery_app import celery_app

LOGGER = logging.getLogger(__name__)


@celery_app.task(name="api.tasks.ml_tasks.retrain_voucher_ranker")
def retrain_voucher_ranker():
    from api.extensions import db
    from api.factory import create_app
    from api.ml.train_bootstrap import (
        MIN_INTERACTIONS_FOR_RETRAIN,
        retrain_from_logs,
    )
    from api.models import UserInteraction

    application = create_app().app
    with application.app_context():
        interaction_count = db.session.scalar(
            select(func.count(UserInteraction.id))
        ) or 0
        if interaction_count < MIN_INTERACTIONS_FOR_RETRAIN:
            LOGGER.info(
                "Skipping ranker retraining: %d/%d interactions.",
                interaction_count,
                MIN_INTERACTIONS_FOR_RETRAIN,
            )
            return {"trained": False, "interaction_count": interaction_count}

        recommender = application.extensions["voucher_recommender"]
        indexed_count = recommender.rebuild_index()
        try:
            training_rows = retrain_from_logs(recommender)
        except RuntimeError as exc:
            LOGGER.info("Skipping ranker retraining: %s", exc)
            return {
                "trained": False,
                "interaction_count": interaction_count,
                "reason": str(exc),
            }
        LOGGER.info(
            "Retrained voucher ranker with %d examples and %d indexed vouchers.",
            training_rows,
            indexed_count,
        )
        return {
            "trained": True,
            "interaction_count": interaction_count,
            "training_rows": training_rows,
            "indexed_vouchers": indexed_count,
        }
