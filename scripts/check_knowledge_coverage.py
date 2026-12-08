"""G1: minimum knowledge-store volumes after reset."""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from backend.app.config import get_settings
from psycopg import connect

MIN = {
    "store_kpi_daily": 25,
    "store_sales_hourly": 100,
    "store_kpi_targets": 6,
    "store_knowledge_docs": 5,
    "store_contacts": 3,
    "zone_travel_costs": 90,
    "hist_shipments": 8,
    "hist_task_log": 20,
    "situations": 1,
}


def main() -> int:
    dsn = get_settings().store_app_dsn()
    print("G1 knowledge coverage")
    with connect(dsn) as conn:
        with conn.cursor() as cur:
            for table, min_rows in MIN.items():
                cur.execute(f"SELECT count(*) FROM {table}")
                n = cur.fetchone()[0]
                if n < min_rows:
                    print(f"  FAIL {table}: {n} < {min_rows}")
                    return 1
                print(f"  OK   {table}: {n}")
    print("G1 passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())