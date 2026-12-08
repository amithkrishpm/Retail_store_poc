import psycopg
from src.db import get_admin_db_config

cfg = get_admin_db_config()
with psycopg.connect(**cfg) as c:
    with c.cursor() as cur:
        cur.execute(
            "SELECT datname FROM pg_database WHERE datistemplate = false ORDER BY 1"
        )
        print("databases:", [r[0] for r in cur.fetchall()])
        cur.execute(
            """
            SELECT table_schema, count(*)
            FROM information_schema.tables
            WHERE table_catalog = current_database()
              AND table_type = 'BASE TABLE'
              AND table_schema NOT IN ('pg_catalog', 'information_schema')
            GROUP BY 1 ORDER BY 1
            """
        )
        print("base_tables_by_schema:", cur.fetchall())
        cur.execute(
            """
            SELECT count(*) FROM information_schema.tables
            WHERE table_catalog = current_database()
              AND table_type = 'BASE TABLE'
              AND table_schema NOT IN ('pg_catalog', 'information_schema')
            """
        )
        print("base_tables_total:", cur.fetchone()[0])
        cur.execute(
            """
            SELECT table_schema, count(*)
            FROM information_schema.views
            WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
            GROUP BY 1 ORDER BY 1
            """
        )
        print("views_by_schema:", cur.fetchall())
        cur.execute("SELECT current_database()")
        print("connected_db:", cur.fetchone()[0])