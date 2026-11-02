"""Create persistent accounts, projects, media, plans and usage.

Revision ID: 0001_saas_core
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_saas_core"
down_revision = None
branch_labels = None
depends_on = None

plans = sa.table(
    "subscription_plans",
    sa.column("id", sa.String(36)),
    sa.column("key", sa.String(30)),
    sa.column("name", sa.String(80)),
    sa.column("price_minor", sa.Integer()),
    sa.column("currency", sa.String(3)),
    sa.column("interval", sa.String(20)),
    sa.column("limits", sa.JSON()),
    sa.column("active", sa.Boolean()),
)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("email_verified_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_role", "users", ["role"])

    op.create_table(
        "user_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_digest", sa.String(64), nullable=False),
        sa.Column("csrf_digest", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])
    op.create_index("ix_user_sessions_token_digest", "user_sessions", ["token_digest"], unique=True)
    op.create_index("ix_user_sessions_expires_at", "user_sessions", ["expires_at"])

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_digest", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])
    op.create_index("ix_password_reset_tokens_digest", "password_reset_tokens", ["token_digest"], unique=True)

    op.create_table(
        "subscription_plans",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("key", sa.String(30), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("price_minor", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("interval", sa.String(20), nullable=False),
        sa.Column("limits", sa.JSON(), nullable=False),
        sa.Column("provider_plan_id", sa.String(120)),
        sa.Column("active", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_subscription_plans_key", "subscription_plans", ["key"], unique=True)

    op.create_table(
        "projects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("language", sa.String(32), nullable=False),
        sa.Column("duration_seconds", sa.Float()),
        sa.Column("caption_style", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_projects_user_id", "projects", ["user_id"])
    op.create_index("ix_projects_status", "projects", ["status"])

    op.create_table(
        "media_files",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("storage_key", sa.String(1024), nullable=False),
        sa.Column("original_name", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_media_files_project_id", "media_files", ["project_id"])
    op.create_index("ix_media_files_storage_key", "media_files", ["storage_key"], unique=True)
    op.create_index("ix_media_files_status", "media_files", ["status"])

    op.create_table(
        "caption_segments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("start_ms", sa.Integer(), nullable=False),
        sa.Column("end_ms", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("speaker_id", sa.String(80)),
        sa.Column("estimated", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_caption_segments_project_id", "caption_segments", ["project_id"])

    op.create_table(
        "caption_templates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("is_public", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_caption_templates_owner_id", "caption_templates", ["owner_id"])

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", sa.String(36), sa.ForeignKey("subscription_plans.id"), nullable=False),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("provider_subscription_id", sa.String(160)),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True)),
        sa.Column("period_end", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("provider", "provider_subscription_id", name="uq_subscription_provider_id"),
    )
    op.create_index("ix_subscriptions_user_id", "subscriptions", ["user_id"])
    op.create_index("ix_subscriptions_status", "subscriptions", ["status"])

    op.create_table(
        "payment_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("provider_event_id", sa.String(160), nullable=False),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("payload_digest", sa.String(64), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_payment_events_provider_event_id", "payment_events", ["provider_event_id"], unique=True)
    op.create_index("ix_payment_events_event_type", "payment_events", ["event_type"])

    op.create_table(
        "usage_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="SET NULL")),
        sa.Column("operation", sa.String(40), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_usage_records_user_id", "usage_records", ["user_id"])
    op.create_index("ix_usage_records_project_id", "usage_records", ["project_id"])
    op.create_index("ix_usage_records_operation", "usage_records", ["operation"])
    op.create_index("ix_usage_records_period_start", "usage_records", ["period_start"])

    op.create_table(
        "render_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_render_jobs_user_id", "render_jobs", ["user_id"])
    op.create_index("ix_render_jobs_project_id", "render_jobs", ["project_id"])
    op.create_index("ix_render_jobs_status", "render_jobs", ["status"])

    op.create_table(
        "brand_kits",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("colors", sa.JSON(), nullable=False),
        sa.Column("font_family", sa.String(80), nullable=False),
        sa.Column("logo_storage_key", sa.String(1024)),
        sa.Column("logo_pending_key", sa.String(1024)),
        sa.Column("logo_pending_content_type", sa.String(120)),
        sa.Column("default_style", sa.JSON(), nullable=False),
        sa.Column("default_animation", sa.String(40), nullable=False),
        sa.Column("default_position", sa.String(20), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_brand_kits_user_id", "brand_kits", ["user_id"])

    op.bulk_insert(plans, [
        {"id": "plan-free", "key": "free", "name": "Free", "price_minor": 0, "currency": "INR", "interval": "month",
         "limits": {"monthly_video_minutes": 30, "max_upload_mb": 250, "storage_mb": 1024, "max_resolution": 720, "ai_transcriptions": 5, "templates": 4}, "active": True},
        {"id": "plan-starter", "key": "starter", "name": "Starter", "price_minor": 0, "currency": "INR", "interval": "month",
         "limits": {"monthly_video_minutes": 120, "max_upload_mb": 1024, "storage_mb": 10240, "max_resolution": 1080, "ai_transcriptions": 30, "templates": 10}, "active": True},
        {"id": "plan-pro", "key": "pro", "name": "Pro", "price_minor": 0, "currency": "INR", "interval": "month",
         "limits": {"monthly_video_minutes": 600, "max_upload_mb": 5120, "storage_mb": 102400, "max_resolution": 2160, "ai_transcriptions": 200, "templates": 100}, "active": True},
        {"id": "plan-business", "key": "business", "name": "Business", "price_minor": 0, "currency": "INR", "interval": "month",
         "limits": {"monthly_video_minutes": 3000, "max_upload_mb": 20480, "storage_mb": 1048576, "max_resolution": 2160, "ai_transcriptions": 1000, "templates": 1000}, "active": True},
    ])


def downgrade() -> None:
    for table in (
        "brand_kits", "render_jobs", "usage_records", "subscriptions",
        "caption_templates", "caption_segments", "media_files", "projects", "payment_events",
        "subscription_plans", "password_reset_tokens", "user_sessions", "users",
    ):
        op.drop_table(table)
