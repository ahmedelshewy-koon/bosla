# Bosla — Production Operations Guide

This document covers deployment, configuration, observability, and the routine
operational procedures for running Bosla in production. It is the companion to
`PHASE_SECURITY_PRODUCTION_REPORT.md` (which explains *why* each mechanism
exists).

The currently approved operating path is local only. There is no active hosted
deployment blueprint; use the repository's local Docker Compose topology or
explicit local services.

## 1. Architecture & tenancy

Bosla is **single-tenant by design**. There is no `organization_id` / `tenant_id`
column on any table, and none should be added piecemeal. Every user in one
deployment can, subject to their role, see all imported sales data in that
deployment. The intended isolation boundary is the *deployment* itself: one
customer → one database → one Bosla instance.

Security implication: do **not** load two different customers' data into one
Bosla instance expecting row-level separation — there is none. Multi-tenant SaaS
would require a complete tenant-isolation design (tenant column on every table,
tenant scoping in every query/filter/unique-constraint/export/audit, and tenant
propagation through the job system) and is explicitly out of scope until that
design exists.

## 2. Required services

| Service | Purpose | Required in production |
|---|---|---|
| PostgreSQL 16 | System of record | Yes |
| Redis 7 | Distributed rate limiting + job queue | Yes (API refuses to start without it while rate limiting is enabled) |
| API (uvicorn) | FastAPI app | Yes |
| Worker (`python -m app.worker`) | Background import/export jobs | Yes (jobs stay `queued` without it) |
| Frontend (nginx) | Static SPA | Yes |

`docker compose up` brings up all five locally (db, redis, backend, worker,
frontend).

## 3. Required environment variables

See `.env.example` for the full annotated list. The security-critical ones:

| Variable | Notes |
|---|---|
| `SECRET_KEY` | Long random string. Signs access tokens **and** peppers refresh-token hashes. Rotating it logs everyone out (see §7). |
| `DATABASE_URL` | `postgresql+psycopg://…`. A bare `postgresql://` is auto-upgraded to the psycopg driver. |
| `REDIS_URL` | Required in production. Absence → API refuses to start (unless `RATE_LIMIT_ENABLED=false`, not recommended). |
| `ENVIRONMENT=production` | Forces `Secure` refresh cookies, disables `/api/docs`, enables HSTS. |
| `BACKEND_CORS_ORIGINS` | Exact SPA origin(s). Also the CSRF allowlist for cookie endpoints. Never `*` with credentials. |
| `TRUSTED_PROXY_COUNT` | Number of trusted proxies in front of the app (Render = 1). Controls how `X-Forwarded-For` is interpreted for client IP + request-id. |
| `REFRESH_COOKIE_*` | Name/path/domain/samesite/secure. Production forces Secure regardless of `REFRESH_COOKIE_SECURE`. |
| `RATE_LIMIT_*_PER_MINUTE` | Per-endpoint limits (0 disables one). |
| `EXPORT_RETENTION_HOURS`, `JOB_RETENTION_DAYS` | Cleanup windows for job artifacts and rows. |

## 4. Deployment steps

1. Provision PostgreSQL 16 and Redis 7; set `DATABASE_URL` and `REDIS_URL`.
2. Set `ENVIRONMENT=production`, a strong `SECRET_KEY`, and `BACKEND_CORS_ORIGINS`
   to the SPA's exact HTTPS origin.
3. Deploy the API image. Its start command runs `alembic upgrade head`, seeds
   the bootstrap admin + status mappings, then serves uvicorn (2 workers).
4. Deploy the **worker** from the same image with command `python -m app.worker`.
   On startup it reconciles orphaned jobs (see §6) and begins consuming the queue.
5. Deploy the frontend image with `VITE_API_BASE_URL` pointing at the API.
6. Verify: `GET /api/health/ready` returns 200 with `database: ok` and
   `redis: ok`. If either is `unavailable` the endpoint returns 503 — do not
   route traffic until it is green.
7. Change the bootstrap admin password immediately (Users page → Reset password),
   or set `FIRST_ADMIN_PASSWORD` to a generated secret before first boot.

## 5. Observability

- **Structured logs**: every log line is a single JSON object
  (`ts, level, logger, message`, plus `request_id` inside a request). The access
  log emits `method, path, status, duration_ms` per request. Worker logs include
  the job id. **No passwords, tokens, Authorization headers, cookies, or raw
  uploaded rows are ever logged.**
- **Correlation ids**: each request gets an `X-Request-ID` (echoed in the
  response). Behind a trusted proxy (`TRUSTED_PROXY_COUNT > 0`) an inbound
  `X-Request-ID` is honored so traces span the proxy hop.
- **Health endpoints**:
  - `GET /api/health` / `/api/health/live` — liveness (process up).
  - `GET /api/health/ready` — readiness; checks DB + Redis, returns 503 when
    degraded. Use this as the load-balancer health check.
  - `GET /api/health/metrics` — **Prometheus exposition** (`text/plain;
    version=0.0.4`). Scrape it with Prometheus/Grafana Agent/OTel Collector.
- **Auth audit events**: login success/failure, refresh replay, logout, and
  admin user-management actions are written to `audit_logs` and emitted as
  structured log events (ids only, never token material).

### Metrics (Prometheus) — cross-worker aggregation

The metrics are Prometheus counters/histograms/gauges so they are correct across
every worker, not per-process. Exposed families (all prefixed `bosla_`):
`http_requests_total{method,route,status_class}`,
`http_request_duration_seconds{method,route}`,
`rate_limit_rejections_total{scope}`, `login_attempts_total{result}`,
`refresh_replay_total`, `jobs_total{type,status}`, `job_duration_seconds{type}`,
`imports_total{result}` + `import_duration_seconds`, `exports_total{result}` +
`export_duration_seconds`, `worker_failures_total`, `orphans_recovered_total`,
and the `bosla_ready` gauge.

**Label discipline:** labels are strictly low-cardinality and never carry
identifiers — no user id, email, IP, request id, import id, job id, or raw URL.
Route labels are *templates* (`/api/jobs/{public_id}`); unmatched paths collapse
to `unmatched`. `tests/test_metrics.py` enforces this (a scrape must not contain
a concrete id or a forbidden label key).

**Single vs. multi-process:**
- **Unset `PROMETHEUS_MULTIPROC_DIR`** (dev / single worker): the endpoint
  reports the serving process only.
- **Set `PROMETHEUS_MULTIPROC_DIR=<dir>`** (production, `uvicorn --workers N`):
  each worker writes mmap files to `<dir>`; the endpoint aggregates all of them.
  The directory must exist (the app creates it if missing) and **must be empty on
  each boot** — stale files from a prior run corrupt the counters. In Docker, use
  a `tmpfs` mount or clear it in the start command:
  `sh -c "rm -rf /tmp/prom/* && alembic upgrade head && python -m app.cli seed && uvicorn app.main:app --workers 2"`
  with `PROMETHEUS_MULTIPROC_DIR=/tmp/prom`.
- **RQ worker metrics** (`jobs_*`, `imports_*`, `exports_*`, `worker_failures_*`)
  live in the worker process. To surface them on one scrape, mount the *same*
  `PROMETHEUS_MULTIPROC_DIR` as a shared volume on both the API and worker
  containers; otherwise scrape the worker as its own target. On Render, add
  `PROMETHEUS_MULTIPROC_DIR` to both services and point Prometheus at each.

## 6. Worker startup, recovery & idempotency

- The **jobs table is the source of truth**; Redis only transports job ids.
- On worker startup, `reconcile_orphans` runs: jobs stuck in `running` from a
  killed worker are marked `failed` with a retryable `WORKER_RESTART` error and
  their `PROCESSING` imports are reset to `VALIDATED` (persistence is
  transactional, so a killed worker never leaves partial orders). `queued` jobs
  are re-enqueued.
- Job creation is **idempotent**: one active job per (type, import/user, params).
  A duplicate request returns the existing job (`deduplicated: true`).
- Download links reference a **server-generated filename only** (`<uuid>.bin` on
  disk, RFC-5987 `filename*` on the wire) — never a client-supplied path. Users
  can only see/download their own jobs unless they are admins.
- Spreadsheet formula-injection protection is unchanged: all exports flow through
  the same `export_builders`, which sanitize `= + - @` prefixes.

## 7. Routine procedures

### Token / cookie key rotation
Rotating `SECRET_KEY` invalidates all access tokens **and** every stored refresh
session hash (they are HMAC'd with the key). Effect: every user must sign in
again. Procedure: set the new key, restart API + worker. No data migration is
needed; `refresh_sessions` rows simply stop validating and are cleaned up by
`auth_service.cleanup_expired`.

### Operational CLI (`python -m app.cli <command>`)
All commands are idempotent, emit single-line JSON logs to stderr, never print
secrets, and exit non-zero on failure (0 = ok, 1 = failure, 2 = misconfigured)
so a scheduler or health check can alert on them:

| Command | Purpose | Suggested schedule |
|---|---|---|
| `cleanup-sessions [--keep-days N]` | Delete refresh sessions expired/revoked past retention (default 30d). | daily |
| `cleanup-jobs` | Delete expired job rows + their export artifacts (`EXPORT_RETENTION_HOURS` / `JOB_RETENTION_DAYS`). | hourly |
| `reconcile-queue` | Re-enqueue `queued` jobs, fail stale `running` ones. Needs `REDIS_URL`. | on demand / after an incident |
| `check-db` | `SELECT 1` liveness. | monitoring |
| `check-redis` | Redis `PING`. | monitoring |
| `check-migrations` | Exit 0 only if the schema is at the single Alembic head. | deploy gate |
| `check-backup --path P [--max-age-hours H]` | Verify a backup artifact exists, is non-empty and recent. | after backup job |

The **worker already runs `cleanup-sessions` + `cleanup-jobs` + `reconcile-queue`
once on every startup**, so a separate schedule is optional but recommended for
long-running deployments. Temporary upload files: superseded/failed uploads are
removed inline; no separate sweep is required. Do not create external cron jobs
without approval — wire these into your platform's scheduler (Render Cron, k8s
CronJob, systemd timer).

### Backup / restore
- Back up PostgreSQL (the system of record) on your provider's schedule; test a
  restore into a scratch database and run `alembic upgrade head` + the test
  suite against it.
- Redis holds only rate-limit counters (self-expiring) and transient job-queue
  entries — it does **not** need backup; a cold Redis just resets counters and
  the worker re-reconciles queued jobs from the DB on startup.
- Uploaded files and export artifacts live on the mounted volumes
  (`bosla_uploads`, `bosla_exports`); back these up if you need to re-run
  historical imports, otherwise they are reproducible.

## 8. Rollback

- Application rollback: redeploy the previous image tag. No data migration needs
  unwinding for this phase — the only schema additions (`refresh_sessions`,
  `orders.country_code`, `jobs`) are additive and unused by the prior version.
- If you must roll the schema back, `alembic downgrade 0002_product_suggestion_actions`
  drops the three new tables/column; existing sales data is untouched.
- After rolling back the API to a pre-cookie-auth version, existing refresh
  cookies simply stop being used (that version reads tokens from the response
  body); users re-authenticate. Communicate a brief re-login to users.

## 9. Upload parsing — limits & execution policy

Initial upload inspection (`/upload`, `/preview`, `/validate`) runs
**synchronously**; `/confirm` and `/reprocess` run as background jobs above
`JOB_SYNC_ROW_THRESHOLD` (default 5,000 rows). Measurements on this codebase
(openpyxl read-only, 12 columns; see the release report for the full table):

| Workbook | Full parse | Peak heap |
|---|---|---|
| xlsx 10k rows | 5.5 s | 13 MB |
| xlsx 50k rows | 27 s | 63 MB |
| xlsx 100k rows | 51 s | ~127 MB |
| xlsx 200k rows (the cap) | ~110 s | ~250 MB |
| csv 100k rows | 2.0 s | low |

**Findings that shape the policy:**
- xlsx parsing is CPU-bound at ~0.5 ms/row; **CSV is ~25× faster**. Memory is
  modest — wall-time, not RAM, is the limit.
- `MAX_IMPORT_ROWS=200000` implies a ~110 s worst-case xlsx parse, which exceeds
  typical proxy/client timeouts (Render/nginx ~30–60 s).
- The row-cap guard fires only *after* iterating up to `MAX_IMPORT_ROWS` rows, so
  an over-cap 6 MB xlsx still burns ~63 s of CPU before rejection.

**Policy (evidence-based): synchronous for bounded workloads, background above
the threshold.**
- Keep `/preview` and `/validate` synchronous **only for files at or below the
  `JOB_SYNC_ROW_THRESHOLD` (≈5,000 rows): xlsx ≈2–3 s, csv <0.5 s** — safely
  under timeouts and thread-pool pressure. This is the common case (typical sales
  exports are far smaller).
- Larger confirms/reprocesses already run in the RQ worker.
- **Recommended API worker config:** run uvicorn with ≥2 workers; keep the
  default anyio thread-pool (sync endpoints run there, so a slow parse occupies a
  thread, not the event loop). Set the proxy read timeout ≥ the synchronous parse
  budget.
- **User-visible errors:** over-limit files return a bilingual 4xx
  (`IMPORT_TOO_MANY_ROWS/COLUMNS/SHEETS`, `IMPORT_CELL_TOO_LONG`); column/cell
  guards reject in <0.5 s. Oversized uploads are rejected by `MAX_UPLOAD_SIZE_MB`
  before parsing.

**Known follow-ups (tracked, not yet implemented — need integration testing):**
`preview_sheet` currently parses the *entire* sheet before returning 50 rows;
streaming it to read only `header + limit` rows would make preview O(1) in file
size. `/validate` on large files is the remaining synchronous hot spot and is a
candidate to move behind the existing job system.
