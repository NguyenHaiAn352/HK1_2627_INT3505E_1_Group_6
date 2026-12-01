"""Data collection run model."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

from src.api.extensions import db
from src.api.models.common import _utc_now, _uuid_column


class CollectionRun(db.Model):
    __tablename__ = "collection_runs"
    __table_args__ = (
        CheckConstraint(
            "source_type = 'ACCESSTRADE'", name="ck_collection_runs_source_type"
        ),
        CheckConstraint(
            "triggered_by IN ('SCHEDULER', 'ADMIN')",
            name="ck_collection_runs_triggered_by",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'RUNNING', 'SUCCESS', 'FAILED')",
            name="ck_collection_runs_status",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_column()
    platform_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("platforms.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_type: Mapped[str] = mapped_column(
        String(30), nullable=False, default="ACCESSTRADE",
        server_default=text("'ACCESSTRADE'")
    )
    triggered_by: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="PENDING", server_default=text("'PENDING'")
    )
    total_fetched: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    inserted_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    updated_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
