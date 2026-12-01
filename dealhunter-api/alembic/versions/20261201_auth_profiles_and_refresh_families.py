"""Add public display names and refresh-token families.

Revision ID: 20261201_auth_families
Revises: 9c697b5e3ad2
Create Date: 2026-12-01
"""

from alembic import op
import sqlalchemy as sa


revision = "20261201_auth_families"
down_revision = "9c697b5e3ad2"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "users", "email", existing_type=sa.String(length=100), type_=sa.String(length=254),
        existing_nullable=False,
    )
    op.add_column("users", sa.Column("display_name", sa.String(length=100), nullable=True))
    op.execute("UPDATE users SET display_name = username WHERE display_name IS NULL")

    op.add_column("refresh_tokens", sa.Column("family_id", sa.Uuid(), nullable=True))
    op.execute("UPDATE refresh_tokens SET family_id = id WHERE family_id IS NULL")
    op.alter_column("refresh_tokens", "family_id", existing_type=sa.Uuid(), nullable=False)
    op.add_column(
        "refresh_tokens", sa.Column("replaced_by_hash", sa.String(length=64), nullable=True)
    )
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"])

    op.alter_column(
        "user_preferences", "keyword", existing_type=sa.String(length=255), nullable=True
    )
    op.alter_column(
        "user_preferences", "discount_type", existing_type=sa.String(length=30), nullable=True
    )


def downgrade():
    op.alter_column(
        "user_preferences", "discount_type", existing_type=sa.String(length=30), nullable=False
    )
    op.alter_column(
        "user_preferences", "keyword", existing_type=sa.String(length=255), nullable=False
    )
    op.drop_index("ix_refresh_tokens_family_id", table_name="refresh_tokens")
    op.drop_column("refresh_tokens", "replaced_by_hash")
    op.drop_column("refresh_tokens", "family_id")
    op.drop_column("users", "display_name")
    op.alter_column(
        "users", "email", existing_type=sa.String(length=254), type_=sa.String(length=100),
        existing_nullable=False,
    )
