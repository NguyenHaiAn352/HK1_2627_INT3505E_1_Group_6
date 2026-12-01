"""SQLAlchemy models for the DealHunter database."""

from src.api.models.collection_run import CollectionRun
from src.api.models.notification import Notification
from src.api.models.platform import Platform
from src.api.models.preference import UserPreference
from src.api.models.refresh_token import RefreshToken
from src.api.models.user import User
from src.api.models.user_voucher import UserSavedVoucher
from src.api.models.voucher import Voucher

__all__ = [
    "CollectionRun",
    "Notification",
    "Platform",
    "RefreshToken",
    "User",
    "UserPreference",
    "UserSavedVoucher",
    "Voucher",
]
