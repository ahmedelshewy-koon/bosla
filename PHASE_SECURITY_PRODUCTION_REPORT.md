# Bosla — Security & Production Hardening Phase Report

**Date:** 2026-07-23
**Scope:** Tracks A–I (auth/session security, distributed rate limiting,
PostgreSQL CI parity, frontend quality gates, background jobs, country SQL
push-down, admin user management, duplicate-import concurrency, observability).

---

## 1. Executive summary

All nine tracks are implemented end-to-end (backend, frontend, migrations,
infrastructure, tests) and verified. Authentication moved off browser storage
to an in-memory access token plus an HttpOnly, rotated, replay-detecting refresh
cookie. Rate limiting is now Redis-backed and shared across workers with a
fail-closed production default. Heavy imports/exports run as recoverable
background jobs. Country filtering executes entirely in SQL against a new
indexed column. Admins get a full user-management surface with server-enforced
safety rails. The duplicate-confirm race is closed with an atomic claim plus a
PostgreSQL advisory lock. A PostgreSQL 16 CI job and a repaired ESLint 9 + Vitest
setup guard against regressions.

**Test results:** backend **132 passed** (SQLite) + **8 passed** (PostgreSQL
parity, run against a real PostgreSQL 18 instance locally; CI pins PostgreSQL
16); frontend **20 passed** (Vitest), ESLint 0 errors, `tsc` clean, production
build succeeds. Ruff clean. Live browser verification passed for login,
storage-free tokens, HttpOnly cookie, reload-based session restoration, CSRF
rejection, lifecycle regression, admin users, background export job completion,
English/RTL toggle, and logout — and caught one real bug (fixed).

---

## 2. Repository state before implementation

Verified against the actual code, not the prior report:

- **Auth**: `auth.ts` persisted both access and refresh tokens via Zustand
  `persist` → `localStorage` key `bosla-auth`. Backend `/auth/refresh` was
  stateless: it decoded a JWT refresh token from the request body and minted new
  tokens with no rotation, no revocation, no session store.
- **Rate limiting**: a single in-memory middleware in `main.py` covering only
  `POST /imports/upload`, keyed by raw client host, reset on restart, not shared
  across workers.
- **Country filtering**: `analytics_service._keys_for_country` resolved matching
  customer keys in Python (phone-prefix mapping) then constrained
  `Order.customer_key.in_(keys)` — an unbounded round-trip into the app.
- **User management**: no `users` endpoints existed despite an Admin role.
- **Duplicate confirm**: `confirm_import` did a pre-insert existence check with
  no lock — two concurrent confirms could both pass it.
- **Jobs**: `app/tasks/` did not exist; confirm/reprocess/export ran inline in
  the request.
- **CI / lint**: no `.github/` workflows; `npm run lint` failed because ESLint
  was not installed; no PostgreSQL test job; only 71→132 backend tests on SQLite.

## 3. Confirmed problems found in the real code

1. **Tokens in `localStorage`** (confirmed) — any XSS could exfiltrate a
   long-lived refresh token. *(Track A)*
2. **No refresh rotation/revocation** (confirmed) — a stolen refresh token was
   valid until natural expiry, everywhere, forever. *(Track A)*
3. **Upload-only, non-distributed rate limiter** (confirmed) — login, refresh,
   export, and expensive lifecycle queries were unthrottled; the limiter reset on
   restart and didn't span workers. *(Track B)*
4. **Login user-enumeration** (confirmed) — the old login returned a distinct
   "Account is inactive" message, revealing account existence. *(Track A, fixed)*
5. **Python-side country filtering** (confirmed) — did not scale and complicated
   pagination/count consistency. *(Track F)*
6. **Duplicate-confirm race** (confirmed) — existence-check-then-insert with no
   lock. *(Track H)*
7. **Interactive `/api/docs` and permissive error/log surface** — docs were
   always on; no security headers. *(Track A3, I)*

No lifecycle KPI/definition bugs were found; those calculations are unchanged
(export/API parity re-verified — §14, acceptance 25).

## 4. Files and migrations changed

**New migrations** (single head, chain `0001→0005`):
- `0003_refresh_sessions.py` — hashed, rotated refresh sessions.
- `0004_order_country.py` — `orders.country_code` + index + phone-derived backfill.
- `0005_jobs.py` — background job state table.

**New backend modules:** `services/auth_service.py`,
`core/request_security.py`, `core/rate_limit.py`, `core/queue.py`,
`services/job_service.py`, `worker.py`, `services/export_builders.py`,
`core/logging_config.py`, `core/metrics.py`, `api/routes/jobs.py`,
`api/routes/users.py`, `schemas/users.py`, `models/refresh_session.py`,
`models/job.py`.

**Changed backend:** `api/routes/auth.py` (cookie flow),
`services/import_service.py` (concurrency guard),
`services/analytics_service.py` (country SQL), `models/order.py`,
`core/config.py`, `core/exceptions.py` (429/503 + headers), `main.py`
(headers, request-id, health/ready/metrics), `api/routes/exports.py`
(delegates to builders), `api/routes/imports.py`, `api/routes/customers.py`
(rate limits), `requirements.txt`.

**New/changed frontend:** `stores/auth.ts` (memory-only), `api/client.ts`
(withCredentials + refresh coordinator), `api/endpoints.ts` (cookie auth,
`usersApi`, `jobsApi`), `routes/RequireAuth.tsx`, `routes/RequireRole.tsx`,
`pages/UsersPage.tsx`, `components/common/Modal.tsx`,
`components/common/JobsTray.tsx`, `stores/jobs.ts`, `layouts/Sidebar.tsx`,
`layouts/AppLayout.tsx`, `App.tsx`, `main.tsx`, `pages/LoginPage.tsx`,
`components/customers/LifecycleSection.tsx`, `eslint.config.js`, locale files.

**Infra:** `.github/workflows/ci.yml`, `docker-compose.yml` (redis + worker),
`render.yaml` (redis + worker + readiness), `.env.example`, `docs/PRODUCTION.md`.

**New tests:** `test_auth_sessions.py`, `test_rate_limit.py`, `test_jobs.py`,
`test_confirm_concurrency.py`, `test_users_admin.py`, `test_country_sql.py`,
`test_migrations.py`, `test_postgres_parity.py`; frontend `auth.store.test.ts`,
`client.refresh.test.ts`, `require-role.test.tsx`, `i18n.test.ts`.

## 5. Authentication and cookie design

- **Access token**: short-lived JWT, returned in the login/refresh response body,
  held only in the Zustand store (memory). Sent as `Authorization: Bearer`.
- **Refresh token**: an opaque 384-bit random value delivered only in an
  HttpOnly cookie. The DB stores an **HMAC-SHA256 hash** (peppered with
  `SECRET_KEY`) — never the raw value.
- **Cookie flags** (env-driven, verified live via `Set-Cookie`):
  `HttpOnly; Path=/api/auth; SameSite=lax; Max-Age=2592000`. `Secure` is forced
  on in production regardless of config (`settings.refresh_cookie_secure`); dev
  omits it for plain-HTTP localhost.
- **Session restore**: on boot the SPA starts in `status: 'restoring'` and calls
  `/api/auth/refresh`; `RequireAuth` shows a skeleton until it resolves, so a
  reload never flashes the login page before the cookie is tried.

## 6. Refresh rotation and replay-detection design

- Every successful refresh **revokes the presented session** and issues a
  replacement in the same **family** (`replaced_by_id` links the chain).
- Presenting an already-revoked token = **replay** → the entire family is
  revoked and the caller is rejected. So a stolen-then-rotated token poisons the
  attacker *and* the victim's chain, surfacing the compromise.
- Expired tokens, or tokens for a now-inactive user, are rejected and the family
  revoked. `revoke_all_for_user` is invoked on password reset, role change, and
  deactivation. `cleanup_expired` prunes old rows.
- Only ids and context are audited — never token material.

Covered by `test_auth_sessions.py` (rotation, replay-revokes-family, logout,
inactive-user, hash-only storage, generic login error, CSRF).

## 7. Rate-limit design and configured limits

- **Backend**: Redis fixed-window counters (`INCR` + `EXPIRE`), atomic per key,
  shared across all workers/instances, self-expiring (TTL = 2× window). Keyed
  `rl:<scope>:<subject>:<window-index>`.
- **Key strategy**: login is limited by IP **and** by a **hashed** identifier
  (HMAC of the normalized email — plain emails never enter a Redis key);
  authenticated endpoints by `user_id:ip`. Client IP respects
  `TRUSTED_PROXY_COUNT` (never blindly trusts `X-Forwarded-For`).
- **Response**: bilingual `429` envelope with `Retry-After` (seconds to window
  reset).
- **Redis down**: `RATE_LIMIT_FAIL_OPEN=false` (default) → bilingual `503`
  (fail closed). Production with rate limiting on and **no `REDIS_URL` refuses to
  start** — no silent ineffective in-memory fallback.

Configured per-minute defaults: login 10, refresh 30, upload 10,
confirm/reprocess 6, export 12, heavy lifecycle query 60, admin actions 20.
Covered by `test_rate_limit.py` (429+Retry-After, two-worker sharing on one
FakeServer, hashed keys, fail-closed/open, key expiry, prod-requires-Redis).

## 8. Background-job architecture

- **Choice: RQ on Redis** — the smallest dependable option, because the
  processing services are already synchronous functions RQ can run unchanged in a
  separate worker, and Redis is already required for rate limiting. Documented in
  `core/queue.py`.
- **DB is the source of truth**: the `jobs` table holds status/progress/error/
  output metadata; Redis only carries job ids. Jobs survive API/worker restarts.
- **Lifecycle**: `queued → running → completed | failed | cancelled`, with
  timestamps, attempts, a safe bilingual error, and output-file metadata.
- **APIs**: create (confirm/reprocess/export), poll status, cancel (queued only),
  retry (failed only), download. Ownership enforced — non-admins see/download
  only their own jobs; downloads reference a server-generated `<uuid>.bin` +
  RFC-5987 `filename*`, never a client path. Formula-injection protection is
  preserved (all exports flow through `export_builders`).
- **Recovery**: `reconcile_orphans` on worker start fails stale `running` jobs
  (retryable) and resets their `PROCESSING` imports to `VALIDATED`; re-enqueues
  `queued` jobs. Cleanup removes expired rows + artifacts.
- **Small-workload path**: the synchronous export/confirm routes remain for
  small/filtered workloads (documented in `PRODUCTION.md`).
- **Frontend**: `JobsTray` shows queued/running/completed/failed with progress,
  download, and retry; `stores/jobs.ts` polls and persists **only job ids** to
  `localStorage` so a reload restores in-flight work (no tokens/PII).

Covered by `test_jobs.py` (idempotency, completion+artifact, safe-error+cleanup,
ownership, cancel/retry rules, restart recovery, cleanup, RQ+fakeredis).

## 9. PostgreSQL and CI changes

- `.github/workflows/ci.yml` has three jobs: **backend-sqlite** (ruff, single-head
  check, fast SQLite suite), **backend-postgres** (PostgreSQL 16 + Redis 7
  services: fresh migrate, schema-drift check, `test_postgres_parity.py`, then
  the full suite against Postgres), and **frontend** (lint, typecheck, Vitest,
  build). CI fails on broken migrations, multiple heads, schema drift, or PG
  test failures.
- `test_postgres_parity.py` (gated on `BOSLA_PG_URL`) proves on real Postgres:
  fresh migrate to head, upgrade-from-0001 with retained data, no schema drift,
  single head, JSONB round-trip, `date_trunc` monthly grouping, lifecycle
  summary correctness, country filter, and **advisory-lock duplicate-confirm
  concurrency**. Run locally against PostgreSQL 18 → 8 passed.
- SQLite remains for fast local feedback but is explicitly not treated as proof
  of Postgres compatibility.

## 10. Frontend testing and lint changes

- **ESLint 9 flat config** (`eslint.config.js`): `@eslint/js` +
  `typescript-eslint` + `react-hooks` + `react-refresh`, browser/test globals,
  `dist`/config files ignored. Real violations fixed (removed dead code:
  `filterByCountry`, `StatusBadge`, `formatPercent`, `CLICKABLE_SEGMENTS`).
  One narrowly-justified, documented per-file exception disables `no-explicit-any`
  in `Charts.tsx` (the Recharts wrapper boundary). `npm run lint` → 0 errors.
- **Scripts**: added `typecheck`; `lint`, `test`, `build` all pass.
- **Vitest + RTL** (20 tests): auth store (login ok/fail, restore, refresh,
  logout, **no tokens in any browser storage**), refresh coordinator
  (**one refresh for N concurrent 401s**, no-loop on failure, never refreshes
  auth endpoints), `RequireRole` (admin renders / non-admin redirects),
  i18n+RTL (ar/en strings, `dir` flip, key coverage), plus existing utils.

## 11. Country SQL push-down evidence

`orders.country_code` is derived at import/reprocess from the buyer's phone
(`country_from_phone`, same semantics as the old Python path) and backfilled by
`0004`. `apply_order_filters` now uses `Order.country_code == f.country_code`;
`countries()` aggregates with `GROUP BY country_code` in SQL. `EXPLAIN` on
PostgreSQL:

```
Aggregate  (cost=8.15..8.16 rows=1 width=8)
  ->  Index Scan using ix_orders_country_code on orders
        Index Cond: ((country_code)::text = 'SA'::text)
        Filter: (deleted_at IS NULL)
```

A pure index scan — no Python-side row loading. `test_country_sql.py` includes a
parity test against the old Python logic and a query-count regression test that
fails if the app ever reverts to full-table Python filtering. (Acceptance 21.)

## 12. User-management permissions

Admin-only endpoints (`require_admin`): paginated/searchable list; create
(email normalized + case-insensitive-unique, backend password policy); update
name/email/role/active; reset password; revoke one/all sessions; safe session
metadata. Never returns `password_hash` or token hashes. Safety rails
(server-enforced, not UI-only): an admin cannot deactivate their own account;
the last active admin cannot be deactivated or demoted; role/password/active
changes revoke the target's sessions; login never reveals whether an email
exists. Frontend `UsersPage` (admin-only route + nav via `RequireRole`) provides
search/filter/create/edit/reset/revoke with ar/en + RTL. Covered by
`test_users_admin.py` (403 for non-admins on every endpoint, last-admin guard,
self-deactivation guard, session revocation on deactivate/reset, no hash
leakage). (Acceptance 23, 24.)

## 13. Duplicate-import concurrency solution

`confirm_import` now (a) makes an **atomic claim** — a conditional `UPDATE … SET
status='PROCESSING' WHERE status NOT IN ('PROCESSING','COMPLETED')`; rowcount 0
→ deterministic bilingual `409`; (b) on PostgreSQL takes a
`pg_advisory_xact_lock(hashtext(file_hash))` so two same-file confirms serialize;
(c) re-checks for a concurrent same-hash import and requires an explicit
replace/force/merge to proceed, else releases the claim and returns `409`.
`duplicate_action` behavior is preserved. Verified by `test_confirm_concurrency.py`
(threaded same-import race → exactly one winner) and
`test_postgres_parity.py::test_concurrent_confirm_advisory_lock_on_postgres`.
(Acceptance 22.)

## 14. Security and performance considerations

- **Headers** (all responses): `Content-Security-Policy: default-src 'none';
  frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: no-referrer`, `Permissions-Policy`, and HSTS in production.
  `/api/docs` + OpenAPI are disabled in production.
- **CSRF**: cookie-authenticated endpoints (`refresh`/`logout`/`logout-all`)
  enforce Origin/Referer against the CORS allowlist; SameSite=lax is the second
  layer. Bearer-authenticated endpoints need no CSRF (browsers don't auto-attach
  the header). Verified live: foreign origin → 403.
- **Logs**: structured JSON, request-ids, no passwords/tokens/headers/cookies/raw
  rows. Metrics expose latency, 5xx, and rate-limit rejections.
- **Performance**: country filter is an index scan; lifecycle queries are
  unchanged SQL/CTEs; job system moves heavy work off the request thread.
- **Export/API parity preserved** — `export_builders` is the single source for
  sync routes and jobs (acceptance 25).

## 15. Verification commands with exact results

Backend (from `backend/`, `./.venv/Scripts/python.exe`):
- `pytest -q` → **132 passed, 8 skipped** (PG-gated) in ~104s.
- `BOSLA_PG_URL=postgresql+psycopg://postgres:x@127.0.0.1:5566/bosla_test pytest tests/test_postgres_parity.py` → **8 passed**.
- `alembic upgrade head` on fresh SQLite and fresh PostgreSQL 18 → chain
  `0001→0005`, 14 tables, no error.
- `alembic heads` → single head `0005_jobs`.
- `ruff check app` → **All checks passed**.

Frontend (from `frontend/`):
- `npx eslint .` → exit 0 (0 errors, 3 `react-refresh` warnings).
- `npx tsc --noEmit` → exit 0.
- `npx vitest run` → **20 passed** (5 files).
- `npm run build` → built successfully.

## 16. Live verification evidence

Ran the real API (port 8010, SQLite dev DB migrated to `0005`) + Vite SPA and
drove them through the in-app browser:
- **Login** → redirect to `/dashboard`.
- **Storage**: after login `localStorage` and `sessionStorage` are **empty**;
  `document.cookie` is **empty** (refresh cookie is HttpOnly). No token strings
  anywhere. `Set-Cookie` (curl) = `HttpOnly; Path=/api/auth; SameSite=lax;
  Max-Age=2592000`.
- **Session restoration**: navigating to a deep route fired
  `POST /api/auth/refresh → 200` and stayed authenticated (no login flash),
  storage still empty.
- **CSRF**: refresh with a foreign `Origin` → **403** (`CSRF_ORIGIN_REJECTED`).
- **Lifecycle regression**: summary/trends/movements/rankings/countries all
  `200`.
- **Admin users**: `/users` renders the user table, role/status filters, Arabic
  role labels; nav shows the admin-only Users link.
- **Background export**: clicking "Background export" created a job, persisted its
  id, and it reached `status: completed, progress: 100` with a 177 KB xlsx
  artifact (dev-thread executor; RQ path covered by tests).
- **i18n/RTL**: language toggle flips `dir` between `rtl` (ar) and `ltr` (en);
  strings render in both.
- **Logout** → redirect to `/login`.
- **Bug found & fixed live**: `JobsTray` selected `Object.values(store.jobs)`,
  allocating a new array each render and tripping React's `getSnapshot`
  infinite-loop guard — which blanked the whole app. Fixed to subscribe to the
  stable map and derive the array in the component body; re-verified the page
  renders and the job flow works.

## 17. Deployment steps

See `docs/PRODUCTION.md §4`. Summary: provision PostgreSQL 16 + Redis 7; set
`ENVIRONMENT=production`, strong `SECRET_KEY`, `REDIS_URL`, exact
`BACKEND_CORS_ORIGINS`, `TRUSTED_PROXY_COUNT`; deploy API (runs
`alembic upgrade head` + seed), deploy the **worker** (`python -m app.worker`),
deploy the frontend; gate traffic on `GET /api/health/ready` == 200; rotate the
bootstrap admin password.

## 18. Rollback steps

See `docs/PRODUCTION.md §8`. Application rollback = redeploy the previous image;
no data migration needs unwinding (the three schema additions are additive and
unused by the prior version). If a schema rollback is required,
`alembic downgrade 0002_product_suggestion_actions` drops the new
tables/column without touching sales data. After rolling back to a pre-cookie
API, users simply re-authenticate.

## 19. Remaining risks and technical debt

- **Local PG parity used PostgreSQL 18, not 16.** The features exercised
  (`date_trunc`, JSONB, advisory locks, window functions, `hashtext`) are
  identical across 16–18; CI pins **PostgreSQL 16** to close the gap on every
  push. The 8 parity tests have not yet run on 16 in this environment (no
  Docker/PG16 locally) — they will on the first CI run.
- **Upload parsing is not yet backgrounded** — only confirm/reprocess/export are.
  Initial upload+preview is bounded by the existing shape/size guards and is
  interactive by nature; backgrounding it is a follow-up.
- **Metrics are per-process** (in-memory), indicative not globally exact across
  workers. A Prometheus/OTel exporter is the natural next step.
- **Single-tenant** remains a deliberate constraint (documented in
  `PRODUCTION.md §1`); multi-tenant needs a full isolation design before any
  `tenant_id` is introduced.
- **`react-refresh` lint warnings** (3) remain in `Charts.tsx`/`Toast.tsx` — they
  are warnings only (shared constants alongside components) and don't affect
  correctness or the build.
- **httpx2 test dependency**: starlette's TestClient required `httpx2` on this
  stack; pinned in `requirements.txt`.

## 20. Recommended commit split

1. **auth-sessions**: `models/refresh_session.py`, `0003`, `auth_service.py`,
   `request_security.py`, `routes/auth.py`, `schemas/auth.py`, security headers
   in `main.py`, frontend `stores/auth.ts` + `api/client.ts` + `RequireAuth` +
   `LoginPage` + `main.tsx`, `test_auth_sessions.py`,
   frontend `auth.store.test.ts` + `client.refresh.test.ts`.
2. **rate-limiting**: `core/rate_limit.py`, `exceptions.py` (429/503),
   route dependencies, config, `test_rate_limit.py`, `.env.example`/compose/render
   Redis bits.
3. **background-jobs**: `models/job.py`, `0005`, `core/queue.py`,
   `services/job_service.py`, `worker.py`, `services/export_builders.py`,
   `routes/jobs.py`, `routes/exports.py` refactor, frontend `stores/jobs.ts` +
   `JobsTray.tsx` + lifecycle button, `test_jobs.py`.
4. **country-sql**: `models/order.py`, `0004`, `analytics_service.py`,
   `utils/country.py`, `test_country_sql.py`.
5. **user-management**: `routes/users.py`, `schemas/users.py`,
   frontend `UsersPage.tsx` + `Modal.tsx` + `RequireRole.tsx` + routing/nav/locales,
   `test_users_admin.py`.
6. **confirm-concurrency**: `import_service.py` guard, `test_confirm_concurrency.py`.
7. **postgres-ci + parity**: `.github/workflows/ci.yml`, `test_postgres_parity.py`,
   `test_migrations.py`.
8. **frontend-quality**: `eslint.config.js`, dead-code removals, `package.json`
   scripts, `require-role.test.tsx`, `i18n.test.ts`.
9. **observability + docs**: `logging_config.py`, `metrics.py`, health/ready/
   metrics endpoints, `docs/PRODUCTION.md`, this report.

(Commit only when explicitly requested — nothing has been committed.)
