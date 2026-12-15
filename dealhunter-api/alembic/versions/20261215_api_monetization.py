"""Add public API plans, subscriptions and monthly usage.

Revision ID: 20261215_api_monetization
Revises: 20261213_access_deny
"""

from alembic import op
import sqlalchemy as sa


revision = "20261215_api_monetization"
down_revision = "20261213_access_deny"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "api_plans",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("monthly_quota", sa.Integer(), nullable=False),
        sa.Column("requests_per_minute", sa.Integer(), nullable=False),
        sa.Column("price_monthly", sa.Numeric(12, 2), server_default=sa.text("0"), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default=sa.text("'VND'"), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )

    op.create_table(
        "api_subscriptions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("provider", sa.String(length=30), server_default=sa.text("'SANDBOX'"), nullable=False),
        sa.Column("provider_subscription_id", sa.String(length=255), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('ACTIVE', 'CANCELED', 'PAUSED')", name="ck_api_subscriptions_status"),
        sa.ForeignKeyConstraint(["plan_id"], ["api_plans.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index("ix_api_subscriptions_user_id", "api_subscriptions", ["user_id"])
    op.create_index("ix_api_subscriptions_plan_id", "api_subscriptions", ["plan_id"])

    op.create_table(
        "api_usage",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "period_start", name="uq_api_usage_user_period"),
    )
    op.create_index("ix_api_usage_user_id", "api_usage", ["user_id"])
    op.create_index("ix_api_usage_period_start", "api_usage", ["period_start"])

    op.bulk_insert(
        sa.table(
            "api_plans",
            sa.column("code", sa.String()),
            sa.column("name", sa.String()),
            sa.column("monthly_quota", sa.Integer()),
            sa.column("requests_per_minute", sa.Integer()),
            sa.column("price_monthly", sa.Numeric()),
            sa.column("currency", sa.String()),
            sa.column("active", sa.Boolean()),
        ),
        [
            {"code": "FREE", "name": "Free", "monthly_quota": 1000, "requests_per_minute": 30, "price_monthly": 0, "currency": "VND", "active": True},
            {"code": "DEVELOPER", "name": "Developer", "monthly_quota": 10000, "requests_per_minute": 120, "price_monthly": 490000, "currency": "VND", "active": True},
            {"code": "PRO", "name": "Pro", "monthly_quota": 100000, "requests_per_minute": 300, "price_monthly": 1990000, "currency": "VND", "active": True},
        ],
    )


def downgrade():
    op.drop_index("ix_api_usage_period_start", table_name="api_usage")
    op.drop_index("ix_api_usage_user_id", table_name="api_usage")
    op.drop_table("api_usage")
    op.drop_index("ix_api_subscriptions_plan_id", table_name="api_subscriptions")
    op.drop_index("ix_api_subscriptions_user_id", table_name="api_subscriptions")
    op.drop_table("api_subscriptions")
    op.drop_table("api_plans")
