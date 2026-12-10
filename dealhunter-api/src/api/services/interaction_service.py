"""Persistence and validation for anonymous voucher feedback events."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from sqlalchemy import select

from api.database.connection import transaction
from api.exceptions import ApiError, ErrorCode
from api.extensions import db
from api.models import UserInteraction, Voucher
from api.services.saved_voucher_services import parse_uuid

_ACTION_TYPES = {"VIEW", "COPY_CODE", "CLICK_LINK"}
_MAX_CART_TOTAL = Decimal("9999999999.99")
_CENT = Decimal("0.01")


class InteractionService:
    def create_interaction(
        self,
        *,
        session_id: str,
        voucher_id: str,
        product_title: str | None,
        cart_total: int | float | Decimal | None,
        action_type: str,
    ) -> dict[str, object]:
        if not isinstance(session_id, str) or not session_id.strip():
            raise ApiError(ErrorCode.VALIDATION_ERROR, "session_id is required.")
        session_id = session_id.strip()
        if len(session_id) > 64:
            raise ApiError(
                ErrorCode.VALIDATION_ERROR,
                "session_id must be at most 64 characters.",
            )
        if product_title is not None and not isinstance(product_title, str):
            raise ApiError(
                ErrorCode.VALIDATION_ERROR,
                "product_title must be a string or null.",
            )
        if product_title is not None and len(product_title) > 1000:
            raise ApiError(
                ErrorCode.VALIDATION_ERROR,
                "product_title must be at most 1000 characters.",
            )
        if action_type not in _ACTION_TYPES:
            raise ApiError(
                ErrorCode.VALIDATION_ERROR,
                "action_type must be VIEW, COPY_CODE, or CLICK_LINK.",
            )
        if cart_total is None:
            parsed_total = None
        else:
            try:
                parsed_total = Decimal(str(cart_total))
            except (InvalidOperation, TypeError, ValueError) as exc:
                raise ApiError(
                    ErrorCode.VALIDATION_ERROR,
                    "cart_total must be a finite non-negative number or null.",
                ) from exc
            if (
                not parsed_total.is_finite()
                or parsed_total < 0
                or parsed_total > _MAX_CART_TOTAL
            ):
                raise ApiError(
                    ErrorCode.VALIDATION_ERROR,
                    "cart_total must be a finite non-negative number or null.",
                )
            try:
                parsed_total = parsed_total.quantize(
                    _CENT, rounding=ROUND_HALF_UP
                )
            except InvalidOperation as exc:
                raise ApiError(
                    ErrorCode.VALIDATION_ERROR,
                    "cart_total exceeds the supported precision.",
                ) from exc

        parsed_voucher_id = parse_uuid(voucher_id, ErrorCode.VALIDATION_ERROR)
        with transaction():
            voucher = db.session.scalar(
                select(Voucher.id).where(Voucher.id == parsed_voucher_id)
            )
            if voucher is None:
                raise ApiError(ErrorCode.NOT_FOUND, "Voucher không tồn tại.")
            interaction = UserInteraction()
            interaction.session_id = session_id
            interaction.voucher_id = parsed_voucher_id
            interaction.product_title = (
                product_title.strip() if product_title else None
            )
            interaction.cart_total = parsed_total
            interaction.action_type = action_type
            db.session.add(interaction)
            db.session.flush()
            return {
                "id": interaction.id,
                "session_id": interaction.session_id,
                "voucher_id": interaction.voucher_id,
                "product_title": interaction.product_title,
                "cart_total": interaction.cart_total,
                "action_type": interaction.action_type,
                "created_at": interaction.created_at,
            }
