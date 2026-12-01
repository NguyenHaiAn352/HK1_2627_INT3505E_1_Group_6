"""Pure matching rules for newly collected vouchers."""
from datetime import datetime, timezone


def _utc(value):
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def matches_preference(voucher, preference, *, now=None):
    now = _utc(now) if now is not None else datetime.now(timezone.utc)
    if not preference.is_active or voucher.status != "ACTIVE":
        return False
    if voucher.start_date is not None and _utc(voucher.start_date) > now:
        return False
    if voucher.expiry_date is not None and _utc(voucher.expiry_date) <= now:
        return False
    if preference.platform_id is not None and preference.platform_id != voucher.platform_id:
        return False
    keyword = (preference.keyword or "").strip().casefold()
    content = " ".join((voucher.title or "", voucher.description or "", voucher.code or "")).casefold()
    if keyword and keyword not in content:
        return False
    if preference.discount_type and preference.discount_type != voucher.discount_type:
        return False
    if preference.min_discount is not None:
        # Without a discount type, a numeric threshold is ambiguous (VND vs %).
        if not preference.discount_type or voucher.discount_value is None:
            return False
        if voucher.discount_value < preference.min_discount:
            return False
    if preference.max_min_order_value is not None:
        if voucher.min_order_value is None or voucher.min_order_value > preference.max_min_order_value:
            return False
    return True


def find_matching_users(voucher, preferences, *, now=None):
    now = now or datetime.now(timezone.utc)
    return {p.user_id for p in preferences if matches_preference(voucher, p, now=now)}
