"""Notification business rules, with no direct database queries."""
from api.database.connection import transaction
from api.repositories.notification_repository import NotificationRepository
from api.repositories.preference_repository import PreferenceRepository
from api.repositories.user_repository import UserReadRepository
from api.repositories.voucher_repository import VoucherReadRepository
from api.services.matching_services import find_matching_users
from api.services.saved_voucher_services import parse_uuid, require_existing_user


class NotificationService:
    def __init__(self, repository=None, preferences=None, vouchers=None, users=None,
                 unit_of_work=transaction):
        self.repository = repository if repository is not None else NotificationRepository()
        self.preferences = preferences if preferences is not None else PreferenceRepository()
        self.vouchers = vouchers if vouchers is not None else VoucherReadRepository()
        self.users = users if users is not None else UserReadRepository()
        self.unit_of_work = unit_of_work

    def list_notifications(self, user_id, is_read=None):
        return self.repository.find_by_user(require_existing_user(user_id, self.users), is_read)

    def set_read_status(self, user_id, notification_id, is_read):
        with self.unit_of_work():
            user_id = require_existing_user(user_id, self.users)
            return self.repository.update_read_status(user_id, parse_uuid(notification_id), is_read)

    def create_new_match_notifications(self, voucher, *, preferences=None):
        """Caller owns the transaction (usually VoucherRepository.upsert_batch)."""
        if preferences is None:
            preferences = self.preferences.find_active()
        users = find_matching_users(voucher, preferences)
        return self.repository.create_many([
            dict(user_id=user_id, voucher_id=voucher.id,
                 notification_type='NEW_MATCH', event_key='NEW_MATCH',
                 old_discount_value=None, new_discount_value=voucher.discount_value,
                 title='Voucher mới phù hợp',
                 message=f'Voucher {voucher.title} phù hợp với tiêu chí của bạn.',
                 is_read=False)
            for user_id in sorted(users, key=str)
        ])

    def process_candidates(self, candidates):
        """Create deduplicated match and improvement alerts in the caller's transaction."""
        if not candidates:
            return 0
        preferences = self.preferences.find_active()
        rows = []
        for candidate in candidates:
            voucher = self.vouchers.find_by_id(candidate.voucher_id)
            if voucher is None:
                raise LookupError(f'Voucher {candidate.voucher_id} does not exist.')
            matching_users = find_matching_users(voucher, preferences)
            if candidate.notification_type == "NEW_MATCH":
                event_key = "NEW_MATCH"
                title = "New voucher match"
                message = f"Voucher {voucher.title} matches your preferences."
            elif candidate.notification_type == "DEAL_IMPROVED":
                event_key = f"DEAL_IMPROVED:{voucher.discount_version}"
                title = "A deal improved"
                message = f"Voucher {voucher.title} now has a better discount."
            else:
                continue
            rows.extend(
                {
                    "user_id": user_id,
                    "voucher_id": voucher.id,
                    "notification_type": candidate.notification_type,
                    "event_key": event_key,
                    "old_discount_value": candidate.old_discount_value,
                    "new_discount_value": candidate.new_discount_value,
                    "title": title,
                    "message": message,
                    "is_read": False,
                }
                for user_id in matching_users
            )
        return self.repository.create_many(rows)
