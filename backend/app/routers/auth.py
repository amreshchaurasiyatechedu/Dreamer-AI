import hashlib
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from urllib.parse import urlencode

import requests
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    CurrentUser,
    clear_session,
    hash_password,
    issue_session,
    verify_password,
)
from app.config import settings
from app.database import get_db
from app.models import (
    PasswordResetToken,
    Subscription,
    SubscriptionPlan,
    User,
    UserSession,
    utcnow,
)
from app.rate_limit import limiter
from app.schemas_accounts import (
    LoginRequest,
    AuthResponse,
    GoogleStartRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
    UserResponse,
)

router = APIRouter(prefix="/api/auth", tags=["authentication"])
GOOGLE_STATE_COOKIE = "dreamer_google_oauth_state"
GOOGLE_STATE_PATH = "/api/auth/google"


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _require_csrf(request: Request) -> str:
    cookie = request.cookies.get(CSRF_COOKIE, "")
    header = request.headers.get("X-CSRF-Token", "")
    if not cookie or not header or not secrets.compare_digest(cookie, header):
        raise HTTPException(403, "Refresh the page and try again.")
    return cookie


def _user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id, email=user.email, display_name=user.display_name, role=user.role
    )


def _normalise_email(email: str) -> str:
    return email.strip().casefold()


def _google_is_configured() -> bool:
    return bool(
        settings.google_client_id
        and settings.google_client_secret
        and settings.google_redirect_uri
    )


def _create_user(
    db: Session,
    *,
    email: str,
    display_name: str,
    terms_accepted_at: datetime | None,
    password: str | None = None,
    google_subject: str | None = None,
) -> User:
    admin_emails = {
        _normalise_email(item)
        for item in settings.admin_emails.split(",")
        if item.strip()
    }
    user = User(
        email=email,
        password_hash=hash_password(
            password if password is not None else secrets.token_urlsafe(64)
        ),
        display_name=display_name,
        role="admin" if email in admin_emails else "user",
        email_verified_at=utcnow() if google_subject else None,
        terms_accepted_at=terms_accepted_at,
        google_subject=google_subject,
    )
    free_plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.key == "free"))
    if not free_plan:
        raise HTTPException(503, "Plan data is unavailable. Run database migrations first.")
    db.add(user)
    db.flush()
    db.add(Subscription(user_id=user.id, plan_id=free_plan.id, provider="manual", status="active"))
    db.commit()
    db.refresh(user)
    return user


def _google_frontend_redirect(*, success: bool, reason: str = "") -> RedirectResponse:
    query = {"auth": "google_success" if success else "google_error"}
    if reason:
        query["reason"] = reason
    return RedirectResponse(
        f"{settings.frontend_base_url.rstrip('/')}/?{urlencode(query)}",
        status_code=303,
    )


def _clear_google_state(response: Response) -> None:
    response.delete_cookie(
        GOOGLE_STATE_COOKIE,
        path=GOOGLE_STATE_PATH,
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite=settings.auth_cookie_samesite,
    )


@router.get("/providers")
def auth_providers():
    return {"google": _google_is_configured()}


@router.get("/csrf")
def csrf_token(response: Response, request: Request):
    token = request.cookies.get(CSRF_COOKIE) or secrets.token_urlsafe(32)
    response.set_cookie(
        CSRF_COOKIE,
        token,
        httponly=False,
        secure=settings.auth_cookie_secure,
        samesite=settings.auth_cookie_samesite,
        max_age=3600,
        path="/",
    )
    return {"csrf_token": token}


@router.post("/register", response_model=AuthResponse, status_code=201)
@limiter.limit("5/minute")
def register(payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    _require_csrf(request)
    email = _normalise_email(str(payload.email))
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists.")

    user = _create_user(
        db,
        email=email,
        display_name=payload.display_name,
        terms_accepted_at=utcnow(),
        password=payload.password,
    )
    csrf_token = issue_session(response, user, db)
    return {"id": user.id, "email": user.email, "display_name": user.display_name,
            "role": user.role, "csrf_token": csrf_token}


@router.post("/login", response_model=AuthResponse)
@limiter.limit("10/minute")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    _require_csrf(request)
    user = db.scalar(select(User).where(User.email == _normalise_email(str(payload.email))))
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Email or password is incorrect.")
    csrf_token = issue_session(response, user, db, remember_me=payload.remember_me)
    return {"id": user.id, "email": user.email, "display_name": user.display_name,
            "role": user.role, "csrf_token": csrf_token}


@router.post("/google/start")
def google_start(
    payload: GoogleStartRequest,
    request: Request,
    response: Response,
):
    _require_csrf(request)
    if not _google_is_configured():
        raise HTTPException(503, "Google sign-in is unavailable until OAuth credentials are configured.")
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    authorization_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "prompt": "select_account",
    })
    response.set_cookie(
        GOOGLE_STATE_COOKIE,
        f"{state}:{nonce}:{int(payload.terms_accepted)}",
        max_age=600,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        path=GOOGLE_STATE_PATH,
    )
    return {"authorization_url": authorization_url}


@router.get("/google/callback")
def google_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
):
    cookie = request.cookies.get(GOOGLE_STATE_COOKIE, "")
    parts = cookie.split(":")
    if not state or len(parts) != 3 or not secrets.compare_digest(parts[0], state):
        response = _google_frontend_redirect(success=False, reason="invalid_state")
        _clear_google_state(response)
        return response
    nonce, terms_accepted = parts[1], parts[2] == "1"
    if error or not code or not _google_is_configured():
        response = _google_frontend_redirect(success=False, reason="cancelled" if error else "unavailable")
        _clear_google_state(response)
        return response

    try:
        from google.auth.transport.requests import Request as GoogleRequest
        from google.oauth2 import id_token

        token_response = requests.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=10,
        )
        token_response.raise_for_status()
        token_data = token_response.json()
        claims = id_token.verify_oauth2_token(
            token_data["id_token"],
            GoogleRequest(),
            settings.google_client_id,
        )
        if claims.get("nonce") != nonce:
            raise ValueError("Google identity nonce did not match the authorization request.")
        if claims.get("email_verified") is not True:
            raise ValueError("Google did not verify the account email address.")
        email = _normalise_email(str(claims["email"]))
        subject = str(claims["sub"])
        if not email or not subject:
            raise ValueError("Google identity did not contain an email and subject.")
    except (KeyError, ValueError, requests.RequestException) as exception:
        response = _google_frontend_redirect(success=False, reason="verification_failed")
        _clear_google_state(response)
        return response
    except Exception as exception:
        from google.auth.exceptions import GoogleAuthError

        if not isinstance(exception, GoogleAuthError):
            raise
        response = _google_frontend_redirect(success=False, reason="verification_failed")
        _clear_google_state(response)
        return response

    user = db.scalar(select(User).where(User.google_subject == subject))
    if user and user.email != email:
        response = _google_frontend_redirect(success=False, reason="account_mismatch")
        _clear_google_state(response)
        return response
    if not user:
        existing_email = db.scalar(select(User).where(User.email == email))
        if existing_email:
            response = _google_frontend_redirect(success=False, reason="email_exists")
            _clear_google_state(response)
            return response
        if not terms_accepted:
            response = _google_frontend_redirect(success=False, reason="terms_required")
            _clear_google_state(response)
            return response
        name = str(claims.get("name") or "").strip()[:120]
        user = _create_user(
            db,
            email=email,
            display_name=name,
            terms_accepted_at=utcnow(),
            google_subject=subject,
        )
    if not user.is_active:
        response = _google_frontend_redirect(success=False, reason="account_disabled")
        _clear_google_state(response)
        return response

    response = _google_frontend_redirect(success=True)
    _clear_google_state(response)
    issue_session(response, user, db, remember_me=True)
    return response


@router.get("/me", response_model=UserResponse)
def current_user(user: CurrentUser):
    return _user_response(user)


@router.post("/logout", status_code=204)
def logout(user: CurrentUser, request: Request, response: Response, db: Session = Depends(get_db)):
    session_token = request.cookies.get(SESSION_COOKIE)
    if session_token:
        session = db.scalar(
            select(UserSession).where(UserSession.token_digest == _digest(session_token))
        )
        if session and session.user_id == user.id:
            db.delete(session)
            db.commit()
    clear_session(response)
    response.status_code = 204
    return response


def _send_password_reset(email: str, token: str) -> None:
    if not settings.smtp_host or not settings.smtp_from_email:
        raise RuntimeError("Password reset email is not configured. Configure SMTP_HOST and SMTP_FROM_EMAIL.")
    query = urlencode({"token": token})
    message = EmailMessage()
    message["Subject"] = "Reset your Dreamer AI password"
    message["From"] = settings.smtp_from_email
    message["To"] = email
    message.set_content(
        f"Use this link to reset your Dreamer AI password:\n"
        f"{settings.frontend_base_url.rstrip('/')}/?{query}\n\n"
        f"This link expires in {settings.password_reset_minutes} minutes. "
        "If you did not request this, you can ignore this email."
    )
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
        if settings.smtp_use_tls:
            server.starttls()
        if settings.smtp_username:
            server.login(settings.smtp_username, settings.smtp_password)
        server.send_message(message)


@router.post("/password-reset", status_code=202)
@limiter.limit("5/minute")
def request_password_reset(
    payload: PasswordResetRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    _require_csrf(request)
    if not settings.smtp_host or not settings.smtp_from_email:
        raise HTTPException(503, "Password reset is unavailable until SMTP is configured.")
    user = db.scalar(select(User).where(User.email == _normalise_email(str(payload.email))))
    if user and user.is_active:
        raw_token = secrets.token_urlsafe(48)
        token = PasswordResetToken(
            user_id=user.id,
            token_digest=_digest(raw_token),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings.password_reset_minutes),
        )
        db.add(token)
        db.commit()
        try:
            _send_password_reset(user.email, raw_token)
        except (OSError, smtplib.SMTPException, RuntimeError) as error:
            db.delete(token)
            db.commit()
            raise HTTPException(503, f"Could not send password reset email: {error}") from error
    return {"message": "If that account exists, password reset instructions have been sent."}


@router.post("/password-reset/confirm", status_code=204)
@limiter.limit("5/minute")
def confirm_password_reset(
    payload: PasswordResetConfirm,
    request: Request,
    db: Session = Depends(get_db),
):
    _require_csrf(request)
    token = db.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.token_digest == _digest(payload.token),
            PasswordResetToken.used_at.is_(None),
        )
    )
    if not token:
        raise HTTPException(400, "Password reset link is invalid or expired.")
    expires = token.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= datetime.now(timezone.utc):
        raise HTTPException(400, "Password reset link is invalid or expired.")
    user = db.get(User, token.user_id)
    if not user or not user.is_active:
        raise HTTPException(400, "Password reset link is invalid or expired.")
    token.used_at = datetime.now(timezone.utc)
    user.password_hash = hash_password(payload.new_password)
    db.query(UserSession).filter(UserSession.user_id == user.id).delete()
    db.commit()
    return Response(status_code=204)
