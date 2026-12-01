"""Voucher search and administration routes."""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from flask import Blueprint, request
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from src.api.extensions import db
from src.api.models import Voucher
from src.modules.http import error_response, success_response
from src.modules.security import role_required

vouchers_bp = Blueprint("vouchers", __name__, url_prefix="/api/v1/vouchers")

_DISCOUNT_TYPES = {"FIXED_AMOUNT", "PERCENTAGE", "FREE_SHIPPING"}
_STATUSES = {"ACTIVE", "EXPIRED", "INACTIVE"}
_PATCH_FIELDS = {
    "code",
    "title",
    "description",
    "category_name",
    "discount_type",
    "discount_value",
    "min_order_value",
    "max_discount",
    "percentage_used",
    "start_date",
    "expiry_date",
    "source_url",
    "image_url",
    "status",
}
_NULLABLE_TEXT_FIELDS = {"description", "category_name"}
_NULLABLE_DECIMAL_FIELDS = {"discount_value", "max_discount"}
_URL_FIELDS = {"source_url", "image_url"}
_VIETNAM_TZ = timezone(timedelta(hours=7))


def _voucher_data(voucher: Voucher) -> dict[str, Any]:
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


def _parse_uuid(value: str, field: str) -> tuple[UUID | None, str | None]:
    try:
        return UUID(value), None
    except (TypeError, ValueError):
        return None, f"{field} must be a UUID."


def _parse_decimal(
    value: Any, *, nullable: bool
) -> tuple[Decimal | None, str | None]:
    if value is None and nullable:
        return None, None
    if isinstance(value, bool):
        return None, "Value must be a decimal number."
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None, "Value must be a decimal number."
    if not parsed.is_finite():
        return None, "Value must be a finite decimal number."
    try:
        parsed = parsed.quantize(Decimal("0.01"))
    except InvalidOperation:
        return None, "Value exceeds the supported precision."
    if parsed < 0:
        return None, "Value cannot be negative."
    return parsed, None


def _parse_datetime(
    value: Any, *, end_of_day: bool
) -> tuple[datetime | None, str | None]:
    if value is None:
        return None, None
    if not isinstance(value, str):
        return None, "Date values must be ISO-8601 strings or null."
    value = value.strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            parsed_date = date.fromisoformat(value)
            parsed = datetime.combine(
                parsed_date,
                time(23, 59, 59) if end_of_day else time.min,
                tzinfo=_VIETNAM_TZ,
            )
        else:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=_VIETNAM_TZ)
        return parsed.astimezone(timezone.utc), None
    except ValueError:
        return None, "Date values must be valid ISO-8601 dates or datetimes."


def _parse_url(value: Any) -> tuple[str | None, str | None]:
    if value is None:
        return None, None
    if not isinstance(value, str):
        return None, "URL values must be strings or null."
    value = value.strip()
    if not value:
        return None, None
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None, "URL is invalid."
    if parsed.scheme.casefold() not in {"http", "https"} or not parsed.netloc:
        return None, "URL values must use http or https."
    return value, None


def _validated_patch(payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    unknown = set(payload) - _PATCH_FIELDS
    if unknown:
        return None, f"Unknown voucher field(s): {', '.join(sorted(unknown))}."

    fields: dict[str, Any] = {}
    for field in ("title", "description", "category_name"):
        if field not in payload:
            continue
        value = payload[field]
        if value is None and field in _NULLABLE_TEXT_FIELDS:
            fields[field] = None
            continue
        if not isinstance(value, str):
            return None, f"{field} must be a string."
        value = value.strip()
        if field == "title" and not value:
            return None, "title cannot be empty."
        if field == "title" and len(value) > 255:
            return None, "title must be at most 255 characters."
        if field == "category_name" and len(value) > 100:
            return None, "category_name must be at most 100 characters."
        if field == "description" and not value:
            fields[field] = None
        else:
            fields[field] = value

    if "code" in payload:
        code = payload["code"]
        if code is not None and not isinstance(code, str):
            return None, "code must be a string or null."
        code = code.strip() if code else None
        if code is not None and len(code) > 100:
            return None, "code must be at most 100 characters."
        fields["code"] = code
        fields["normalized_code"] = (
            re.sub(r"\s+", "", code).upper() if code is not None else None
        )

    if "discount_type" in payload:
        discount_type = payload["discount_type"]
        if not isinstance(discount_type, str) or discount_type not in _DISCOUNT_TYPES:
            return None, "discount_type is not supported."
        fields["discount_type"] = discount_type

    for field in ("discount_value", "min_order_value", "max_discount"):
        if field not in payload:
            continue
        value, error = _parse_decimal(
            payload[field], nullable=field in _NULLABLE_DECIMAL_FIELDS
        )
        if error:
            return None, f"{field}: {error}"
        fields[field] = value

    if "percentage_used" in payload:
        value = payload["percentage_used"]
        if value is None:
            fields["percentage_used"] = None
        elif isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
            return None, "percentage_used must be an integer from 0 to 100 or null."
        else:
            fields["percentage_used"] = value

    for field in ("start_date", "expiry_date"):
        if field not in payload:
            continue
        value, error = _parse_datetime(
            payload[field], end_of_day=field == "expiry_date"
        )
        if error:
            return None, f"{field}: {error}"
        fields[field] = value

    for field in _URL_FIELDS:
        if field not in payload:
            continue
        value, error = _parse_url(payload[field])
        if error:
            return None, f"{field}: {error}"
        fields[field] = value

    if "status" in payload:
        status = payload["status"]
        if not isinstance(status, str) or status not in _STATUSES:
            return None, "status must be ACTIVE, EXPIRED, or INACTIVE."
        fields["status"] = status

    return fields, None


@vouchers_bp.get("")
def list_vouchers():
    try:
        page = int(request.args.get("page", "1"))
        page_size = int(request.args.get("page_size", "20"))
    except ValueError:
        return error_response("INVALID_QUERY", "page and page_size must be integers.", 400)
    if page < 1 or not 1 <= page_size <= 100:
        return error_response(
            "INVALID_QUERY", "page must be positive and page_size must be 1-100.", 400
        )

    filters = []
    status = request.args.get("status", "ACTIVE")
    if status != "ALL":
        if status not in _STATUSES:
            return error_response("INVALID_QUERY", "Invalid voucher status.", 400)
        filters.append(Voucher.status == status)

    platform_id_value = request.args.get("platform_id")
    if platform_id_value:
        platform_id, error = _parse_uuid(platform_id_value, "platform_id")
        if error:
            return error_response("INVALID_QUERY", error, 400)
        filters.append(Voucher.platform_id == platform_id)

    discount_type = request.args.get("discount_type")
    if discount_type:
        if discount_type not in _DISCOUNT_TYPES:
            return error_response("INVALID_QUERY", "Invalid discount_type.", 400)
        filters.append(Voucher.discount_type == discount_type)

    keyword = request.args.get("q", "").strip()
    if keyword:
        pattern = f"%{keyword}%"
        filters.append(
            or_(Voucher.title.ilike(pattern), Voucher.code.ilike(pattern))
        )

    total = db.session.scalar(
        select(func.count()).select_from(Voucher).where(*filters)
    ) or 0
    query = (
        select(Voucher)
        .where(*filters)
        .order_by(Voucher.created_at.desc(), Voucher.id.desc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    vouchers = db.session.scalars(query).all()
    return success_response(
        [_voucher_data(voucher) for voucher in vouchers],
        extra_meta={"page": page, "page_size": page_size, "total": total},
    )


@vouchers_bp.get("/<voucher_id>")
def get_voucher(voucher_id: str):
    parsed_id, error = _parse_uuid(voucher_id, "voucher_id")
    if error:
        return error_response("INVALID_ID", error, 400)
    voucher = db.session.get(Voucher, parsed_id)
    if voucher is None:
        return error_response("NOT_FOUND", "Voucher not found.", 404)
    return success_response(_voucher_data(voucher))


@vouchers_bp.patch("/<voucher_id>")
@role_required("ADMIN")
def patch_voucher(voucher_id: str):
    parsed_id, error = _parse_uuid(voucher_id, "voucher_id")
    if error:
        return error_response("INVALID_ID", error, 400)
    if not request.is_json:
        return error_response("UNSUPPORTED_MEDIA_TYPE", "Expected JSON body.", 415)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error_response("INVALID_JSON", "Request body must be a JSON object.", 400)
    if not payload:
        return error_response("VALIDATION_ERROR", "At least one field is required.", 422)

    fields, validation_error = _validated_patch(payload)
    if validation_error:
        return error_response("VALIDATION_ERROR", validation_error, 422)

    voucher = db.session.get(Voucher, parsed_id)
    if voucher is None:
        return error_response("NOT_FOUND", "Voucher not found.", 404)

    old_discount = voucher.discount_value
    for field, value in (fields or {}).items():
        setattr(voucher, field, value)
    if (
        "discount_value" in (fields or {})
        and voucher.discount_value is not None
        and (old_discount is None or voucher.discount_value > old_discount)
    ):
        voucher.discount_version += 1

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error_response(
            "VOUCHER_CONFLICT", "Voucher update violates a database constraint.", 409
        )
    return success_response(_voucher_data(voucher))


@vouchers_bp.delete("/<voucher_id>")
@role_required("ADMIN")
def deactivate_voucher(voucher_id: str):
    parsed_id, error = _parse_uuid(voucher_id, "voucher_id")
    if error:
        return error_response("INVALID_ID", error, 400)
    voucher = db.session.get(Voucher, parsed_id)
    if voucher is None:
        return error_response("NOT_FOUND", "Voucher not found.", 404)

    voucher.status = "INACTIVE"
    db.session.commit()
    return success_response(_voucher_data(voucher))
