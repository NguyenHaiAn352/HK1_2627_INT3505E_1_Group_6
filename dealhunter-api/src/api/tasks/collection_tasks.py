"""Celery entry points for queued data collection runs."""

from api.tasks.celery_app import celery_app


@celery_app.task(name="api.tasks.collection_tasks.collect_platforms")
def collect_platforms(run_id):
    from api.factory import create_app
    from api.services.collection_service import CollectionService

    application = create_app().app
    with application.app_context():
        return CollectionService().execute_queued_run(run_id)
