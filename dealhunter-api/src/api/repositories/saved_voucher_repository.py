from sqlalchemy import delete, select

from api.database.connection import get_session, insert_for
from api.models import UserSavedVoucher


class SavedVoucherRepository:
    def find_by_user(self, user_id):
        table = UserSavedVoucher.__table__
        stmt = select(table).where(table.c.user_id == user_id).order_by(
            table.c.created_at.desc(), table.c.id.desc())
        return [dict(row) for row in get_session().execute(stmt).mappings()]

    def create(self, user_id, voucher_id):
        table = UserSavedVoucher.__table__
        stmt = (insert_for(table).values(user_id=user_id, voucher_id=voucher_id)
                .on_conflict_do_nothing(index_elements=['user_id', 'voucher_id'])
                .returning(*table.c))
        row = get_session().execute(stmt).mappings().one_or_none()
        return dict(row) if row is not None else None

    def delete(self, user_id, saved_voucher_id):
        table = UserSavedVoucher.__table__
        stmt = delete(table).where(table.c.id == saved_voucher_id,
                                   table.c.user_id == user_id).returning(table.c.id)
        return get_session().execute(stmt).scalar_one_or_none() is not None
