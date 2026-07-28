# Bosla — Release Checklist

Run through this before promoting a build to production. Each item links to the
mechanism in `docs/PRODUCTION.md`. Do not tick an item you have not actually
verified.

## Status legend

Every gate below carries one of three explicit statuses:

- **✅ VERIFIED LOCALLY** — executed on this dev box (Windows, Python 3.14.4,
  Node 24, SQLite) with the exact command, exit code, and counts recorded in
  `PHASE_PRODUCTION_RELEASE_VALIDATION_REPORT.md §Verified locally`. Re-verified
  2026-07-23.
- **⛔ BLOCKED — REQUIRES POSTGRES 16 / REDIS 7 / DOCKER / CI** — cannot run
  here (no Docker, no `psql`, no `redis-server`, GitHub MCP unauthenticated).
  The exact command to run it later is in `docs/INFRA_VALIDATION_HANDOFF.md`.
- **🌐 REQUIRES DEPLOYED ENVIRONMENT** — only provable against the running,
  deployed stack (browser behaviour, live readiness gating, monitoring).

`[ ]` boxes remain unchecked until the responsible party verifies the item in
the environment its status names.

## Gates (CI / tests)
- ⛔ **BLOCKED** — GitHub Actions **CI green** on the release commit. (`.github/`
  is untracked; CI has never run. → `INFRA_VALIDATION_HANDOFF.md §CI`.)
- ⛔ **BLOCKED** — **PostgreSQL 16** backend job green (parity + full suite).
  The 8 parity tests **skip locally** (`BOSLA_PG_URL` unset). → handoff §Postgres.
- ⛔ **BLOCKED** — **Redis 7** service healthy in the Postgres CI job. → handoff §Redis.
- ✅ **VERIFIED LOCALLY** — Backend suite green (`pytest -q` → **151 passed, 8
  skipped**, exit 0) and Ruff clean (`ruff check app tests` → exit 0).
- ✅ **VERIFIED LOCALLY** — Frontend gates green: ESLint (**0 errors**, 3
  react-refresh warnings), `tsc --noEmit` (exit 0), Vitest (**20 passed**),
  `npm run build` (exit 0, built in ~14.6 s).
- ✅ **VERIFIED LOCALLY** — Alembic has **exactly one head** (`alembic heads` →
  `0005_jobs (head)`) and **no schema drift vs ORM metadata on SQLite**
  (`test_migrations.py::test_no_schema_drift_between_head_and_metadata`).
  ⛔ **BLOCKED** — the same drift check **on Postgres 16** (parity suite).

## Migrations
- ✅ **VERIFIED LOCALLY (SQLite proxy)** — Clean DB → `alembic upgrade head`
  succeeds (`test_upgrade_head_on_empty_database`).
  ⛔ **BLOCKED** — the authoritative run **on PostgreSQL 16**. → handoff §Postgres.
- ✅ **VERIFIED LOCALLY (SQLite proxy)** — Upgrade from a `0001`-era DB with data
  → head succeeds, data retained (`test_upgrade_from_previous_revision_keeps_data`).
  ⛔ **BLOCKED** — same path **on PostgreSQL 16**.
- 🌐 **REQUIRES DEPLOYED ENVIRONMENT** — Re-running the start command when already
  at head is a no-op (needs the container entrypoint against the target DB).
- ⛔ **BLOCKED** — `python -m app.cli check-migrations` exits 0 against the target
  DB. (Command logic covered by `test_cli.py::test_check_migrations_not_at_head`;
  a real target DB is required for the exit-0 case. → handoff §CLI.)

## Data safety
- ⛔ **BLOCKED** — **Backup taken** of production PostgreSQL immediately before
  deploy. → handoff §Backup/restore.
- ⛔ **BLOCKED** — **Restore tested** into a scratch DB (`alembic upgrade head` +
  smoke suite). → handoff §Backup/restore.
- ⛔ **BLOCKED** — **Rollback tested**: previous image runs against the additive
  schema; sales data intact; re-login expected and communicated. → handoff §Rollback.
- ⛔ **BLOCKED** — Schema-downgrade command verified on a **disposable** DB
  (`alembic downgrade 0002_product_suggestion_actions`). → handoff §Rollback.

## Configuration
- 🌐 **REQUIRES DEPLOYED ENVIRONMENT** — `SECRET_KEY` set to a strong, unique
  secret (rotation logs everyone out).
- 🌐 **REQUIRES DEPLOYED ENVIRONMENT** — `DATABASE_URL` and `REDIS_URL` set;
  `ENVIRONMENT=production`.
- 🌐 **REQUIRES DEPLOYED ENVIRONMENT** — `BACKEND_CORS_ORIGINS` = the SPA's exact
  HTTPS origin(s), never `*`.
- 🌐 **REQUIRES DEPLOYED ENVIRONMENT** — `TRUSTED_PROXY_COUNT` matches the real
  proxy chain (e.g. Render = 1).
- 🌐 **REQUIRES DEPLOYED ENVIRONMENT** — `PROMETHEUS_MULTIPROC_DIR` set (+ emptied
  on boot) if aggregating metrics across workers; shared with the worker container
  if job metrics are wanted. (Mechanism ✅ verified locally in a throwaway dir;
  cross-container aggregation needs the deployed topology.)
- 🌐 **REQUIRES DEPLOYED ENVIRONMENT** — **Bootstrap admin password changed** (or
  `FIRST_ADMIN_PASSWORD` was a generated secret before first boot). Never logged.

## Runtime
- ⛔ **BLOCKED** — At least **2 API workers** running (`uvicorn --workers 2`). → handoff §Multi-worker.
- ⛔ **BLOCKED** — **RQ worker** running (`python -m app.worker`); it reconciled
  orphans on start. (`reconcile_orphans` logic covered by `test_jobs.py`;
  live restart-recovery → handoff §Worker restart.)
- 🌐 **REQUIRES DEPLOYED ENVIRONMENT** — `GET /api/health/ready` returns **200**
  with `database: ok`, `redis: ok`; traffic not routed until green.
- 🌐 **REQUIRES DEPLOYED ENVIRONMENT** — `/api/docs`, `/redoc`, and OpenAPI are
  **disabled** (production).
- 🌐 **REQUIRES DEPLOYED ENVIRONMENT** — No access/refresh token in browser
  `localStorage`/`sessionStorage`; refresh cookie is HttpOnly + Secure.

## Observability & operations
- ✅ **VERIFIED LOCALLY** — a `/api/health/metrics` scrape contains **no**
  identifiers or high-cardinality labels (`test_metrics.py` → **5 passed**:
  concrete ids never appear as labels, route label is templated, no forbidden
  label keys, login metric carries no email/IP).
  🌐 **REQUIRES DEPLOYED ENVIRONMENT** — the scrape actually wired to monitoring.
- ✅ **VERIFIED LOCALLY** — cleanup / reconcile / check commands behave correctly
  (`test_cli.py` → **14 passed**). 🌐 **REQUIRES DEPLOYED ENVIRONMENT** — schedule
  actually configured on the platform.
- ⛔ **BLOCKED** — `check-backup` wired to alert after the backup job (needs a real
  backup artifact + scheduler). → handoff §Backup/restore.

## Sign-off
- 🌐 **REQUIRES DEPLOYED ENVIRONMENT** — **Smoke suite passed** against the deployed
  environment (auth, CSRF, distributed rate limit, background jobs,
  duplicate-confirm, analytics/export totals unchanged). → handoff §Release smoke.
- 🌐 **REQUIRES DEPLOYED ENVIRONMENT** — Monitoring/alerting configured (5xx,
  readiness, rate-limit rejections).
- [ ] **Release owner approval** recorded: __________________  date: __________

---

### Repository hygiene (✅ VERIFIED LOCALLY, 2026-07-23)

- ✅ No `.bin` exports, DB files, logs, tokens, cookies, or customer `.xlsx`/`.csv`
  are **tracked** (`git ls-files | grep -iE '\.(bin|db|sqlite|log|xlsx|xls|csv)$'`
  → empty). The 24 real upload `.xlsx`, 2 export `.bin`, `bosla_dev.db`,
  `.uvicorn.log`, `.vite.log` present in the tree are all **git-ignored**
  (`git check-ignore` confirms each).
- ✅ Only `.env.example` is tracked for env; it holds documented dev placeholders
  (`SECRET_KEY=change-me-…`, `FIRST_ADMIN_PASSWORD=Admin@12345`), no real secrets.
- ✅ `.gitignore` covers `*.db`, `*.log`, `.env.*` (keeps `.env.example`),
  `backend/storage/uploads/*`, `backend/storage/exports/*` (keeps `.gitkeep`).
