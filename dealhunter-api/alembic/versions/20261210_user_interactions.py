"""Marker for the existing user_interactions schema.

Revision ID: 20261210_user_interactions
Revises: 20261201_auth_families
Create Date: 2026-12-10

The table already exists in deployed databases. This source-only marker restores
Alembic continuity without recreating or modifying it.
"""

revision = "20261210_user_interactions"
down_revision = "20261201_auth_families"
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
