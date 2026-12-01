"""Voucher reads and administrative updates."""
from sqlalchemy import func, or_, select

from api.database.connection import get_session
from api.models import Voucher


class VoucherReadRepository:
    def find_by_id(self, voucher_id):
        return get_session().get(Voucher, voucher_id, populate_existing=True)

    def list_vouchers(
        self, *, platform_id=None, status="ACTIVE", discount_type=None,
        keyword=None, expiry_from=None, limit=20, offset=0,
    ):
        statement = select(Voucher)
        if platform_id is not None:
            statement = statement.where(Voucher.platform_id == platform_id)
        if status and status != "ALL":
            statement = statement.where(Voucher.status == status)
        if discount_type:
            statement = statement.where(Voucher.discount_type == discount_type)
        if keyword:
            term = f"%{keyword.strip()}%"
            statement = statement.where(
                or_(Voucher.title.ilike(term), Voucher.code.ilike(term))
            )
        if expiry_from is not None:
            statement = statement.where(Voucher.expiry_date >= expiry_from)
        statement = statement.order_by(Voucher.created_at.desc(), Voucher.id.desc())
        return get_session().scalars(statement.offset(offset).limit(limit)).all()

    def count_vouchers(
        self, *, platform_id=None, status="ACTIVE", discount_type=None,
        keyword=None, expiry_from=None,
    ):
        statement = select(func.count(Voucher.id))
        if platform_id is not None:
            statement = statement.where(Voucher.platform_id == platform_id)
        if status and status != "ALL":
            statement = statement.where(Voucher.status == status)
        if discount_type:
            statement = statement.where(Voucher.discount_type == discount_type)
        if keyword:
            term = f"%{keyword.strip()}%"
            statement = statement.where(
                or_(Voucher.title.ilike(term), Voucher.code.ilike(term))
            )
        if expiry_from is not None:
            statement = statement.where(Voucher.expiry_date >= expiry_from)
        return get_session().scalar(statement) or 0

    def update(self, voucher_id, values):
        voucher = self.find_by_id(voucher_id)
        if voucher is None:
            return None
        for field, value in values.items():
            setattr(voucher, field, value)
        get_session().flush()
        return voucher

    def save(self, voucher):
        session = get_session()
        session.add(voucher)
        session.flush()
        return voucher


class VoucherRepository(VoucherReadRepository):
    """Full voucher repository, including the existing atomic collector upsert."""

    def upsert_batch(self, collection_run_id, vouchers, *, total_fetched=None):
        from src.modules.vouchers.repository import VoucherRepository as BatchRepository

        return BatchRepository().upsert_batch(
            collection_run_id,
            vouchers,
            total_fetched=total_fetched,
        )
