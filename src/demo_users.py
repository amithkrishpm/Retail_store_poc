"""Seed demo login accounts for the 11 store-floor employees (synthetic data only).

* lead      -> roster role store_manager / shift_lead (can approve operational changes)
* associate -> every other role
The shared demo password comes from ``DEMO_USER_PASSWORD`` (default is a documented synthetic value).
"""

from __future__ import annotations

import os

from argon2 import PasswordHasher

from src.db import PgConnection

DEMO_EMPLOYEE_IDS = [f"EMP-04-{i:03d}" for i in range(1, 12)]
DEMO_ADMIN_EMPLOYEES = {"EMP-04-001", "EMP-04-002"}
LEAD_ROLES = {"store_manager", "shift_lead"}
DEFAULT_DEMO_PASSWORD = "g10x-demo-only"

_hasher = PasswordHasher()


def demo_password() -> str:
    return os.environ.get("DEMO_USER_PASSWORD", DEFAULT_DEMO_PASSWORD)


def seed_demo_users(conn: PgConnection, password: str | None = None) -> int:
    pw_hash = _hasher.hash(password or demo_password())
    count = 0
    with conn.cursor() as cur:
        cur.execute(
            "SELECT employee_id, store_id, role FROM roster_employees WHERE employee_id = ANY(%s) ORDER BY 1",
            (DEMO_EMPLOYEE_IDS,),
        )
        for employee_id, store_id, role in cur.fetchall():
            cur.execute(
                """
                INSERT INTO app_users (user_id, employee_id, store_id, password_hash, app_role, is_demo_admin)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (user_id) DO NOTHING
                """,
                (f"USR-{employee_id}", employee_id, store_id, pw_hash,
                 "lead" if role in LEAD_ROLES else "associate", employee_id in DEMO_ADMIN_EMPLOYEES),
            )
            count += 1
    return count
