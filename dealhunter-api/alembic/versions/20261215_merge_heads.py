"""Merge access-token and voucher-index migration branches.

Revision ID: 20261215_merge_heads
Revises: 20261213_access_deny, 20261213_voucher_indexes
Create Date: 2026-12-15
"""

revision = "20261215_merge_heads"
down_revision = ("20261213_access_deny", "20261213_voucher_indexes")
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
