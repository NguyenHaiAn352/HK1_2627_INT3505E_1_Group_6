"""Add anonymous voucher interaction feedback.

Revision ID: 20261210_user_interactions
Revises: 20261201_auth_families
Create Date: 2026-12-10
"""

from alembic import op
import sqlalchemy as sa


revision = "20261210_user_interactions"
down_revision = "20261201_auth_families"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "user_interactions",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("voucher_id", sa.Uuid(), nullable=False),
        sa.Column("product_title", sa.Text(), nullable=True),
        sa.Column("cart_total", sa.Numeric(12, 2), nullable=True),
        sa.Column("action_type", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action_type IN ('VIEW', 'COPY_CODE', 'CLICK_LINK')",
            name="ck_user_interactions_action_type",
        ),
        sa.CheckConstraint(
            "cart_total IS NULL OR cart_total >= 0",
            name="ck_user_interactions_cart_total_nonnegative",
        ),
        sa.ForeignKeyConstraint(
            ["voucher_id"],
            ["vouchers.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_user_interactions_created_action",
        "user_interactions",
        ["created_at", "action_type"],
    )
    op.create_index(
        "ix_user_interactions_voucher_created",
        "user_interactions",
        ["voucher_id", "created_at"],
    )


def downgrade():
    op.drop_index(
        "ix_user_interactions_voucher_created",
        table_name="user_interactions",
    )
    op.drop_index(
        "ix_user_interactions_created_action",
        table_name="user_interactions",
    )
    op.drop_table("user_interactions")
