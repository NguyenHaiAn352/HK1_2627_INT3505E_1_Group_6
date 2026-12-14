"""User profile and administration operations."""

from api.database.connection import transaction
from api.repositories.user_repository import UserReadRepository
from api.services.saved_voucher_services import parse_uuid, require_existing_user


def _user_data(user):
    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "role": user.role,
        "created_at": user.created_at,
        "updated_at": user.updated_at,
    }


class UserService:
    def __init__(self, repository=None, unit_of_work=transaction):
        self.repository = repository or UserReadRepository()
        self.unit_of_work = unit_of_work

    def get_user(self, user_id):
        user_id = require_existing_user(user_id, self.repository)
        user = self.repository.get_by_id(user_id)
        return _user_data(user) if user is not None else None

    def update_user(self, user_id, display_name):
        user_id = require_existing_user(user_id, self.repository)
        with self.unit_of_work():
            user = self.repository.update_display_name(user_id, display_name)
        return _user_data(user) if user is not None else None

    def list_users(self, page=1, per_page=20, search=None):
        page = max(int(page), 1)
        per_page = min(max(int(per_page), 1), 100)
        result = self.repository.list_users(page=page, per_page=per_page, search=search)
        result["items"] = [_user_data(user) for user in result["items"]]
        return result

    def delete_user(self, user_id):
        user_id = parse_uuid(user_id)
        with self.unit_of_work():
            return self.repository.delete(user_id)
