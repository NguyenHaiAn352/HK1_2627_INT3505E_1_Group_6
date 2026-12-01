"""Business rules for the existing Connexion controllers."""
from uuid import UUID

from api.database.connection import transaction
from api.exceptions import ApiError, ErrorCode
from api.repositories.saved_voucher_repository import SavedVoucherRepository
from api.repositories.user_repository import UserReadRepository
from api.repositories.voucher_repository import VoucherReadRepository


def parse_uuid(value, code=ErrorCode.BAD_REQUEST):
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ApiError(code, 'UUID không hợp lệ.') from exc


def require_existing_user(value, users):
    user_id = parse_uuid(value, ErrorCode.INVALID_ACCESS_TOKEN)
    if not users.exists(user_id):
        raise ApiError(ErrorCode.INVALID_ACCESS_TOKEN, 'Tài khoản không tồn tại.')
    return user_id


class SavedVoucherService:
    def __init__(self, repository=None, vouchers=None, users=None, unit_of_work=transaction):
        self.repository = repository if repository is not None else SavedVoucherRepository()
        self.vouchers = vouchers if vouchers is not None else VoucherReadRepository()
        self.users = users if users is not None else UserReadRepository()
        self.unit_of_work = unit_of_work

    def list_saved_vouchers(self, user_id):
        return self.repository.find_by_user(require_existing_user(user_id, self.users))

    def save_voucher(self, user_id, voucher_id):
        with self.unit_of_work():
            user_id = require_existing_user(user_id, self.users)
            voucher_id = parse_uuid(voucher_id)
            if self.vouchers.find_by_id(voucher_id) is None:
                raise ApiError(ErrorCode.NOT_FOUND, 'Voucher không tồn tại.')
            saved = self.repository.create(user_id, voucher_id)
            if saved is None:
                raise ApiError(ErrorCode.RESOURCE_CONFLICT, 'Voucher đã được lưu trước đó.')
            return saved

    def unsave_voucher(self, user_id, saved_voucher_id):
        with self.unit_of_work():
            user_id = require_existing_user(user_id, self.users)
            return self.repository.delete(user_id, parse_uuid(saved_voucher_id))
