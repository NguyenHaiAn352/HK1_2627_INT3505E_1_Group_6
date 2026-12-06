"""Celery entry points for queued data collection runs."""

from api.tasks.celery_app import celery_app


@celery_app.task(name="api.tasks.collection_tasks.collect_platforms")
def collect_platforms(run_id):
    from api.factory import create_app
    from api.services.collection_service import CollectionService

    application = create_app().app
    with application.app_context():
        return CollectionService().execute_queued_run(run_id)


@celery_app.task(name="api.tasks.collection_tasks.enqueue_scheduled_collection")
def enqueue_scheduled_collection():
    from api.factory import create_app
    from api.services.collection_service import CollectionService

    application = create_app().app
    with application.app_context():
        run = CollectionService().trigger_run(
            requested_by=None,
            triggered_by="SCHEDULER",
        )
    return str(run["id"])


@celery_app.task(name="api.tasks.collection_tasks.expire_vouchers")
def expire_vouchers():
    from api.factory import create_app
    from api.services.voucher_services import VoucherService

    application = create_app().app
    with application.app_context():
        expired_count = VoucherService().expire_vouchers()
    return expired_count
