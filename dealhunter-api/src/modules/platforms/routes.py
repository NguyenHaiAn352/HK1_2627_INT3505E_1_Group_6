"""Platform catalog routes."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from flask import Blueprint, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.api.extensions import db
from src.api.models import Platform
from src.modules.http import error_response, success_response
from src.modules.security import role_required

platforms_bp = Blueprint(
    "platforms", __name__, url_prefix="/api/v1/platforms"
)

_PLATFORM_FIELDS = {
    "external_merchant_id",
    "name",
    "slug",
    "logo_url",
    "base_url",
    "status",
}
_PLATFORM_STRING_LIMITS = {
    "external_merchant_id": 255,
    "name": 100,
    "slug": 100,
    "logo_url": 500,
    "base_url": 255,
}


def _platform_data(platform: Platform) -> dict[str, Any]:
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


def _validated_platform_fields(
    payload: dict[str, Any], *, partial: bool
) -> tuple[dict[str, Any] | None, str | None]:
    unknown = set(payload) - _PLATFORM_FIELDS
    if unknown:
        return None, f"Unknown platform field(s): {', '.join(sorted(unknown))}."

    if not partial:
        missing = {"name", "slug"} - set(payload)
        if missing:
            return None, f"Missing required field(s): {', '.join(sorted(missing))}."

    fields: dict[str, Any] = {}
    for field, max_length in _PLATFORM_STRING_LIMITS.items():
        if field not in payload:
            continue
        value = payload[field]
        if value is None and field in {"external_merchant_id", "logo_url", "base_url"}:
            fields[field] = None
            continue
        if not isinstance(value, str) or not value.strip():
            return None, f"{field} must be a non-empty string."
        value = value.strip()
        if len(value) > max_length:
            return None, f"{field} must be at most {max_length} characters."
        fields[field] = value

    if "status" in payload:
        status = payload["status"]
        if not isinstance(status, str) or status not in {"ACTIVE", "INACTIVE"}:
            return None, "status must be ACTIVE or INACTIVE."
        fields["status"] = status
    elif not partial:
        fields["status"] = "ACTIVE"

    return fields, None


def _platform_id(value: str) -> UUID | None:
    try:
        return UUID(value)
    except (TypeError, ValueError):
        return None


@platforms_bp.get("")
def list_platforms():
    status = request.args.get("status")
    query = select(Platform)
    if status is not None:
        if status not in {"ACTIVE", "INACTIVE"}:
            return error_response(
                "INVALID_QUERY", "status must be ACTIVE or INACTIVE.", 400
            )
        query = query.where(Platform.status == status)
    platforms = db.session.scalars(query.order_by(Platform.name.asc())).all()
    return success_response([_platform_data(platform) for platform in platforms])


@platforms_bp.get("/<platform_id>")
def get_platform(platform_id: str):
    parsed_id = _platform_id(platform_id)
    if parsed_id is None:
        return error_response("INVALID_ID", "platform_id must be a UUID.", 400)
    platform = db.session.get(Platform, parsed_id)
    if platform is None:
        return error_response("NOT_FOUND", "Platform not found.", 404)
    return success_response(_platform_data(platform))


@platforms_bp.post("")
@role_required("ADMIN")
def create_platform():
    if not request.is_json:
        return error_response("UNSUPPORTED_MEDIA_TYPE", "Expected JSON body.", 415)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error_response("INVALID_JSON", "Request body must be a JSON object.", 400)

    fields, validation_error = _validated_platform_fields(payload, partial=False)
    if validation_error:
        return error_response("VALIDATION_ERROR", validation_error, 422)

    platform = Platform()
    for field, value in (fields or {}).items():
        setattr(platform, field, value)
    db.session.add(platform)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error_response(
            "PLATFORM_CONFLICT", "Platform slug or merchant ID already exists.", 409
        )
    return success_response(_platform_data(platform), 201)


@platforms_bp.patch("/<platform_id>")
@role_required("ADMIN")
def patch_platform(platform_id: str):
    parsed_id = _platform_id(platform_id)
    if parsed_id is None:
        return error_response("INVALID_ID", "platform_id must be a UUID.", 400)
    if not request.is_json:
        return error_response("UNSUPPORTED_MEDIA_TYPE", "Expected JSON body.", 415)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error_response("INVALID_JSON", "Request body must be a JSON object.", 400)
    if not payload:
        return error_response("VALIDATION_ERROR", "At least one field is required.", 422)

    fields, validation_error = _validated_platform_fields(payload, partial=True)
    if validation_error:
        return error_response("VALIDATION_ERROR", validation_error, 422)

    platform = db.session.get(Platform, parsed_id)
    if platform is None:
        return error_response("NOT_FOUND", "Platform not found.", 404)
    for field, value in (fields or {}).items():
        setattr(platform, field, value)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error_response(
            "PLATFORM_CONFLICT", "Platform slug or merchant ID already exists.", 409
        )
    return success_response(_platform_data(platform))
