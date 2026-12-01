from sqlalchemy import select

from api.database.connection import get_session
from api.models import UserPreference


class PreferenceRepository:
    def find_active(self):
        return get_session().scalars(select(UserPreference).where(
            UserPreference.is_active.is_(True))).all()
