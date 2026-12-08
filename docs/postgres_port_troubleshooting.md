# PostgreSQL port troubleshooting (Windows)

## Symptom: `connection timeout expired` in pgAdmin on port **55432**

This is usually **not** a wrong password. A wrong password returns quickly: `password authentication failed`.

### What we found on this machine

| Port | Process | Behaviour |
|------|---------|-----------|
| **5432** | `postgres.exe` (PostgreSQL 18) | Healthy. Login as `postgres` works. Database `store_ops_poc_demo` lives here. |
| **55432** | Orphan listener (not `postgres.exe`) | TCP connects, but **every** login **timeouts**. Stale demo/docker port forward. |

The repo’s **docker-compose** maps `55432 → 5432` for Docker. If Docker is **not** running, something else may still bind **55432** and break connections.

### Fix

1. Point everything at the real server:
   - **pgAdmin:** Host `127.0.0.1`, Port **5432**, user `postgres`, your postgres password (e.g. the one that works in pgAdmin tests).
   - **`.env`:** `PGPORT=5432` (updated in this project after diagnosis).

2. Stop stray API workers before heavy DB work: stop uvicorn on port **8000**.

3. Bootstrap app roles (once per cluster):

   ```powershell
   python scripts/bootstrap_roles.py
   python scripts/verify_db.py
   ```

4. Seed demo data:

   ```powershell
   python -m src.reset_demo --confirm-demo
   ```

5. Optional: free port **55432** (Admin shell)—restart PostgreSQL service only if needed; if 55432 still listens without `postgres.exe`, reboot or find the owning process in Resource Monitor (Network tab).

### Verify

```powershell
python scripts/verify_db.py
```

You want `OK` for `postgres`, `store_app`, and `lumix_reader`.