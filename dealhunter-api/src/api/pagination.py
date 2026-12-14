"""Signed cursor utilities for API v2 keyset pagination."""

from datetime import datetime
from uuid import UUID

from flask import current_app
from itsdangerous import URLSafeSerializer, BadData

from api.exceptions import ApiError, ErrorCode


def _serializer():
    return URLSafeSerializer(
        current_app.config["SECRET_KEY"],
        salt="dealhunter-vouchers-v2",
    )


def encode_cursor(created_at, voucher_id, filters):
    return _serializer().dumps({
        "version": 1,
        "created_at": created_at.isoformat(),
        "id": str(voucher_id),
        "filters": filters,
    })


def decode_cursor(cursor, filters):
    try:
        payload = _serializer().loads(cursor)

        if payload["version"] != 1:
            raise ValueError("Unsupported cursor version.")

        if payload["filters"] != filters:
            raise ValueError("Cursor filters do not match.")

        return (
            datetime.fromisoformat(payload["created_at"]),
            UUID(payload["id"]),
        )

    except (BadData, ValueError, TypeError, KeyError) as exc:
        raise ApiError(
            ErrorCode.BAD_REQUEST,
            "Invalid cursor or mismatched filters.",
        ) from exc