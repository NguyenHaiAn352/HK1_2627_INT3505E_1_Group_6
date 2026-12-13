from celery import Celery
from celery.schedules import crontab

from api.config import Config


celery_app = Celery(
    "dealhunter",
    broker=Config.CELERY_BROKER_URL,
    backend=Config.CELERY_RESULT_BACKEND,
)
celery_app.conf.update(
    task_track_started=True,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    imports=("api.tasks.collection_tasks", "api.tasks.ml_tasks"),
    timezone="Asia/Ho_Chi_Minh",
    enable_utc=True,
    beat_schedule={
        "accesstrade-sync-morning": {
            "task": "api.tasks.collection_tasks.enqueue_scheduled_collection",
            "schedule": crontab(hour=8, minute=0),
        },
        "accesstrade-sync-evening": {
            "task": "api.tasks.collection_tasks.enqueue_scheduled_collection",
            "schedule": crontab(hour=20, minute=0),
        },
        "expire-vouchers-daily": {
            "task": "api.tasks.collection_tasks.expire_vouchers",
            "schedule": crontab(hour=0, minute=15),
        },
        "retrain-voucher-ranker-daily": {
            "task": "api.tasks.ml_tasks.retrain_voucher_ranker",
            "schedule": crontab(hour=1, minute=30),
        },
    },
)
