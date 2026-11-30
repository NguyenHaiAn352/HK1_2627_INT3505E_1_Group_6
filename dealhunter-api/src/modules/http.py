"""Shared JSON response helpers for API modules."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from flask import jsonify


def _json_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat().replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def success_response(
    data: Any,
    status_code: int = 200,
    *,
    extra_meta: dict[str, Any] | None = None,
):
    meta = {"timestamp": datetime.now(timezone.utc).isoformat()}
    if extra_meta:
        meta.update(extra_meta)
    return jsonify(
        {
            "success": True,
            "data": _json_value(data),
            "error": None,
            "meta": _json_value(meta),
        }
    ), status_code


def error_response(code: str, message: str, status_code: int):
    return jsonify(
        {
            "success": False,
            "data": None,
            "error": {"code": code, "message": message},
            "meta": {"timestamp": datetime.now(timezone.utc).isoformat()},
        }
    ), status_code
