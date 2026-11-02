import hashlib
import hmac
import json

import razorpay
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.config import settings
from app.database import get_db
from app.models import PaymentEvent, Subscription, SubscriptionPlan
from app.schemas_accounts import CheckoutRequest
from app.services.usage import usage_summary

router = APIRouter(prefix="/api", tags=["plans and billing"])


def _client():
    if not settings.razorpay_key_id or not settings.razorpay_key_secret:
        raise HTTPException(503, "Razorpay billing is not configured.")
    return razorpay.Client(auth=(settings.razorpay_key_id, settings.razorpay_key_secret))


@router.get("/plans")
def list_plans(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(SubscriptionPlan)
        .where(SubscriptionPlan.active.is_(True))
        .order_by(SubscriptionPlan.price_minor, SubscriptionPlan.name)
    )
    return [{
        "key": row.key,
        "name": row.name,
        "price_minor": row.price_minor,
        "currency": row.currency,
        "interval": row.interval,
        "limits": row.limits,
        "purchase_available": row.key == "free" or bool(row.provider_plan_id),
    } for row in rows]


@router.get("/usage")
def get_usage(user: CurrentUser, db: Session = Depends(get_db)):
    summary = usage_summary(db, user.id)
    summary["limits"] = summary["plan"]["limits"]
    return summary


@router.post("/billing/checkout")
def create_checkout(
    payload: CheckoutRequest,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    plan_key = payload.plan_key
    plan = db.scalar(
        select(SubscriptionPlan).where(
            SubscriptionPlan.key == plan_key,
            SubscriptionPlan.active.is_(True),
        )
    )
    if not plan:
        raise HTTPException(404, "This subscription plan is not available.")
    if not plan.provider_plan_id:
        raise HTTPException(503, "This plan has no configured Razorpay plan ID.")
    client = _client()
    try:
        result = client.subscription.create(data={
            "plan_id": plan.provider_plan_id,
            "customer_notify": 1,
            "total_count": 120,
            "notes": {"dreamer_user_id": user.id, "dreamer_plan_key": plan.key},
        })
    except Exception as error:
        raise HTTPException(502, f"Razorpay could not create the subscription: {error}") from error
    subscription_id = result.get("id")
    short_url = result.get("short_url")
    if not subscription_id or not short_url:
        raise HTTPException(502, "Razorpay returned an incomplete subscription response.")
    db.add(Subscription(
        user_id=user.id,
        plan_id=plan.id,
        provider="razorpay",
        provider_subscription_id=subscription_id,
        status="created",
    ))
    db.commit()
    return {"subscription_id": subscription_id, "checkout_url": short_url}


@router.post("/billing/webhook")
async def razorpay_webhook(
    request: Request,
    db: Session = Depends(get_db),
    signature: str | None = Header(default=None, alias="X-Razorpay-Signature"),
    event_id: str | None = Header(default=None, alias="X-Razorpay-Event-Id"),
):
    if not settings.razorpay_webhook_secret:
        raise HTTPException(503, "Razorpay webhook verification is not configured.")
    if not signature or not event_id:
        raise HTTPException(400, "Razorpay webhook signature or event ID is missing.")
    if len(event_id) > 160:
        raise HTTPException(400, "Razorpay webhook event ID is invalid.")
    raw_body = await request.body()
    expected = hmac.new(
        settings.razorpay_webhook_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(400, "Razorpay webhook signature is invalid.")
    try:
        event = json.loads(raw_body)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HTTPException(400, "Razorpay webhook body is invalid JSON.") from error

    if db.scalar(select(PaymentEvent.id).where(PaymentEvent.provider_event_id == event_id)):
        return {"received": True, "duplicate": True}

    event_type = event.get("event", "")
    entity = (
        event.get("payload", {})
        .get("subscription", {})
        .get("entity", {})
    )
    subscription_id = entity.get("id")
    status_map = {
        "subscription.activated": "active",
        "subscription.charged": "active",
        "subscription.pending": "pending",
        "subscription.halted": "past_due",
        "subscription.cancelled": "cancelled",
        "subscription.completed": "expired",
    }
    if subscription_id and event_type in status_map:
        subscription = db.scalar(
            select(Subscription).where(
                Subscription.provider == "razorpay",
                Subscription.provider_subscription_id == subscription_id,
            )
        )
        if subscription:
            subscription.status = status_map[event_type]

    db.add(PaymentEvent(
        provider_event_id=event_id,
        event_type=event_type[:100],
        payload_digest=hashlib.sha256(raw_body).hexdigest(),
    ))
    db.commit()
    return {"received": True}
