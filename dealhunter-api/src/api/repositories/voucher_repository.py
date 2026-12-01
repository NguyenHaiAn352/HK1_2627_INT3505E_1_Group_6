"""Read access for saved vouchers and matching. Existing batch UPSERT stays in modules/vouchers/repository.py."""
from api.database.connection import get_session
from api.models import Voucher


class VoucherReadRepository:
    def find_by_id(self, voucher_id):
        return get_session().get(Voucher, voucher_id, populate_existing=True)
