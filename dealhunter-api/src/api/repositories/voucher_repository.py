"""Voucher reads and administrative updates."""
from sqlalchemy import func, or_, and_, select, update

from api.database.connection import get_session
from api.models import Voucher


class VoucherReadRepository:
    def find_by_id(self, voucher_id):
        return get_session().get(Voucher, voucher_id, populate_existing=True)

    def list_vouchers(
        self, *, platform_id=None, status="ACTIVE", discount_type=None,
        keyword=None, expiry_from=None, min_discount=None, max_min_order=None,
        sort_by="created_at", sort_order="desc", limit=20, offset=0,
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
        if min_discount is not None:
            statement = statement.where(Voucher.discount_value >= min_discount)
        if max_min_order is not None:
            statement = statement.where(Voucher.min_order_value <= max_min_order)

        sort_columns = {
            "created_at": Voucher.created_at,
            "expiry_date": Voucher.expiry_date,
            "discount_value": Voucher.discount_value,
            "min_order_value": Voucher.min_order_value,
            "title": Voucher.title,
        }
        sort_column = sort_columns[sort_by]
        ordering = sort_column.asc() if sort_order == "asc" else sort_column.desc()
        if sort_by in {"expiry_date", "discount_value"}:
            ordering = ordering.nulls_last()
        statement = statement.order_by(ordering, Voucher.id.asc())
        return get_session().scalars(statement.offset(offset).limit(limit)).all()

    def list_vouchers_cursor(
        self,
        *,
        platform_id=None,
        status="ACTIVE",
        discount_type=None,
        keyword=None,
        min_discount=None,
        max_min_order=None,
        cursor=None,
        limit=20,
    ):
        """Retrieve vouchers using keyset pagination."""

        statement = select(Voucher)

        if platform_id is not None:
            statement = statement.where(
                Voucher.platform_id == platform_id
            )

        if status and status != "ALL":
            statement = statement.where(
                Voucher.status == status
            )

        if discount_type:
            statement = statement.where(
                Voucher.discount_type == discount_type
            )

        if keyword:
            term = f"%{keyword.strip()}%"
            statement = statement.where(
                or_(
                    Voucher.title.ilike(term),
                    Voucher.code.ilike(term),
                )
            )

        if min_discount is not None:
            statement = statement.where(
                Voucher.discount_value >= min_discount
            )

        if max_min_order is not None:
            statement = statement.where(
                Voucher.min_order_value <= max_min_order
            )

        if cursor is not None:
            last_created_at, last_id = cursor

            statement = statement.where(
                or_(
                    Voucher.created_at < last_created_at,
                    and_(
                        Voucher.created_at == last_created_at,
                        Voucher.id < last_id,
                    ),
                )
            )

        statement = statement.order_by(
            Voucher.created_at.desc(),
            Voucher.id.desc(),
        )

        statement = statement.limit(limit + 1)

        return get_session().scalars(statement).all()

    def count_vouchers(
        self, *, platform_id=None, status="ACTIVE", discount_type=None,
        keyword=None, expiry_from=None, min_discount=None, max_min_order=None,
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
        if min_discount is not None:
            statement = statement.where(Voucher.discount_value >= min_discount)
        if max_min_order is not None:
            statement = statement.where(Voucher.min_order_value <= max_min_order)
        return get_session().scalar(statement) or 0

    def expire_active_vouchers(self, now):
        result = get_session().execute(
            update(Voucher)
            .where(
                Voucher.status == "ACTIVE",
                Voucher.expiry_date.is_not(None),
                Voucher.expiry_date <= now,
            )
            .values(status="EXPIRED", updated_at=now)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount or 0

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
        from modules.vouchers.repository import VoucherRepository as BatchRepository

        return BatchRepository().upsert_batch(
            collection_run_id,
            vouchers,
            total_fetched=total_fetched,
        )
