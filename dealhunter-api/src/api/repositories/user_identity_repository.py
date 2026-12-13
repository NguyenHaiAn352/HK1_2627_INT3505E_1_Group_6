from sqlalchemy import select

from api.database.connection import get_session
from api.models import UserIdentity


class UserIdentityRepository:
    def find(self, provider, provider_subject):
        return get_session().scalar(
            select(UserIdentity).where(
                UserIdentity.provider == provider,
                UserIdentity.provider_subject == provider_subject,
            )
        )

    def find_user_identity(self, user_id, provider):
        return get_session().scalar(
            select(UserIdentity).where(
                UserIdentity.user_id == user_id,
                UserIdentity.provider == provider,
            )
        )

    def add(self, identity):
        session = get_session()
        session.add(identity)
        session.flush()
        return identity
