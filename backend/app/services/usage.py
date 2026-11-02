from datetime import datetime, timezone
from math import ceil

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    CaptionTemplate,
    MediaFile,
    Project,
    Subscription,
    SubscriptionPlan,
    UsageRecord,
    User,
)


def _month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def get_plan(db: Session, user_id: str) -> SubscriptionPlan:
    subscription = db.scalar(
        select(Subscription)
        .where(Subscription.user_id == user_id, Subscription.status.in_(("active", "trialing")))
        .order_by(Subscription.created_at.desc())
    )
    if subscription:
        plan = db.get(SubscriptionPlan, subscription.plan_id)
        if plan and plan.active:
            return plan
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.key == "free"))
    if not plan:
        raise HTTPException(503, "Plan data is unavailable. Run database migrations first.")
    return plan


def usage_summary(db: Session, user_id: str) -> dict:
    plan = get_plan(db, user_id)
    period = _month_start()
    rows = db.execute(
        select(UsageRecord.operation, func.sum(UsageRecord.units))
        .where(UsageRecord.user_id == user_id, UsageRecord.period_start == period)
        .group_by(UsageRecord.operation)
    ).all()
    used = {name: int(units or 0) for name, units in rows}
    stored_bytes = db.scalar(
        select(func.coalesce(func.sum(MediaFile.size_bytes), 0))
        .join(Project, Project.id == MediaFile.project_id)
        .where(Project.user_id == user_id, MediaFile.status.in_(("pending", "ready")))
    )
    return {
        "plan": {
            "key": plan.key,
            "name": plan.name,
            "price_minor": plan.price_minor,
            "currency": plan.currency,
            "interval": plan.interval,
            "limits": plan.limits,
        },
        "period_start": period,
        "monthly_video_minutes_used": used.get("video_minutes", 0),
        "ai_transcriptions_used": used.get("ai_transcriptions", 0),
        "monthly_exports_used": used.get("exports", 0),
        "storage_bytes_used": int(stored_bytes or 0),
    }


def _limit_error(metric: str, limit: int, plan: str) -> HTTPException:
    label = {
        "max_resolution": "Maximum resolution",
        "max_fps": "Maximum frame rate",
        "monthly_exports": "Monthly export",
    }.get(metric, metric.replace("_", " "))
    return HTTPException(
        402,
        detail={
            "message": f"{label} limit reached on the {plan} plan.",
            "metric": metric,
            "limit": limit,
            "upgrade_available": True,
        },
    )


def _lock_user_quota(db: Session, user_id: str) -> None:
    db.scalar(select(User.id).where(User.id == user_id).with_for_update())


def ensure_upload_allowed(db: Session, user_id: str, size_bytes: int) -> None:
    _lock_user_quota(db, user_id)
    plan = get_plan(db, user_id)
    limits = plan.limits
    max_bytes = int(limits.get("max_upload_mb", 0)) * 1024 * 1024
    if size_bytes > max_bytes:
        raise _limit_error("max_upload_mb", int(limits["max_upload_mb"]), plan.name)
    storage_limit = int(limits.get("storage_mb", 0)) * 1024 * 1024
    stored = usage_summary(db, user_id)["storage_bytes_used"]
    if stored + size_bytes > storage_limit:
        raise _limit_error("storage_mb", int(limits["storage_mb"]), plan.name)


def ensure_transcription_allowed(
    db: Session,
    user_id: str,
    duration_seconds: float,
    *,
    uses_ai: bool,
) -> int:
    _lock_user_quota(db, user_id)
    plan = get_plan(db, user_id)
    limits = plan.limits
    minutes = max(1, ceil(duration_seconds / 60))
    summary = usage_summary(db, user_id)
    if summary["monthly_video_minutes_used"] + minutes > int(limits.get("monthly_video_minutes", 0)):
        raise _limit_error(
            "monthly_video_minutes",
            int(limits["monthly_video_minutes"]),
            plan.name,
        )
    if uses_ai and summary["ai_transcriptions_used"] + 1 > int(limits.get("ai_transcriptions", 0)):
        raise _limit_error("ai_transcriptions", int(limits["ai_transcriptions"]), plan.name)
    return minutes


def ensure_template_allowed(db: Session, user_id: str) -> None:
    _lock_user_quota(db, user_id)
    plan = get_plan(db, user_id)
    limit = int(plan.limits.get("templates", 0))
    count = db.scalar(
        select(func.count()).select_from(CaptionTemplate).where(
            CaptionTemplate.owner_id == user_id
        )
    ) or 0
    if count >= limit:
        raise _limit_error("templates", limit, plan.name)


def ensure_export_allowed(
    db: Session,
    user_id: str,
    resolution: int,
    frame_rate: int,
) -> None:
    _lock_user_quota(db, user_id)
    plan = get_plan(db, user_id)
    limits = plan.limits
    required_limits = {"max_resolution", "max_fps", "monthly_exports"}
    if required_limits - limits.keys():
        raise HTTPException(
            503,
            "Export limits are not configured for the current plan. Run database migrations.",
        )
    maximum_resolution = int(limits["max_resolution"])
    if resolution > maximum_resolution:
        raise _limit_error("max_resolution", maximum_resolution, plan.name)
    maximum_fps = int(limits["max_fps"])
    if frame_rate > maximum_fps:
        raise _limit_error("max_fps", maximum_fps, plan.name)
    maximum_exports = int(limits["monthly_exports"])
    used_exports = usage_summary(db, user_id)["monthly_exports_used"]
    if used_exports + 1 > maximum_exports:
        raise _limit_error("monthly_exports", maximum_exports, plan.name)


def record_usage(
    db: Session,
    user_id: str,
    operation: str,
    units: int,
    *,
    project_id: str | None = None,
    metadata: dict | None = None,
) -> UsageRecord:
    record = UsageRecord(
        user_id=user_id,
        project_id=project_id,
        operation=operation,
        units=units,
        period_start=_month_start(),
        metadata_json=metadata or {},
    )
    db.add(record)
    return record
