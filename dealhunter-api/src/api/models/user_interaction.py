"""Anonymous voucher interaction model used for recommendation feedback."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from api.extensions import db
from api.models.common import _created_at_column, _uuid_column


class UserInteraction(db.Model):
    __tablename__ = "user_interactions"
    __table_args__ = (
        CheckConstraint(
            "action_type IN ('VIEW', 'COPY_CODE', 'CLICK_LINK')",
            name="ck_user_interactions_action_type",
        ),
        CheckConstraint(
            "cart_total IS NULL OR cart_total >= 0",
            name="ck_user_interactions_cart_total_nonnegative",
        ),
        Index(
            "ix_user_interactions_created_action",
            "created_at",
            "action_type",
        ),
        Index(
            "ix_user_interactions_voucher_created",
            "voucher_id",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_column()
    session_id: Mapped[str] = mapped_column(String(64), nullable=False)
    voucher_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("vouchers.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    cart_total: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    action_type: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = _created_at_column()
