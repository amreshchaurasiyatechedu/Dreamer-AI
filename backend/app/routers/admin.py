from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StrictInt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.config import settings
from app.database import get_db, verify_database
from app.models import Project, Subscription, SubscriptionPlan, UsageRecord, User
from app.services.export_jobs import list_export_jobs
from app.services.subtitles import export_capabilities

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access is required.")


class UserStatusUpdate(BaseModel):
    is_active: bool


class PlanUpdate(BaseModel):
    price_minor: int = Field(ge=0)
    currency: str = Field(default="INR", pattern=r"^[A-Za-z]{3}$")
    interval: str = Field(default="month", pattern=r"^(month|year)$")
    limits: dict[str, StrictInt]
    provider_plan_id: str | None = Field(default=None, max_length=120)
    active: bool = True


@router.get("/users")
def admin_users(user: CurrentUser, db: Session = Depends(get_db), limit: int = 100):
    _require_admin(user)
    rows = db.scalars(select(User).order_by(User.created_at.desc()).limit(max(1, min(250, limit))))
    return [{
        "id": item.id,
        "email": item.email,
        "display_name": item.display_name,
        "role": item.role,
        "is_active": item.is_active,
        "created_at": item.created_at,
    } for item in rows]


@router.patch("/users/{user_id}/status")
def update_user_status(
    user_id: str,
    payload: UserStatusUpdate,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    _require_admin(user)
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "User not found.")
    if target.id == user.id and not payload.is_active:
        raise HTTPException(422, "Administrators cannot disable their own account.")
    target.is_active = payload.is_active
    db.commit()
    return {"id": target.id, "is_active": target.is_active}


@router.get("/plans")
def admin_plans(user: CurrentUser, db: Session = Depends(get_db)):
    _require_admin(user)
    rows = db.scalars(select(SubscriptionPlan).order_by(SubscriptionPlan.price_minor))
    return [{
        "id": item.id,
        "key": item.key,
        "name": item.name,
        "price_minor": item.price_minor,
        "currency": item.currency,
        "interval": item.interval,
        "limits": item.limits,
        "provider_plan_id": item.provider_plan_id,
        "active": item.active,
    } for item in rows]


@router.patch("/plans/{plan_key}")
def update_plan(
    plan_key: str,
    payload: PlanUpdate,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    _require_admin(user)
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.key == plan_key))
    if not plan:
        raise HTTPException(404, "Plan not found.")
    limits = payload.limits
    required_limits = {
        "monthly_video_minutes", "max_upload_mb", "storage_mb", "max_resolution",
        "max_fps", "monthly_exports", "ai_transcriptions", "templates",
    }
    if required_limits - limits.keys() or any(
        type(limits[key]) is not int or limits[key] < 0 for key in required_limits
    ):
        raise HTTPException(422, "All plan limits must be non-negative integers.")
    if limits["max_resolution"] not in {720, 1080, 1440, 2160}:
        raise HTTPException(422, "Maximum export resolution must be 720, 1080, 1440 or 2160.")
    if limits["max_fps"] not in {24, 25, 30, 50, 60}:
        raise HTTPException(422, "Maximum export frame rate must be 24, 25, 30, 50 or 60.")
    plan.price_minor = payload.price_minor
    plan.currency = payload.currency.upper()
    plan.interval = payload.interval
    plan.limits = limits
    plan.provider_plan_id = payload.provider_plan_id
    plan.active = payload.active
    db.commit()
    return {"key": plan.key, "active": plan.active, "limits": plan.limits}


@router.get("/overview")
def admin_overview(user: CurrentUser, db: Session = Depends(get_db)):
    _require_admin(user)
    try:
        verify_database()
        db_status = "ok"
    except Exception as error:
        raise HTTPException(503, f"Database unavailable: {error}") from error
    totals = {
        "users": db.scalar(select(func.count(User.id))) or 0,
        "projects": db.scalar(select(func.count(Project.id))) or 0,
        "active_subscriptions": db.scalar(
            select(func.count(Subscription.id)).where(Subscription.status == "active")
        ) or 0,
        "usage_records": db.scalar(select(func.count(UsageRecord.id))) or 0,
    }
    try:
        ffmpeg_status = "ok" if export_capabilities()["codecs"] else "no supported encoders"
    except Exception:
        ffmpeg_status = "unavailable"
    jobs = list_export_jobs(settings.export_dir, 25)
    return {
        "system": {"database": db_status, "ffmpeg": ffmpeg_status},
        "totals": totals,
        "recent_jobs": jobs,
        "failed_jobs": [job for job in jobs if job["status"] == "failed"],
    }
