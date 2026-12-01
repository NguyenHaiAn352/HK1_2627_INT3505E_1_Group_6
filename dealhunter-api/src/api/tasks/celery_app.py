from celery import Celery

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
    imports=("api.tasks.collection_tasks",),
)
