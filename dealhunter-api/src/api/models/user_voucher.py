"""User-saved voucher model."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from src.api.extensions import db
from src.api.models.common import _created_at_column, _uuid_column


class UserSavedVoucher(db.Model):
    __tablename__ = "user_saved_vouchers"
    __table_args__ = (
        UniqueConstraint("user_id", "voucher_id", name="uq_user_saved_vouchers_user"),
    )

    id: Mapped[uuid.UUID] = _uuid_column()
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    voucher_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("vouchers.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_at: Mapped[datetime] = _created_at_column()
