"""Persistence operations for collection run records."""

from sqlalchemy import select

from api.database.connection import get_session
from api.models import CollectionRun


class CollectionRunRepository:
    def get(self, run_id):
        return get_session().get(CollectionRun, run_id)

    def list(self, *, platform_id=None, status=None):
        statement = select(CollectionRun)
        if platform_id is not None:
            statement = statement.where(CollectionRun.platform_id == platform_id)
        if status:
            statement = statement.where(CollectionRun.status == status)
        return get_session().scalars(
            statement.order_by(CollectionRun.started_at.desc(), CollectionRun.id.desc())
        ).all()

    def add(self, run):
        session = get_session()
        session.add(run)
        session.flush()
        return run
