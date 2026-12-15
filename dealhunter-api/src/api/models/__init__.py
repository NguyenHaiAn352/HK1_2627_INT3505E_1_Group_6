"""SQLAlchemy models for the DealHunter database."""

from api.models.collection_run import CollectionRun
from api.models.access_token_denylist import AccessTokenDenylist
from api.models.notification import Notification
from api.models.oauth_login_ticket import OAuthLoginTicket
from api.models.platform import Platform
from api.models.preference import UserPreference
from api.models.refresh_token import RefreshToken
from api.models.user import User
from api.models.user_identity import UserIdentity
from api.models.user_interaction import UserInteraction
from api.models.user_voucher import UserSavedVoucher
from api.models.voucher import Voucher
from api.models.api_plan import ApiPlan
from api.models.api_subscription import ApiSubscription
from api.models.api_usage import ApiUsage

__all__ = [
    "CollectionRun",
    "AccessTokenDenylist",
    "Notification",
    "OAuthLoginTicket",
    "Platform",
    "RefreshToken",
    "User",
    "UserIdentity",
    "UserInteraction",
    "UserPreference",
    "UserSavedVoucher",
    "Voucher",
    "ApiPlan",
    "ApiSubscription",
    "ApiUsage",
]
