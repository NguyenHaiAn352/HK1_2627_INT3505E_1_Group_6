"""Business operations for merchant platforms."""

from sqlalchemy.exc import IntegrityError

from api.database.connection import transaction
from api.exceptions import ApiError, ErrorCode
from api.models import Platform
from api.repositories.catalog_repository import CatalogRepository
from api.services.saved_voucher_services import parse_uuid


def _platform_data(platform):
    return {
        "id": platform.id,
        "external_merchant_id": platform.external_merchant_id,
        "name": platform.name,
        "slug": platform.slug,
        "logo_url": platform.logo_url,
        "base_url": platform.base_url,
        "status": platform.status,
        "created_at": platform.created_at,
        "updated_at": platform.updated_at,
    }


class CatalogService:
    def __init__(self, repository=None, unit_of_work=transaction):
        self.repository = repository or CatalogRepository()
        self.unit_of_work = unit_of_work

    def list_platforms(self, status=None):
        return [_platform_data(row) for row in self.repository.list_platforms(status)]

    def get_platform(self, platform_id):
        platform = self.repository.get_platform(parse_uuid(platform_id))
        return _platform_data(platform) if platform is not None else None

    def create_platform(self, created_by=None, **values):
        values.pop("created_by", None)
        platform = Platform(**values)
        try:
            with self.unit_of_work():
                self.repository.add_platform(platform)
        except IntegrityError as exc:
            raise ApiError(ErrorCode.RESOURCE_CONFLICT, "Platform slug or merchant ID already exists.") from exc
        return _platform_data(platform)

    def update_platform(self, platform_id, updated_by=None, **values):
        platform_id = parse_uuid(platform_id)
        try:
            with self.unit_of_work():
                platform = self.repository.get_platform(platform_id)
                if platform is None:
                    return None
                allowed = {
                    "external_merchant_id", "name", "slug", "logo_url", "base_url", "status"
                }
                for name, value in values.items():
                    if name in allowed:
                        setattr(platform, name, value)
        except IntegrityError as exc:
            raise ApiError(ErrorCode.RESOURCE_CONFLICT, "Platform slug or merchant ID already exists.") from exc
        return _platform_data(platform)
