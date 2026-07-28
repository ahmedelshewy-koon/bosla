# Bosla — Infrastructure Validation Handoff

Copy-paste command sequences to validate the gates that **cannot** run on a box
without Docker / PostgreSQL 16 / Redis 7 / CI. Everything here is marked
**BLOCKED** or **REQUIRES DEPLOYED ENVIRONMENT** in
[`RELEASE_CHECKLIST.md`](RELEASE_CHECKLIST.md); the locally-verified gates are in
[`../PHASE_PRODUCTION_RELEASE_VALIDATION_REPORT.md`](../PHASE_PRODUCTION_RELEASE_VALIDATION_REPORT.md).

Run these on a machine that has **Docker Engine + Compose**, or on a host with
`postgresql-client-16` and `redis-server` installed. Values below mirror the
committed `.github/workflows/ci.yml`, `docker-compose.yml`, and `render.yaml`.

Prereqs assumed once at the top:

```bash
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
# A disposable Postgres 16 + Redis 7 (any of §Postgres / §Docker below provides them).
```

---

## §Postgres — PostgreSQL 16 parity + migration chain + drift

Start a throwaway PG 16, then run the parity suite and the migration/drift checks
exactly as CI does.

```bash
# 1. Disposable PostgreSQL 16
docker run -d --name bosla_pg16 \
  -e POSTGRES_USER=bosla -e POSTGRES_PASSWORD=bosla_password -e POSTGRES_DB=bosla_test \
  -p 5432:5432 postgres:16
until docker exec bosla_pg16 pg_isready -U bosla -d bosla_test; do sleep 1; done

# 2. Point the app at it
export DATABASE_URL="postgresql+psycopg://bosla:bosla_password@localhost:5432/bosla_test"
export BOSLA_PG_URL="$DATABASE_URL"

cd backend
python -m pip install -r requirements.txt

# 3. Fresh migrate to head (expect: no error, ends at 0005_jobs)
python -m alembic upgrade head

# 4. Schema-drift check on Postgres (expect: "no schema drift")
python - <<'PY'
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine
from app.core.config import settings
from app.database.session import Base
import app.models  # noqa
eng = create_engine(settings.DATABASE_URL)
with eng.connect() as conn:
    mc = MigrationContext.configure(conn, opts={"target_metadata": Base.metadata})
    diffs = compare_metadata(mc, Base.metadata)
assert diffs == [], f"schema drift: {diffs}"
print("no schema drift")
PY

# 5. Parity suite — the 8 tests that SKIP locally (expect: 8 passed)
python -m pytest tests/test_postgres_parity.py -q

# 6. Full suite against real Postgres (expect: 159 passed, 0 skipped)
python -m pytest -q

# 7. check-migrations exit 0 against a DB at head (expect: exit 0)
python -m app.cli check-migrations; echo "exit=$?"

# teardown
docker rm -f bosla_pg16
```

---

## §Redis — Redis 7 live rate-limit + fail-closed

```bash
docker run -d --name bosla_redis7 -p 6379:6379 redis:7
until docker exec bosla_redis7 redis-cli ping | grep -q PONG; do sleep 1; done
export REDIS_URL="redis://localhost:6379/0"

cd backend
# CLI reachability (expect: exit 0)
python -m app.cli check-redis; echo "exit=$?"

# Rate-limit suite against REAL redis (not fakeredis) — expect: 7 passed
python -m pytest tests/test_rate_limit.py -q

# Fail-closed behaviour: with rate limiting on and Redis DOWN, production must 503.
export ENVIRONMENT=production RATE_LIMIT_FAIL_OPEN=false
docker stop bosla_redis7
# Start the API and confirm auth endpoints return 503 (fail closed), not 200:
#   uvicorn app.main:app --port 8000  &  then  curl -i -X POST localhost:8000/api/auth/login ...
docker rm -f bosla_redis7
```

---

## §Docker — full production-like topology

```bash
cd <repo-root>
cp .env.example .env
# Edit .env: set a strong SECRET_KEY, ENVIRONMENT=production, real CORS origins.

docker compose up -d --build          # db(pg16) + redis7 + backend(2 workers) + worker + frontend(nginx)
docker compose ps                     # all services healthy
docker compose logs backend | tail    # entrypoint runs `alembic upgrade head`, then uvicorn --workers 2
docker compose logs worker | tail     # "startup reconcile: recovered=… cleaned_jobs=… cleaned_sessions=…"

# Readiness (expect: 200 with database: ok, redis: ok)
curl -i http://localhost:8000/api/health/ready

# Docs disabled in production (expect: 404)
curl -i http://localhost:8000/api/docs

docker compose down                   # (keep volumes) — or `down -v` to wipe
```

---

## §CI — GitHub Actions (Postgres 16 + Redis 7 job)

`.github/` is currently **untracked** — CI has never run. To make it authoritative:

```bash
cd <repo-root>
git add .github/ && git commit -m "ci: add GitHub Actions (sqlite + postgres16/redis7 + frontend)"
git push
gh run watch                          # or: gh run list --branch main
# Gate = job `backend-postgres` GREEN (postgres:16 + redis:7, parity + full suite + drift).
```

CI pins **Python 3.12** (local runs used 3.14.4) — CI is authoritative for the
Postgres path.

---

## §Multi-worker — cross-process Prometheus metrics

```bash
# With ≥2 uvicorn workers (e.g. via docker compose backend, or manually):
export PROMETHEUS_MULTIPROC_DIR=/tmp/bosla_metrics && mkdir -p "$PROMETHEUS_MULTIPROC_DIR"
# (empty the dir on boot; share the SAME dir/volume with the worker container for job metrics)
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2

# Drive a few requests across workers, then scrape once:
curl -s http://localhost:8000/api/health/metrics | grep bosla_http_requests_total
# Expect: counters AGGREGATED across worker PIDs (multiprocess collector), not per-process.
```

---

## §Worker restart — kill-mid-job re-enqueue

```bash
# Needs live Redis + RQ worker (docker compose worker, or `python -m app.worker`).
# 1. Enqueue a long import/confirm job via the API.
# 2. Kill the worker mid-job:
docker compose kill worker            # or kill the `python -m app.worker` PID
# 3. Restart it:
docker compose up -d worker
docker compose logs worker | tail     # startup reconcile re-enqueues `queued` and fails-then-retries stale `running`
# Expect: no partial orders persisted; job resumes/re-enqueues; import returns to VALIDATED.
```

---

## §Backup/restore — pg_dump → scratch DB → upgrade → smoke

```bash
# Against the (disposable) production-like Postgres:
export PGURL="postgresql://bosla:bosla_password@localhost:5432/bosla_test"

# 1. Backup
pg_dump "$PGURL" -Fc -f /tmp/bosla_backup.dump
ls -l /tmp/bosla_backup.dump          # non-empty, recent

# 2. check-backup alerting hook (expect: exit 0 for a fresh, non-empty artifact)
cd backend
python -m app.cli check-backup --path /tmp/bosla_backup.dump --max-age-hours 24; echo "exit=$?"

# 3. Restore into a SCRATCH DB
createdb -h localhost -U bosla bosla_restore
pg_restore -d "postgresql://bosla:bosla_password@localhost:5432/bosla_restore" /tmp/bosla_backup.dump

# 4. Confirm it reaches head + row-count parity
export DATABASE_URL="postgresql+psycopg://bosla:bosla_password@localhost:5432/bosla_restore"
python -m alembic upgrade head
python -m pytest -q                   # smoke
# Compare SELECT COUNT(*) on orders/users between source and restore.
dropdb -h localhost -U bosla bosla_restore
```

---

## §Rollback — schema downgrade on a DISPOSABLE db (never prod)

The only schema additions since `0002` are additive (`refresh_sessions`,
`orders.country_code`, `jobs`). Prove the previous image runs against the additive
schema, then that the downgrade drops exactly those objects.

```bash
# On a disposable DB already at head:
export DATABASE_URL="postgresql+psycopg://bosla:bosla_password@localhost:5432/bosla_test"
cd backend
python -m alembic downgrade 0002_product_suggestion_actions
# Expect: refresh_sessions, jobs tables and orders.country_code column dropped; sales data intact.
python -m alembic upgrade head        # restore
```

⚠️ **Never** run `alembic downgrade` against production data.

---

## §Release smoke — against the DEPLOYED environment

Run after deploy, against the real HTTPS origin behind nginx. Confirm each:

- **Auth + CSRF:** login sets an HttpOnly+Secure refresh cookie; no access/refresh
  token in `localStorage`/`sessionStorage`; refresh cookie invisible to
  `document.cookie`; a cross-Origin request is rejected.
- **Distributed rate limit:** exceed the limit across *both* API workers; the 429
  budget is shared (Redis-backed), `Retry-After` present.
- **Background jobs:** upload > `JOB_SYNC_ROW_THRESHOLD` rows → job runs on the
  worker; status transitions; artifact downloadable.
- **Duplicate-confirm:** fire two concurrent confirms of the same import → exactly
  one wins (advisory lock).
- **Analytics/export totals unchanged** vs a known baseline.
- **Readiness gating:** `GET /api/health/ready` is 200 before traffic; `/api/docs`
  and `/redoc` return 404 in production.
- **Metrics:** a `/api/health/metrics` scrape reaches monitoring and contains no
  identifiers/high-cardinality labels; alerts fire on 5xx / readiness /
  rate-limit rejections.
- **Bootstrap admin password** was rotated (or `FIRST_ADMIN_PASSWORD` was a
  generated secret) before first boot.
```
