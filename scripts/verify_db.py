"""Verify PostgreSQL connectivity for all demo roles (run before backend / LumiX demo)."""

from __future__ import annotations

import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from psycopg import connect, OperationalError

from backend.app.config import get_settings


def _probe(label: str, dsn: str, retries: int = 3) -> bool:
    for attempt in range(1, retries + 1):
        try:
            with connect(dsn, connect_timeout=8) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT current_user, inet_server_port()")
                    row = cur.fetchone()
            print(f"  OK   {label} (user={row[0]}, server_port={row[1]})")
            return True
        except OperationalError as exc:
            msg = str(exc).split("\n")[0]
            print(f"  FAIL {label} attempt {attempt}/{retries}: {msg}")
            time.sleep(1.5 * attempt)
    return False


def evidence_smoke(dsn: str) -> bool:
    """G2/G3: lumix_reader can SELECT new evidence views; quick PII scan."""
    views = [
        "evidence.v_clock",
        "evidence.v_kpi_daily",
        "evidence.v_knowledge_docs",
        "evidence.v_vendor_reliability",
        "evidence.v_employee_directory",
        "evidence.v_data_gaps",
    ]
    ok = True
    with connect(dsn, connect_timeout=8) as conn:
        with conn.cursor() as cur:
            for v in views:
                try:
                    cur.execute(f"SELECT * FROM {v} LIMIT 3")
                    cur.fetchall()
                    print(f"  OK   {v}")
                except Exception as exc:
                    ok = False
                    print(f"  FAIL {v}: {str(exc).splitlines()[0][:120]}")
            cur.execute("SELECT body FROM evidence.v_knowledge_docs LIMIT 20")
            for (body,) in cur.fetchall():
                if "@example.invalid" in (body or ""):
                    print("  FAIL PII in knowledge docs")
                    ok = False
                    break
            else:
                print("  OK   PII scan (knowledge docs)")
    return ok


def main() -> int:
    s = get_settings()
    print(f"Database {s.pgdatabase} @ {s.pghost}:{s.pgport}")

    checks = [
        ("postgres (admin)", s.postgres_admin_dsn()),
        ("store_app", s.store_app_dsn()),
        ("lumix_reader", s.lumix_ro_dsn()),
    ]
    ok = all(_probe(label, dsn) for label, dsn in checks)

    if not ok:
        print(
            "\nHints:\n"
            "  • Ensure PostgreSQL is running on this host/port.\n"
            "  • Run: python scripts/bootstrap_roles.py (with STORE_* passwords in .env)\n"
            "  • Stop stray backends holding connections: stop uvicorn on port 8000, then retry.\n"
            "  • PGPASSWORD in .env is for user postgres only; store_app uses STORE_APP_PASSWORD."
        )
        return 1

    with connect(s.store_app_dsn(), connect_timeout=8) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT store_id FROM stores LIMIT 1")
            store_row = cur.fetchone()
            if not store_row:
                print("  WARN no stores row — run: python -m src.reset_demo --confirm-demo")
                return 0
            store_id = store_row[0]
    with connect(s.lumix_ro_dsn(), connect_timeout=8) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT count(*) FROM evidence.eligible_sop_sections(%s, %s, now()::timestamptz)",
                (store_id, "shift_lead"),
            )
            n = cur.fetchone()[0]
    print(f"  OK   demo data (store_id={store_id})")
    print(f"  OK   LumiX evidence.eligible_sop_sections → {n} sections for shift_lead")
    if "--evidence-smoke" in sys.argv:
        print("G2 evidence smoke (lumix_reader)")
        if not evidence_smoke(s.lumix_ro_dsn()):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())