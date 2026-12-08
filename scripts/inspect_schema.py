"""Print columns (type, nullable, default) and CHECK constraints for chosen tables (read-only)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.db import get_conn  # noqa: E402


def main(tables: list[str]) -> None:
    with get_conn(autocommit=True) as c:
        cur = c.cursor()
        for t in tables:
            print(f"\n=== {t} ===")
            cur.execute(
                "SELECT column_name, data_type, is_nullable, column_default "
                "FROM information_schema.columns WHERE table_schema='public' AND table_name=%s "
                "ORDER BY ordinal_position",
                (t,),
            )
            for name, typ, nullable, default in cur.fetchall():
                req = "" if nullable == "YES" else " NOT NULL"
                dflt = f" DEFAULT {str(default)[:30]}" if default else ""
                print(f"  {name} {typ}{req}{dflt}")
            cur.execute(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                "WHERE conrelid = %s::regclass AND contype IN ('c','u','f')",
                (f"public.{t}",),
            )
            for (d,) in cur.fetchall():
                print("  CONSTRAINT", d[:210])


if __name__ == "__main__":
    main(sys.argv[1:])
