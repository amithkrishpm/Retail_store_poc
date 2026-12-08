"""Enable LOGIN and set passwords for the application roles from the environment (never from SQL files).

    python scripts/bootstrap_roles.py

Roles themselves and their privileges are created by migrations 002/007; this only sets credentials.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from psycopg import sql  # noqa: E402

from src.db import get_admin_conn  # noqa: E402

ROLES = {
    "store_app": "STORE_APP_PASSWORD",
    "store_ingest": "STORE_INGEST_PASSWORD",
    "lumix_reader": "LUMIX_RO_PASSWORD",
}


def main() -> None:
    with get_admin_conn(autocommit=True) as conn:
        for role, env_name in ROLES.items():
            password = os.environ.get(env_name)
            if not password:
                print(f"skip {role}: {env_name} not set")
                continue
            conn.execute(
                sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(role), sql.Literal(password))
            )
            print(f"ok   {role}: LOGIN enabled, password set from {env_name}")


if __name__ == "__main__":
    main()
