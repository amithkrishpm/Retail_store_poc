"""Cookie sessions backed by app_sessions."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Request, Response

from backend.app.config import get_settings
from backend.app.database import get_conn
from backend.app.errors import AppError

_hasher = PasswordHasher()
LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCK_MINUTES = 5


def _hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except (VerifyMismatchError, Exception):
        return False


def set_session_cookies(response: Response, session_token: str, csrf_token: str) -> None:
    settings = get_settings()
    max_age = settings.session_absolute_hours * 3600
    secure = False
    response.set_cookie(
        settings.session_cookie_name,
        session_token,
        httponly=True,
        samesite="lax",
        secure=secure,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        settings.csrf_cookie_name,
        csrf_token,
        httponly=False,
        samesite="lax",
        secure=secure,
        max_age=max_age,
        path="/",
    )


def clear_session_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(settings.session_cookie_name, path="/")
    response.delete_cookie(settings.csrf_cookie_name, path="/")


def require_csrf(request: Request) -> None:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    settings = get_settings()
    header = request.headers.get("X-CSRF-Token")
    cookie = request.cookies.get(settings.csrf_cookie_name)
    if not header or not cookie or header != cookie:
        raise AppError(403, "CSRF_FAILED", "Missing or invalid CSRF token.")


def create_session(user_id: str) -> tuple[str, str]:
    """Return (opaque session token, csrf token)."""
    settings = get_settings()
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(16)
    session_id = _hash_session_token(token)
    expires = _utcnow() + timedelta(hours=settings.session_absolute_hours)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO app_sessions (session_id, user_id, csrf_token, expires_at, last_seen_at)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (session_id, user_id, csrf, expires, _utcnow()),
            )
    return token, csrf


def revoke_session(request: Request) -> None:
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        return
    sid = _hash_session_token(token)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE app_sessions SET revoked_at = %s WHERE session_id = %s",
                (_utcnow(), sid),
            )


def lookup_session(request: Request) -> dict[str, Any] | None:
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        return None
    sid = _hash_session_token(token)
    idle = timedelta(minutes=settings.session_idle_minutes)
    now = _utcnow()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT s.session_id, s.user_id, s.csrf_token, s.expires_at, s.last_seen_at, s.revoked_at,
                       u.employee_id, u.app_role, u.is_demo_admin, u.password_hash,
                       u.failed_logins, u.locked_until
                FROM app_sessions s
                JOIN app_users u ON u.user_id = s.user_id
                WHERE s.session_id = %s
                """,
                (sid,),
            )
            row = cur.fetchone()
            if not row or row.get("revoked_at"):
                return None
            if row["expires_at"] and row["expires_at"] < now:
                return None
            if row["last_seen_at"] and row["last_seen_at"] + idle < now:
                return None
            cur.execute(
                "UPDATE app_sessions SET last_seen_at = %s WHERE session_id = %s",
                (now, sid),
            )
    return row


def require_user(request: Request) -> dict[str, Any]:
    row = lookup_session(request)
    if not row:
        raise AppError(401, "UNAUTHENTICATED", "Sign in to continue.")
    return row


def authenticate_login(email: str, password: str) -> dict[str, Any]:
    email = email.strip().lower()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT u.*, e.email, e.display_name, e.role AS roster_role, e.store_id,
                       st.store_name
                FROM app_users u
                JOIN roster_employees e ON e.employee_id = u.employee_id
                JOIN stores st ON st.store_id = u.store_id
                WHERE lower(e.email) = %s AND u.is_active
                """,
                (email,),
            )
            user = cur.fetchone()
            if not user:
                raise AppError(401, "INVALID_CREDENTIALS", "Email or password is incorrect.")
            locked = user.get("locked_until")
            if locked and locked > _utcnow():
                retry = int((locked - _utcnow()).total_seconds())
                raise AppError(
                    423,
                    "ACCOUNT_LOCKED",
                    "Too many attempts.",
                    extra={"retry_after_seconds": retry},
                )
            if not verify_password(user["password_hash"], password):
                fl = int(user.get("failed_logins") or 0) + 1
                locked_until = None
                if fl >= LOGIN_MAX_ATTEMPTS:
                    locked_until = _utcnow() + timedelta(minutes=LOGIN_LOCK_MINUTES)
                    fl = 0
                cur.execute(
                    "UPDATE app_users SET failed_logins = %s, locked_until = %s WHERE user_id = %s",
                    (fl, locked_until, user["user_id"]),
                )
                if locked_until:
                    raise AppError(
                        423,
                        "ACCOUNT_LOCKED",
                        "Too many attempts.",
                        extra={"retry_after_seconds": LOGIN_LOCK_MINUTES * 60},
                    )
                raise AppError(401, "INVALID_CREDENTIALS", "Email or password is incorrect.")
            cur.execute(
                "UPDATE app_users SET failed_logins = 0, locked_until = NULL, last_login_at = %s WHERE user_id = %s",
                (_utcnow(), user["user_id"]),
            )
    return user


def session_view_from_row(row: dict[str, Any]) -> dict[str, Any]:
    role_labels = {
        "store_manager": "Store Manager",
        "shift_lead": "Store Manager",
        "associate": "Associate",
        "specialist": "Specialist",
        "seasonal": "Seasonal Associate",
    }
    return {
        "user_id": row["user_id"],
        "employee_id": row["employee_id"],
        "display_name": row["display_name"],
        "role": row["app_role"],
        "role_label": role_labels.get(row["roster_role"], row["roster_role"]),
        "roster_role": row["roster_role"],
        "store_id": row["store_id"],
        "store_name": row["store_name"],
        "is_demo_admin": row["is_demo_admin"],
        "can_approve_manager_only": row["roster_role"] == "store_manager",
    }