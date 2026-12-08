"""User-scoped voucher preference operations."""

from api.database.connection import transaction
from api.exceptions import ApiError, ErrorCode
from api.models import UserPreference
from api.repositories.catalog_repository import CatalogRepository
from api.repositories.preference_repository import PreferenceRepository
from api.repositories.user_repository import UserReadRepository
from api.services.saved_voucher_services import parse_uuid, require_existing_user


def _preference_data(preference):
    return {
        "id": preference.id,
        "user_id": preference.user_id,
        "platform_id": preference.platform_id,
        "keyword": preference.keyword,
        "discount_type": preference.discount_type,
        "min_discount": preference.min_discount,
        "max_min_order_value": preference.max_min_order_value,
        "is_active": preference.is_active,
        "created_at": preference.created_at,
        "updated_at": preference.updated_at,
    }


class PreferenceService:
    def __init__(self, repository=None, users=None, platforms=None, unit_of_work=transaction):
        self.repository = repository or PreferenceRepository()
        self.users = users or UserReadRepository()
        self.platforms = platforms or CatalogRepository()
        self.unit_of_work = unit_of_work

    def list_preferences(self, user_id, is_active=None):
        user_id = require_existing_user(user_id, self.users)
        return [_preference_data(row) for row in self.repository.find_by_user(user_id, is_active)]

    def get_preference(self, user_id, preference_id):
        user_id = require_existing_user(user_id, self.users)
        preference = self.repository.find_by_id_for_user(
            user_id, parse_uuid(preference_id)
        )
        return _preference_data(preference) if preference is not None else None

    def create_preference(self, user_id, values):
        user_id = require_existing_user(user_id, self.users)
        values = dict(values)
        if values.get("platform_id") is not None:
            platform_id = parse_uuid(values["platform_id"], ErrorCode.INVALID_PLATFORM_ID)
            if self.platforms.get_platform(platform_id) is None:
                raise ApiError(ErrorCode.NOT_FOUND, "Platform not found.")
            values["platform_id"] = platform_id
        preference = UserPreference(user_id=user_id, **values)
        with self.unit_of_work():
            self.repository.add(preference)
        return _preference_data(preference)

    def update_preference(self, user_id, preference_id, values):
        user_id = require_existing_user(user_id, self.users)
        preference_id = parse_uuid(preference_id)
        values = dict(values)
        if "platform_id" in values and values["platform_id"] is not None:
            platform_id = parse_uuid(values["platform_id"], ErrorCode.INVALID_PLATFORM_ID)
            if self.platforms.get_platform(platform_id) is None:
                raise ApiError(ErrorCode.NOT_FOUND, "Platform not found.")
            values["platform_id"] = platform_id
        with self.unit_of_work():
            preference = self.repository.find_by_id_for_user(user_id, preference_id)
            if preference is None:
                return None
            for name, value in values.items():
                setattr(preference, name, value)
        return _preference_data(preference)

    def delete_preference(self, user_id, preference_id):
        user_id = require_existing_user(user_id, self.users)
        with self.unit_of_work():
            preference = self.repository.find_by_id_for_user(
                user_id, parse_uuid(preference_id)
            )
            if preference is None:
                return False
            self.repository.delete(preference)
        return True
