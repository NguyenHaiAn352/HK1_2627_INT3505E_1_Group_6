"""Add composite and trigram indexes on vouchers for high-volume queries.

Revision ID: 20261213_voucher_indexes
Revises: 20261213_google_oauth
Create Date: 2026-12-13
"""

from alembic import op

revision = "20261213_voucher_indexes"
down_revision = "20261213_google_oauth"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "ix_vouchers_status_created_at_id",
        "vouchers",
        ["status", "created_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_vouchers_status_discount_type_value",
        "vouchers",
        ["status", "discount_type", "discount_value"],
        unique=False,
    )
    op.create_index(
        "ix_vouchers_status_min_order",
        "vouchers",
        ["status", "min_order_value"],
        unique=False,
    )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_vouchers_title_trgm "
            "ON vouchers USING gin (title gin_trgm_ops)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_vouchers_code_trgm "
            "ON vouchers USING gin (code gin_trgm_ops)"
        )


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_vouchers_code_trgm")
        op.execute("DROP INDEX IF EXISTS ix_vouchers_title_trgm")
    op.drop_index("ix_vouchers_status_min_order", table_name="vouchers")
    op.drop_index("ix_vouchers_status_discount_type_value", table_name="vouchers")
    op.drop_index("ix_vouchers_status_created_at_id", table_name="vouchers")
