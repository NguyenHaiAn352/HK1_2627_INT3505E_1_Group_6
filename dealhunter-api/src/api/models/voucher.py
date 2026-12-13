"""Voucher model."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from api.extensions import db
from api.models.common import _created_at_column, _updated_at_column, _uuid_column


class Voucher(db.Model):
    __tablename__ = "vouchers"
    __table_args__ = (
        UniqueConstraint(
            "platform_id", "dedup_key", name="uq_vouchers_platform_dedup_key"
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'EXPIRED', 'INACTIVE')",
            name="ck_vouchers_status",
        ),
        CheckConstraint(
            "discount_type IN ('FIXED_AMOUNT', 'PERCENTAGE', 'FREE_SHIPPING')",
            name="ck_vouchers_discount_type",
        ),
        CheckConstraint(
            "discount_value IS NULL OR discount_value >= 0",
            name="ck_vouchers_discount_value_nonnegative",
        ),
        CheckConstraint(
            "min_order_value >= 0", name="ck_vouchers_min_order_nonnegative"
        ),
        Index(
            "ix_vouchers_status_platform_expiry",
            "status",
            "platform_id",
            "expiry_date",
        ),
        Index(
            "ix_vouchers_status_created_at_id",
            "status",
            "created_at",
            "id",
        ),
        Index(
            "ix_vouchers_status_discount_type_value",
            "status",
            "discount_type",
            "discount_value",
        ),
        Index(
            "ix_vouchers_status_min_order",
            "status",
            "min_order_value",
        ),
        Index("ix_vouchers_normalized_code", "normalized_code"),
    )

    id: Mapped[uuid.UUID] = _uuid_column()
    platform_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("platforms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    dedup_key: Mapped[str] = mapped_column(String(128), nullable=False)
    source_external_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    campaign_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    normalized_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    discount_type: Mapped[str] = mapped_column(String(30), nullable=False)
    discount_value: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    min_order_value: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0"),
    )
    max_discount: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    percentage_used: Mapped[int | None] = mapped_column(Integer, nullable=True)
    start_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    expiry_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="ACTIVE", server_default=text("'ACTIVE'")
    )
    discount_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = _created_at_column()
    updated_at: Mapped[datetime] = _updated_at_column()
