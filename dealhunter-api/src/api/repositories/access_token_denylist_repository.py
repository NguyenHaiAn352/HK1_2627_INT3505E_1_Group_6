from datetime import datetime, timezone

from sqlalchemy import delete, select

from api.database.connection import get_session
from api.models import AccessTokenDenylist


class AccessTokenDenylistRepository:
    def add(self, user_id, jti, expires_at):
        if not jti:
            return None
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        row = AccessTokenDenylist(
            user_id=user_id,
            jti=str(jti),
            expires_at=expires_at,
        )
        get_session().add(row)
        get_session().flush()
        return row

    def contains(self, jti):
        if not jti:
            return False
        now = datetime.now(timezone.utc)
        return get_session().scalar(
            select(AccessTokenDenylist.id).where(
                AccessTokenDenylist.jti == str(jti),
                AccessTokenDenylist.expires_at > now,
            )
        ) is not None

    def purge_expired(self):
        now = datetime.now(timezone.utc)
        get_session().execute(
            delete(AccessTokenDenylist).where(
                AccessTokenDenylist.expires_at <= now
            )
        )
