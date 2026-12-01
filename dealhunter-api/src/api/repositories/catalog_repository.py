"""Persistence operations for merchant platforms."""

from sqlalchemy import select

from api.database.connection import get_session
from api.models import Platform


class CatalogRepository:
    def list_platforms(self, status=None):
        statement = select(Platform)
        if status:
            statement = statement.where(Platform.status == status)
        statement = statement.order_by(Platform.name.asc(), Platform.id.asc())
        return get_session().scalars(statement).all()

    def get_platform(self, platform_id):
        return get_session().get(Platform, platform_id)

    def get_by_slug(self, slug):
        return get_session().scalar(select(Platform).where(Platform.slug == slug))

    def add_platform(self, platform):
        session = get_session()
        session.add(platform)
        session.flush()
        return platform
