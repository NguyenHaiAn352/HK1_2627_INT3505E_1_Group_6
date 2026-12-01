from sqlalchemy import select, update

from api.database.connection import get_session, insert_for
from api.models import Notification


class NotificationRepository:
    def find_by_user(self, user_id, is_read=None):
        table = Notification.__table__
        stmt = select(table).where(table.c.user_id == user_id)
        if is_read is not None:
            stmt = stmt.where(table.c.is_read == is_read)
        stmt = stmt.order_by(table.c.created_at.desc(), table.c.id.desc())
        return [dict(row) for row in get_session().execute(stmt).mappings()]

    def update_read_status(self, user_id, notification_id, is_read):
        table = Notification.__table__
        stmt = (update(table).where(table.c.id == notification_id,
                                    table.c.user_id == user_id)
                .values(is_read=is_read).returning(*table.c))
        row = get_session().execute(stmt).mappings().one_or_none()
        return dict(row) if row is not None else None

    def create_many(self, rows):
        if not rows:
            return 0
        table = Notification.__table__
        stmt = (insert_for(table).values(rows)
                .on_conflict_do_nothing(index_elements=['user_id', 'voucher_id', 'event_key'])
                .returning(table.c.id))
        return len(get_session().execute(stmt).scalars().all())
