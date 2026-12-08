"""Print every table's row count, column list, and the evidence views (read-only inspection)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.db import get_conn  # noqa: E402


def main() -> None:
    with get_conn(autocommit=True) as c:
        cur = c.cursor()
        cur.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY 1"
        )
        names = [r[0] for r in cur.fetchall()]
        print(f"{len(names)} public tables\n")
        for n in names:
            cur.execute(f'SELECT count(*) FROM "{n}"')
            count = cur.fetchone()[0]
            cur.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position",
                (n,),
            )
            cols = [r[0] for r in cur.fetchall()]
            print(f"{count:6d}  {n}  ({len(cols)} cols)")
            if "--cols" in sys.argv:
                print("          " + ", ".join(cols))
        cur.execute(
            "SELECT table_name FROM information_schema.views WHERE table_schema='evidence' ORDER BY 1"
        )
        print("\nEVIDENCE VIEWS:", [r[0] for r in cur.fetchall()])


if __name__ == "__main__":
    main()
