import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, Request, Response
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User, UserSession

password_hash = PasswordHash.recommended()
SESSION_COOKIE = "dreamer_session"
CSRF_COOKIE = "dreamer_csrf"
SESSION_HEADER = "X-CSRF-Token"


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        return password_hash.verify(password, stored_hash)
    except (ValueError, TypeError):
        return False


def issue_session(
    response: Response,
    user: User,
    db: Session,
    *,
    remember_me: bool = True,
) -> str:
    raw_token = secrets.token_urlsafe(48)
    csrf_token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(days=settings.session_days)
    db.add(UserSession(
        user_id=user.id,
        token_digest=_digest(raw_token),
        csrf_digest=_digest(csrf_token),
        expires_at=expires,
    ))
    db.commit()
    _set_cookie(
        response, SESSION_COOKIE, raw_token, httponly=True,
        expires=expires if remember_me else None,
    )
    _set_cookie(
        response, CSRF_COOKIE, csrf_token, httponly=False,
        expires=expires if remember_me else None,
    )
    response.headers[SESSION_HEADER] = csrf_token
    return csrf_token


def _set_cookie(
    response: Response,
    name: str,
    value: str,
    *,
    httponly: bool,
    expires: datetime | None,
) -> None:
    options = {
        "httponly": httponly,
        "secure": settings.auth_cookie_secure,
        "samesite": settings.auth_cookie_samesite,
        "path": "/",
    }
    if expires is not None:
        options["max_age"] = max(
            0, int((expires - datetime.now(timezone.utc)).total_seconds())
        )
        options["expires"] = expires
    response.set_cookie(name, value, **options)


def clear_session(response: Response) -> None:
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        response.delete_cookie(
            name,
            path="/",
            secure=settings.auth_cookie_secure,
            httponly=name == SESSION_COOKIE,
            samesite=settings.auth_cookie_samesite,
        )


def get_session_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    session_token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
    csrf_cookie: Annotated[str | None, Cookie(alias=CSRF_COOKIE)] = None,
    csrf_header: Annotated[str | None, Header(alias=SESSION_HEADER)] = None,
) -> User:
    if not session_token:
        raise HTTPException(401, "Please sign in to continue.")
    session_row = db.scalar(
        select(UserSession).where(UserSession.token_digest == _digest(session_token))
    )
    now = datetime.now(timezone.utc)
    if not session_row:
        raise HTTPException(401, "Session expired. Please sign in again.")
    expires = session_row.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= now:
        db.delete(session_row)
        db.commit()
        raise HTTPException(401, "Session expired. Please sign in again.")

    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
            raise HTTPException(403, "CSRF token is missing or invalid.")
        if not hmac.compare_digest(_digest(csrf_cookie), session_row.csrf_digest):
            raise HTTPException(403, "CSRF token is missing or invalid.")

    user = db.get(User, session_row.user_id)
    if not user or not user.is_active:
        raise HTTPException(401, "Account is unavailable.")
    return user


CurrentUser = Annotated[User, Depends(get_session_user)]
