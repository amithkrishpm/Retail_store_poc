"""Diagnose Postgres on 55432: TCP vs auth vs server wedged."""

from __future__ import annotations

import socket
import sys
import time

from psycopg import connect
from psycopg.errors import ConnectionTimeout, InvalidPassword


def main() -> int:
    host, port = "127.0.0.1", 55432
    t0 = time.time()
    try:
        s = socket.create_connection((host, port), timeout=3)
        s.close()
        print(f"TCP to {host}:{port}  OK ({time.time() - t0:.2f}s)")
    except OSError as exc:
        print(f"TCP to {host}:{port}  FAIL: {exc}")
        print("  → Nothing listening or firewall blocked (not a password issue).")
        return 1

    user = input("Postgres user to test [postgres]: ").strip() or "postgres"
    password = input("Password (for this test only, not stored): ")

    dsn = (
        f"host={host} port={port} dbname=postgres user={user} "
        f"password={password} connect_timeout=8"
    )
    t0 = time.time()
    try:
        with connect(dsn) as conn:
            conn.execute("SELECT version()")
        print(f"PostgreSQL login  OK ({time.time() - t0:.2f}s)")
        return 0
    except ConnectionTimeout:
        print(f"PostgreSQL login  TIMEOUT ({time.time() - t0:.2f}s)")
        print(
            "\nThis is usually NOT a wrong password.\n"
            "Wrong password → fast error like 'password authentication failed'.\n"
            "Timeout → server cannot start a new session (often max_connections / wedged server / stray app pools).\n"
            "\nTry:\n"
            "  1. Stop uvicorn / Python backends (port 8000).\n"
            "  2. Admin PowerShell: Restart-Service postgresql-x64-18\n"
            "  3. Reconnect pgAdmin, then run: python scripts/verify_db.py"
        )
        return 2
    except InvalidPassword:
        print(f"PostgreSQL login  INVALID PASSWORD ({time.time() - t0:.2f}s)")
        print("  → Fix: use the password set in PostgreSQL (changing .env alone does not change the server password).")
        return 3
    except Exception as exc:
        print(f"PostgreSQL login  {type(exc).__name__}: {exc}")
        return 4


if __name__ == "__main__":
    sys.exit(main())