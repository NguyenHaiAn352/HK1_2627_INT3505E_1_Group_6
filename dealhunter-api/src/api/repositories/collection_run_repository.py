"""Persistence operations for collection run records."""

from sqlalchemy import func, select

from api.database.connection import get_session
from api.models import CollectionRun


class CollectionRunRepository:
    def get(self, run_id):
        return get_session().get(CollectionRun, run_id)

    @staticmethod
    def _filtered_statement(statement, *, platform_id=None, status=None):
        if platform_id is not None:
            statement = statement.where(CollectionRun.platform_id == platform_id)
        if status:
            statement = statement.where(CollectionRun.status == status)
        return statement

    def list(self, *, platform_id=None, status=None, limit=None, offset=0):
        statement = self._filtered_statement(
            select(CollectionRun),
            platform_id=platform_id,
            status=status,
        )
        statement = statement.order_by(
            CollectionRun.started_at.desc(), CollectionRun.id.desc()
        )
        if limit is not None:
            statement = statement.offset(offset).limit(limit)
        return get_session().scalars(
            statement
        ).all()

    def count(self, *, platform_id=None, status=None):
        statement = self._filtered_statement(
            select(func.count(CollectionRun.id)),
            platform_id=platform_id,
            status=status,
        )
        return get_session().scalar(statement) or 0

    def add(self, run):
        session = get_session()
        session.add(run)
        session.flush()
        return run
