"""Voucher search and administrative update business rules."""

import re
from datetime import date, datetime, time, timezone
from decimal import Decimal, InvalidOperation

from api.database.connection import transaction
from api.exceptions import ApiError, ErrorCode
from api.repositories.voucher_repository import VoucherReadRepository
from api.services.saved_voucher_services import parse_uuid
from api.pagination import encode_cursor, decode_cursor

_PATCH_FIELDS = {
    "code", "title", "description", "category_name", "discount_type",
    "discount_value", "min_order_value", "max_discount", "percentage_used",
    "start_date", "expiry_date", "source_url", "image_url", "status",
}
_DISCOUNT_FIELDS = {"discount_type", "discount_value", "min_order_value", "max_discount"}


def _parse_datetime(value, field):
    if value is None:
        return value
    try:
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, date):
            parsed = datetime.combine(
                value, time.max if field == "expiry_date" else time.min
            )
        elif isinstance(value, str) and len(value) == 10:
            parsed = datetime.combine(
                date.fromisoformat(value),
                time.max if field == "expiry_date" else time.min,
            )
        elif isinstance(value, str):
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        else:
            raise ValueError("Expected a date or datetime string.")
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except (TypeError, ValueError) as exc:
        raise ApiError(ErrorCode.BAD_REQUEST, f"{field} must be an ISO date or datetime.") from exc


def _parse_nonnegative_decimal(value, field):
    if value is None:
        return None
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ApiError(ErrorCode.BAD_REQUEST, f"{field} must be a non-negative number.") from exc
    if not parsed.is_finite() or parsed < 0:
        raise ApiError(ErrorCode.BAD_REQUEST, f"{field} must be a non-negative number.")
    return parsed


def _voucher_data(voucher):
    return {
        "id": voucher.id,
        "platform_id": voucher.platform_id,
        "dedup_key": voucher.dedup_key,
        "source_external_id": voucher.source_external_id,
        "campaign_id": voucher.campaign_id,
        "code": voucher.code,
        "normalized_code": voucher.normalized_code,
        "title": voucher.title,
        "description": voucher.description,
        "category_name": voucher.category_name,
        "discount_type": voucher.discount_type,
        "discount_value": voucher.discount_value,
        "min_order_value": voucher.min_order_value,
        "max_discount": voucher.max_discount,
        "percentage_used": voucher.percentage_used,
        "start_date": voucher.start_date,
        "expiry_date": voucher.expiry_date,
        "source_url": voucher.source_url,
        "image_url": voucher.image_url,
        "status": voucher.status,
        "discount_version": voucher.discount_version,
        "last_verified_at": voucher.last_verified_at,
        "created_at": voucher.created_at,
        "updated_at": voucher.updated_at,
    }


class VoucherService:
    def __init__(self, repository=None, unit_of_work=transaction):
        self.repository = repository or VoucherReadRepository()
        self.unit_of_work = unit_of_work

    def list_vouchers(
        self, platform_id=None, status="ACTIVE", discount_type=None,
        keyword=None, expiry_from=None, min_discount=None, max_min_order=None,
        sort_by="created_at", sort_order="desc", page=1, page_size=20,
        limit=None, offset=None,
    ):
        if platform_id:
            platform_id = parse_uuid(platform_id)
        if status not in {None, "ACTIVE", "EXPIRED", "INACTIVE", "ALL"}:
            raise ApiError(ErrorCode.BAD_REQUEST, "Invalid voucher status filter.")
        if discount_type and discount_type not in {"FIXED_AMOUNT", "PERCENTAGE", "FREE_SHIPPING"}:
            raise ApiError(ErrorCode.BAD_REQUEST, "Invalid discount_type filter.")
        if expiry_from:
            expiry_from = _parse_datetime(expiry_from, "expiry_from")
        min_discount = _parse_nonnegative_decimal(min_discount, "min_discount")
        max_min_order = _parse_nonnegative_decimal(max_min_order, "max_min_order")
        if sort_by not in {
            "created_at", "expiry_date", "discount_value", "min_order_value", "title"
        }:
            raise ApiError(ErrorCode.BAD_REQUEST, "Invalid sort_by value.")
        if sort_order not in {"asc", "desc"}:
            raise ApiError(ErrorCode.BAD_REQUEST, "sort_order must be 'asc' or 'desc'.")
        page = max(int(page), 1)
        page_size = min(max(int(page_size), 1), 100)
        limit = min(max(int(limit), 1), 100) if limit is not None else page_size
        offset = max(int(offset), 0) if offset is not None else (page - 1) * page_size
        count_filters = dict(
            platform_id=platform_id,
            status=status,
            discount_type=discount_type,
            keyword=keyword,
            expiry_from=expiry_from,
            min_discount=min_discount,
            max_min_order=max_min_order,
        )
        rows = self.repository.list_vouchers(
            **count_filters,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
        )
        total = self.repository.count_vouchers(**count_filters)
        return {
            "items": [_voucher_data(row) for row in rows],
            "page": page,
            "page_size": page_size,
            "total": total,
        }

    def list_vouchers_cursor(
        self,
        platform_id=None,
        status="ACTIVE",
        discount_type=None,
        keyword=None,
        min_discount=None,
        max_min_order=None,
        cursor=None,
        limit=20,
    ):
        """List vouchers using cursor-based pagination."""

        if platform_id:
            platform_id = parse_uuid(platform_id)

        if status not in {
            "ACTIVE", "EXPIRED", "INACTIVE", "ALL"
        }:
            raise ApiError(
                ErrorCode.BAD_REQUEST,
                "Invalid voucher status filter.",
            )

        if discount_type and discount_type not in {
            "FIXED_AMOUNT",
            "PERCENTAGE",
            "FREE_SHIPPING",
        }:
            raise ApiError(
                ErrorCode.BAD_REQUEST,
                "Invalid discount_type filter.",
            )

        min_discount = _parse_nonnegative_decimal(
            min_discount, "min_discount"
        )

        max_min_order = _parse_nonnegative_decimal(
            max_min_order, "max_min_order"
        )

        keyword = keyword.strip() if keyword else None

        limit = int(limit)

        if not 1 <= limit <= 100:
            raise ApiError(
                ErrorCode.BAD_REQUEST,
                "Limit must be between 1 and 100.",
            )

        filters = {
            "platform_id": (
                str(platform_id) if platform_id else None
            ),
            "status": status,
            "discount_type": discount_type,
            "keyword": keyword,
            "min_discount": (
                format(min_discount.normalize(), "f")
                if min_discount is not None else None
            ),
            "max_min_order": (
                format(max_min_order.normalize(), "f")
                if max_min_order is not None else None
            ),
        }

        cursor_position = (
            decode_cursor(cursor, filters)
            if cursor is not None else None
        )

        rows = self.repository.list_vouchers_cursor(
            platform_id=platform_id,
            status=status,
            discount_type=discount_type,
            keyword=keyword,
            min_discount=min_discount,
            max_min_order=max_min_order,
            cursor=cursor_position,
            limit=limit,
        )

        has_more = len(rows) > limit
        rows = rows[:limit]

        next_cursor = None

        if has_more and rows:
            last = rows[-1]

            next_cursor = encode_cursor(
                last.created_at,
                last.id,
                filters,
            )

        return {
            "items": [
                _voucher_data(row) for row in rows
            ],
            "limit": limit,
            "has_more": has_more,
            "next_cursor": next_cursor,
        }

    def get_voucher(self, voucher_id):
        voucher = self.repository.find_by_id(parse_uuid(voucher_id))
        return _voucher_data(voucher) if voucher is not None else None

    def expire_vouchers(self, now=None):
        now = now or datetime.now(timezone.utc)
        with self.unit_of_work():
            return self.repository.expire_active_vouchers(now)

    def update_voucher(self, voucher_id, updated_by=None, **values):
        voucher_id = parse_uuid(voucher_id)
        unknown = set(values) - _PATCH_FIELDS
        if unknown:
            raise ApiError(ErrorCode.BAD_REQUEST, "Unsupported voucher field.")
        if "code" in values:
            code = values["code"]
            values["normalized_code"] = re.sub(r"\s+", "", code).upper() if code else None
        for field in ("start_date", "expiry_date"):
            if field in values:
                values[field] = _parse_datetime(values[field], field)

        with self.unit_of_work():
            voucher = self.repository.find_by_id(voucher_id)
            if voucher is None:
                return None
            improved_fields = _DISCOUNT_FIELDS.intersection(values)
            changed_discount = any(
                getattr(voucher, field) != values[field] for field in improved_fields
            )
            self.repository.update(voucher_id, values)
            if changed_discount:
                voucher.discount_version += 1
        return _voucher_data(voucher)

    def deactivate_voucher(self, voucher_id, deactivated_by=None):
        with self.unit_of_work():
            voucher = self.repository.update(
                parse_uuid(voucher_id), {"status": "INACTIVE"}
            )
            if voucher is None:
                return None
        return _voucher_data(voucher)
