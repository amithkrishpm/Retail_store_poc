"""Dry-run a SQL file inside a transaction and ALWAYS roll back (validates DDL, changes nothing).

    python scripts/dryrun_sql.py docs/lumix_plan/008_knowledge_store.draft.sql

After executing the file it SELECTs 1 row from every new evidence view and every new table to prove
they compile and run, then prints the grant check for lumix_reader, then rolls back.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.db import get_conn  # noqa: E402


def main(path: str) -> int:
    sql = Path(path).read_text(encoding="utf-8")
    views = re.findall(r"CREATE VIEW (evidence\.\w+)", sql)
    tables = re.findall(r"CREATE TABLE (\w+)", sql)
    ok = True
    with get_conn() as conn:
        try:
            cur = conn.cursor()
            cur.execute(sql)
            print(f"DDL applied in transaction: {len(tables)} tables, {len(views)} views")
            for t in tables:
                cur.execute(f"SELECT count(*) FROM {t}")
                print(f"  table {t:28s} rows={cur.fetchone()[0]}")
            for v in views:
                try:
                    cur.execute("SAVEPOINT sp")
                    cur.execute(f"SELECT * FROM {v} LIMIT 1")
                    cur.fetchall()
                    cur.execute(f"SELECT count(*) FROM {v}")
                    n = cur.fetchone()[0]
                    print(f"  view  {v:36s} OK rows={n}")
                    cur.execute("RELEASE SAVEPOINT sp")
                except Exception as exc:  # noqa: BLE001
                    ok = False
                    print(f"  view  {v:36s} FAIL {str(exc).splitlines()[0][:140]}")
                    cur.execute("ROLLBACK TO SAVEPOINT sp")
            # default privileges must give lumix_reader SELECT on the new evidence views
            cur.execute(
                "SELECT count(*) FROM information_schema.role_table_grants "
                "WHERE grantee='lumix_reader' AND table_schema='evidence' AND privilege_type='SELECT'"
            )
            print("  lumix_reader SELECT grants visible on evidence.*:", cur.fetchone()[0])
        except Exception as exc:  # noqa: BLE001
            ok = False
            print("FAILED:", str(exc)[:600])
        finally:
            conn.rollback()
            print("ROLLED BACK - database unchanged")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
