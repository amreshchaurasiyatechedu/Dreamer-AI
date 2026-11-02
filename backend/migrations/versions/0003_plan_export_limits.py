"""Add configurable frame-rate and monthly-export limits to plans.

Revision ID: 0003_plan_export_limits
Revises: 0002_auth_consent_google
"""
from alembic import op
import sqlalchemy as sa


revision = "0003_plan_export_limits"
down_revision = "0002_auth_consent_google"
branch_labels = None
depends_on = None


DEFAULT_EXPORT_LIMITS = {
    "free": {"max_resolution": 720, "max_fps": 30, "monthly_exports": 10},
    "starter": {"max_resolution": 1080, "max_fps": 60, "monthly_exports": 50},
    "pro": {"max_resolution": 2160, "max_fps": 60, "monthly_exports": 200},
    "business": {"max_resolution": 2160, "max_fps": 60, "monthly_exports": 1000},
}


def upgrade() -> None:
    plans = sa.table(
        "subscription_plans",
        sa.column("key", sa.String()),
        sa.column("limits", sa.JSON()),
    )
    connection = op.get_bind()
    for key, defaults in DEFAULT_EXPORT_LIMITS.items():
        row = connection.execute(
            sa.select(plans.c.limits).where(plans.c.key == key)
        ).first()
        if not row:
            continue
        limits = dict(row[0] or {})
        for limit_name, default in defaults.items():
            limits.setdefault(limit_name, default)
        connection.execute(
            sa.update(plans)
            .where(plans.c.key == key)
            .values(limits=limits)
        )


def downgrade() -> None:
    plans = sa.table(
        "subscription_plans",
        sa.column("key", sa.String()),
        sa.column("limits", sa.JSON()),
    )
    connection = op.get_bind()
    for key in DEFAULT_EXPORT_LIMITS:
        row = connection.execute(
            sa.select(plans.c.limits).where(plans.c.key == key)
        ).first()
        if not row:
            continue
        limits = dict(row[0] or {})
        limits.pop("max_fps", None)
        limits.pop("monthly_exports", None)
        connection.execute(
            sa.update(plans)
            .where(plans.c.key == key)
            .values(limits=limits)
        )
