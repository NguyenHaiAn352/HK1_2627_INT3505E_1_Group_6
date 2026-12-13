"""Add access token denylist for logout revocation.

Revision ID: 20261213_access_deny
Revises: 20261213_google_oauth
Create Date: 2026-12-13
"""

from alembic import op
import sqlalchemy as sa


revision = "20261213_access_deny"
down_revision = "20261213_google_oauth"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "access_token_denylist",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("jti", sa.String(length=255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("jti"),
    )
    op.create_index("ix_access_token_denylist_user_id", "access_token_denylist", ["user_id"])
    op.create_index("ix_access_token_denylist_jti", "access_token_denylist", ["jti"])


def downgrade():
    op.drop_index("ix_access_token_denylist_jti", table_name="access_token_denylist")
    op.drop_index("ix_access_token_denylist_user_id", table_name="access_token_denylist")
    op.drop_table("access_token_denylist")
