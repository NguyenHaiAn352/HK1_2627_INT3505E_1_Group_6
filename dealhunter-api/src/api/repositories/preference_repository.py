from sqlalchemy import select

from api.database.connection import get_session
from api.models import UserPreference


class PreferenceRepository:
    def find_active(self):
        return get_session().scalars(select(UserPreference).where(
            UserPreference.is_active.is_(True))).all()

    def find_by_user(self, user_id, is_active=None):
        statement = select(UserPreference).where(UserPreference.user_id == user_id)
        if is_active is not None:
            statement = statement.where(UserPreference.is_active.is_(is_active))
        return get_session().scalars(
            statement.order_by(UserPreference.created_at.desc(), UserPreference.id.desc())
        ).all()

    def find_by_id_for_user(self, user_id, preference_id):
        return get_session().scalar(
            select(UserPreference).where(
                UserPreference.user_id == user_id,
                UserPreference.id == preference_id,
            )
        )

    def add(self, preference):
        session = get_session()
        session.add(preference)
        session.flush()
        return preference

    def delete(self, preference):
        get_session().delete(preference)
        get_session().flush()
