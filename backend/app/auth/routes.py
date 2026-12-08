from __future__ import annotations

import secrets

from fastapi import APIRouter, Request, Response

from backend.app.auth.session import (
    authenticate_login,
    clear_session_cookies,
    create_session,
    lookup_session,
    require_csrf,
    require_user,
    session_view_from_row,
    set_session_cookies,
)
from backend.app.config import get_settings
from backend.app.database import get_conn
from backend.app.errors import AppError
from backend.app.runtime import store as runtime_store
from backend.app.runtime.views import session_view

router = APIRouter(prefix="/auth", tags=["auth"])

# Store manager + shift lead with presenter console (demo_admin); associates for the floor window.
DEMO_ACCOUNT_IDS = {"EMP-04-001", "EMP-04-005", "EMP-04-006"}


@router.get("/config")
def auth_config(response: Response) -> dict:
    settings = get_settings()
    if not response.headers.get("set-cookie"):
        csrf = secrets.token_urlsafe(16)
        response.set_cookie(
            settings.csrf_cookie_name,
            csrf,
            httponly=False,
            samesite="lax",
            path="/",
        )
    state = runtime_store.load()
    accounts = []
    for u in state.snapshot["users"]:
        if u["employee_id"] not in DEMO_ACCOUNT_IDS:
            continue
        emp = next(e for e in state.snapshot["employees"] if e["employee_id"] == u["employee_id"])
        sv = session_view(state, u["employee_id"])
        accounts.append(
            {
                "email": emp["email"],
                "display_name": sv["display_name"],
                "role_label": sv["role_label"],
                "role": sv["role"],
            }
        )
    return {
        "demo_mode": settings.demo_mode,
        "demo_accounts": accounts,
        "demo_password": state.scenarios.get("demo_password", settings.demo_user_password),
    }


@router.post("/login")
def login(response: Response, body: dict) -> dict:
    email = body.get("email") or ""
    password = body.get("password") or ""
    user = authenticate_login(email, password)
    token, csrf = create_session(user["user_id"])
    set_session_cookies(response, token, csrf)

    def fn(s, _emit):
        u = next(x for x in s.snapshot["users"] if x["employee_id"] == user["employee_id"])
        if u["app_role"] == "lead":
            s.flags["lead_login"] = True
        else:
            s.flags["associate_login"] = True
        return session_view(s, user["employee_id"])

    return {"session": runtime_store.transact(fn)}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response) -> None:
    require_csrf(request)
    from backend.app.auth.session import revoke_session

    revoke_session(request)
    clear_session_cookies(response)


@router.get("/me")
def me(request: Request) -> dict:
    row = require_user(request)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT u.user_id, u.employee_id, u.app_role, u.is_demo_admin, e.display_name,
                       e.role AS roster_role, e.store_id, st.store_name
                FROM app_users u
                JOIN roster_employees e ON e.employee_id = u.employee_id
                JOIN stores st ON st.store_id = u.store_id
                WHERE u.user_id = %s
                """,
                (row["user_id"],),
            )
            full = cur.fetchone()
    if not full:
        raise AppError(401, "UNAUTHENTICATED", "Sign in to continue.")
    state = runtime_store.load()
    return session_view(state, full["employee_id"])