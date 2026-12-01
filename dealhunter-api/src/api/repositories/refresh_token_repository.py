"""Persistence operations for hashed refresh tokens."""

from sqlalchemy import select, update

from api.database.connection import get_session
from api.models import RefreshToken


class RefreshTokenRepository:
    def find_by_hash(self, token_hash, *, for_update=False):
        statement = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        if for_update:
            statement = statement.with_for_update()
        return get_session().scalar(statement)

    def add(self, token):
        session = get_session()
        session.add(token)
        session.flush()
        return token

    def revoke_family(self, family_id, at):
        return get_session().execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=at)
        ).rowcount

    def find_for_user(self, user_id, token_hash):
        return get_session().scalar(
            select(RefreshToken).where(
                RefreshToken.user_id == user_id,
                RefreshToken.token_hash == token_hash,
            )
        )
