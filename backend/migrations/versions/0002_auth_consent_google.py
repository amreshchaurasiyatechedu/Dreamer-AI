"""Persist account consent and Google identity.

Revision ID: 0002_auth_consent_google
Revises: 0001_saas_core
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_auth_consent_google"
down_revision = "0001_saas_core"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("google_subject", sa.String(255), nullable=True),
    )
    op.create_index("ix_users_google_subject", "users", ["google_subject"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_google_subject", table_name="users")
    op.drop_column("users", "google_subject")
    op.drop_column("users", "terms_accepted_at")
