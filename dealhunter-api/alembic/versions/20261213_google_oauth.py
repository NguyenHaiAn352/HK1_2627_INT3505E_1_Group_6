"""Add Google identities and one-time OAuth login tickets.

Revision ID: 20261213_google_oauth
Revises: 20261201_auth_families
Create Date: 2026-12-13
"""

from alembic import op
import sqlalchemy as sa


revision = "20261213_google_oauth"
down_revision = "20261210_user_interactions"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "users",
        "password_hash",
        existing_type=sa.String(length=255),
        nullable=True,
    )
    op.create_table(
        "user_identities",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("provider_subject", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "provider_subject", name="uq_user_identity_provider_subject"),
        sa.UniqueConstraint("user_id", "provider", name="uq_user_identity_user_provider"),
    )
    op.create_index("ix_user_identities_user_id", "user_identities", ["user_id"])

    op.create_table(
        "oauth_login_tickets",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ticket_hash"),
    )
    op.create_index("ix_oauth_login_tickets_user_id", "oauth_login_tickets", ["user_id"])
    op.create_index("ix_oauth_login_tickets_ticket_hash", "oauth_login_tickets", ["ticket_hash"])


def downgrade():
    op.drop_index("ix_oauth_login_tickets_ticket_hash", table_name="oauth_login_tickets")
    op.drop_index("ix_oauth_login_tickets_user_id", table_name="oauth_login_tickets")
    op.drop_table("oauth_login_tickets")
    op.drop_index("ix_user_identities_user_id", table_name="user_identities")
    op.drop_table("user_identities")
    op.alter_column(
        "users",
        "password_hash",
        existing_type=sa.String(length=255),
        nullable=False,
    )
