# Bosla — Production Release Validation & Operational Reliability Report

**Date:** 2026-07-23 (gates re-executed this session) · **Branch:** `main`
· **Working tree:** uncommitted (no commits made this phase)

**Environment used for local verification:** Windows 11, backend venv
`backend/.venv` (Python **3.14.4**), Node **v24.14.1**, SQLite. **No Docker, no
`psql`, no `redis-server`; GitHub MCP unauthenticated (CI cannot be triggered).**
CI pins Python **3.12** — CI remains authoritative for the Postgres path.

This report separates evidence into four explicit tiers, exactly as required:

1. **Verified locally** — I ran the command here; exit code + counts recorded.
2. **Verified by automated tests** — asserted by a test in the suite that ran here.
3. **Blocked by missing infrastructure** — needs Postgres 16 / Redis 7 / Docker / CI.
4. **Requires production/deployed validation** — only provable on the running stack.

The exact external commands for tiers 3–4 live in
[`docs/INFRA_VALIDATION_HANDOFF.md`](docs/INFRA_VALIDATION_HANDOFF.md).

---

## 1. Verified locally (commands executed this session)

Each row: exact command · exit code · result. Run from `backend/` (venv active)
or `frontend/` as noted.

### Backend

| Gate | Command | Exit | Result |
|---|---|---|---|
| Lint | `python -m ruff check app tests` | **0** | `All checks passed!` |
| Full test suite | `python -m pytest -q` | **0** | **151 passed, 8 skipped** in 106.68 s |
| Alembic single head | `python -m alembic heads` | **0** | `0005_jobs (head)` — one head |
| Alembic chain | `python -m alembic history` | **0** | linear `base→0001→0002→0003→0004→0005`, no branches |
| Migration tests (single-head/upgrade/drift, SQLite) | `python -m pytest tests/test_migrations.py` | **0** | **3 passed** |
| Metrics privacy/cardinality | `python -m pytest tests/test_metrics.py` | **0** | **5 passed** |
| Operational CLI | `python -m pytest tests/test_cli.py` | **0** | **14 passed** |
| Upload parsing / guard | `python -m pytest tests/test_upload_guard.py` | **0** | **11 passed** |
| Background jobs | `python -m pytest tests/test_jobs.py` | **0** | **8 passed** |
| Rate limit (fakeredis) | `python -m pytest tests/test_rate_limit.py` | **0** | **7 passed** |
| Duplicate-confirm concurrency (SQLite) | `python -m pytest tests/test_confirm_concurrency.py` | **0** | **5 passed** |
| Auth sessions | `python -m pytest tests/test_auth_sessions.py` | **0** | **11 passed** |
| Users admin | `python -m pytest tests/test_users_admin.py` | **0** | **19 passed** |

**Full-suite skip breakdown:** all **8 skips** are
`tests/test_postgres_parity.py` (`BOSLA_PG_URL not set (PostgreSQL parity)`) —
see tier 3. Nothing else skips.

### Frontend

| Gate | Command | Exit | Result |
|---|---|---|---|
| ESLint | `npm run lint` | **0** | 3 problems, **0 errors**, 3 `react-refresh/only-export-components` warnings (Charts.tsx, Toast.tsx) |
| Typecheck | `npx tsc --noEmit` (a.k.a. `npm run typecheck`) | **0** | clean, no output |
| Unit tests | `npx vitest run` | **0** | **20 passed** across **5 files** (auth.store, utils, i18n, client.refresh, require-role) |
| Production build | `npm run build` (`tsc --noEmit && vite build`) | **0** | built in **14.65 s**; largest chunks `Charts` 434.81 kB, `index` 381.15 kB |

### Repository hygiene

| Check | Command | Result |
|---|---|---|
| Working-tree state | `git status --short` | 61 modified tracked + 52 untracked entries (113 lines) |
| Change size | `git diff --numstat` (summed) | **61 files changed, +3238 / −506** (tracked mods only; new files untracked) |
| **Artifacts tracked?** | `git ls-files \| grep -iE '\.(bin\|db\|sqlite\|log\|xlsx\|xls\|csv\|pyc)$'` | **empty → none tracked** ✅ |
| Storage tracked? | `git ls-files backend/storage/` | only `backend/storage/uploads/.gitkeep` |
| Sensitive files ignored? | `git check-ignore …` | `bosla_dev.db`, `.uvicorn.log`, `.vite.log`, `storage/exports/*.bin`, `storage/uploads/*.xlsx` **all ignored** ✅ |
| Secret literals in tracked source? | `git grep -nIE '(SECRET_KEY\|PASSWORD\|API_KEY\|TOKEN)\s*=\s*["'"'"'][^"'"'"']{6,}'` | **none** (only variable/param names) ✅ |
| `.env` handling | `git ls-files \| grep env` | only `.env.example` tracked; holds documented dev placeholders (`SECRET_KEY=change-me-…`, `POSTGRES_PASSWORD=namaa_password`, `FIRST_ADMIN_PASSWORD=Admin@12345`) — no real secrets |

**Artifacts present but correctly ignored (not tracked):** 24 real customer
`.xlsx` in `backend/storage/uploads/` (+ `demo_namaa.xlsx`), 2 generated
`.bin` in `backend/storage/exports/`, `backend/bosla_dev.db`,
`backend/.uvicorn.log`, `frontend/.vite.log`.

**`.gitignore` verified rules:** `*.db`, `*.db.bak`, `*.log`, `.env`, `.env.*`
(with `!.env.example`), `backend/storage/uploads/*` (`!…/.gitkeep`),
`backend/storage/exports/*` (`!…/.gitkeep`), `__pycache__/`, `.venv/`.

---

## 2. Verified by automated tests (assertions that ran here)

These properties are proven by tests inside the **151 passed** run above. They
are "verified locally" in the sense the assertion executed — but each is called
out separately because it encodes a *behavioural guarantee*, not just a green dot.

- **Metrics leak nothing** (`test_metrics.py`): a concrete job id in the URL does
  **not** appear in any label; the route label is the template
  `/api/jobs/{public_id}`; no forbidden label keys (`user_id`, `email`, `ip`,
  `request_id`, `import_id`, `job_id`, …); the login metric carries neither email
  nor IP; exposition is valid Prometheus text (`version=0.0.4`).
- **Migration guarantees on SQLite** (`test_migrations.py`): clean DB →
  `upgrade head` creates all ORM tables; upgrade from `0001` with a seeded row
  keeps the row and reaches head; `compare_metadata(head, ORM) == []` (no drift).
- **Operational CLI** (`test_cli.py`): `check-db` ok/failure, `check-redis`
  unconfigured, `reconcile-queue` unconfigured, `check-migrations` not-at-head,
  `check-backup` missing/empty/stale/present, `cleanup-sessions`/`cleanup-jobs`
  idempotent, parser accepts all commands, unknown command exits non-zero.
- **Upload guard** (`test_upload_guard.py`): valid xlsx passes; OLE2/random-bytes
  disguised-as-xlsx rejected; zip-without-`[Content_Types]` rejected; zip-bomb
  rejected; CSV-disguised-zip rejected; Arabic CP1256 CSV parses; too-many
  columns/rows/sheets rejected; oversized cell rejected.
- **Background jobs** (`test_jobs.py`): create/idempotency/cancel/retry/ownership
  and `reconcile_orphans` (stale `running`→retryable failure + import reset to
  VALIDATED; `queued`→re-enqueued).
- **Auth / sessions / rate limit** (`test_auth_sessions.py`, `test_users_admin.py`,
  `test_rate_limit.py`): rotation, replay→family revoke, revocation, role-change /
  reset revokes sessions, hashed-email rate-limit keys, `Retry-After`, fail-closed.
- **Duplicate-confirm** (`test_confirm_concurrency.py`): exactly one same-import
  confirm wins (SQLite proxy for the advisory-lock path).

My changes this phase are **purely additive instrumentation** (metrics, CLI) and
touch **no** analytics, aggregation, or export-math code, so analytics/export
totals are unchanged (covered by the lifecycle/pipeline/country/mapping/dedup
suites inside the 151).

---

## 3. Blocked by missing infrastructure (Postgres 16 / Redis 7 / Docker / CI)

**Not run here; not marked passed.** Each has an exact command in
`docs/INFRA_VALIDATION_HANDOFF.md`.

| # | Gate | Why blocked | Handoff § |
|---|---|---|---|
| 1 | **PostgreSQL 16 parity suite** (8 tests) | `BOSLA_PG_URL` unset → all 8 **skip** here; no `psql` | Postgres |
| 2 | Real migration chain on PG 16 (clean→head, 0001+data→head, drift on PG) | needs live Postgres 16 | Postgres |
| 3 | JSONB / `date_trunc` grouping / advisory-lock concurrency on PG | Postgres-only semantics | Postgres |
| 4 | **Redis 7** live cross-worker rate-limit sharing; `RATE_LIMIT_FAIL_OPEN=false` 503 | no `redis-server` (tests use fakeredis) | Redis |
| 5 | **Docker Compose topology** (db + redis + 2× uvicorn + worker + nginx) | no Docker | Docker |
| 6 | **CI green** on the release commit (Postgres 16 + Redis 7 job) | `.github/` untracked; GitHub MCP unauthenticated | CI |
| 7 | **Multi-worker metrics** aggregation across processes/containers | needs `PROMETHEUS_MULTIPROC_DIR` shared volume + real workers | Multi-worker |
| 8 | **Worker restart / kill-mid-job** re-enqueue on live Redis | needs real RQ worker + Redis | Worker restart |
| 9 | **Backup → restore** drill (`pg_dump` → scratch DB → `upgrade head` → smoke) | no Postgres | Backup/restore |
| 10 | **Rollback / schema-downgrade** on a disposable DB | no Postgres | Rollback |
| 11 | `check-migrations` / `check-db` / `check-redis` exit-0 against real services | need live DB/Redis (logic tested locally) | CLI |

> **Note on the "PostgreSQL parity: 8 tests passed" prior claim:** not reproduced
> here — those 8 tests **skip** without a Postgres URL. Treat as **blocked**, not
> passed, until the PG-16 job runs.

---

## 4. Requires production / deployed validation (running stack only)

**Not run here; not marked passed.** These are browser- or deployment-level and
cannot be proven by unit tests or a local container. See handoff §Release smoke.

- 2 API workers actually serving; `GET /api/health/ready` → 200 with
  `database: ok, redis: ok` and traffic gated on it.
- `/api/docs`, `/redoc`, OpenAPI **disabled** in production.
- No access/refresh token in browser `localStorage`/`sessionStorage`; refresh
  cookie HttpOnly + Secure and invisible to `document.cookie`.
- Foreign-Origin rejection over real HTTPS behind nginx; security headers present.
- Metrics scrape actually wired to monitoring; alerting on 5xx / readiness /
  rate-limit rejections.
- Ops CLI (cleanup / reconcile / checks) scheduled on the platform.
- Bootstrap admin password rotated on first boot.
- Full release smoke suite (auth, CSRF, distributed rate limit, background jobs,
  duplicate-confirm, analytics/export totals unchanged) against the deployed env.

---

## 5. Upload parsing measurements (Track H, prior session — retained)

Measured `excel_parser` on generated workbooks (openpyxl read-only, 12 cols):

| Workbook | File | Full parse | Peak heap |
|---|---|---|---|
| xlsx 10k rows | 0.57 MB | 5.5 s | 12.7 MB |
| xlsx 50k rows | 2.8 MB | 26.7 s | 63.3 MB |
| xlsx 100k rows | 5.6 MB | 50.8 s | ~127 MB |
| xlsx 200k rows (cap) | 11.5 MB | ~110 s (extrapolated) | ~250 MB |
| csv 100k rows | 12.8 MB | 2.0 s | low |
| xlsx 205k over-cap | 6.2 MB | 63 s **then** rejects | — |
| xlsx 320 cols over-cap | 0.1 MB | 0.32 s rejects | — |

**Findings:** xlsx parse is CPU-bound at ~0.5 ms/row (CSV ~25× faster); memory is
modest — wall-time is the constraint. `preview_sheet` parses the *entire* sheet
before returning 50 rows; the row-cap guard fires only *after* iterating up to
`MAX_IMPORT_ROWS`. **Decision:** keep `/preview` and `/validate` synchronous only
at/below `JOB_SYNC_ROW_THRESHOLD` (~5,000 rows); `/confirm` and `/reprocess`
already background above it. **Flagged follow-ups (not done, need integration
tests):** stream `preview_sheet` to read only `header+limit` rows; move large
`/validate` behind the job system.

---

## 6. Files changed this phase (unchanged from prior session, re-confirmed clean)

**Fix (Track A):** `.gitignore` (+ `backend/storage/exports/.gitkeep`) so
generated exports are ignored — re-verified: the `.bin` files are ignored.
**Metrics (Track G):** `app/core/metrics.py` (Prometheus, multiprocess),
`main.py`, `core/rate_limit.py`, `api/routes/auth.py`, `services/auth_service.py`,
`services/job_service.py`, `requirements.txt` (`prometheus-client==0.21.1`),
`tests/test_metrics.py`, `.env.example`.
**Operational CLI (Track I):** `app/cli.py` (7 ops commands; setup commands
intact), `tests/test_cli.py`.
**Docs (Track J):** `docs/PRODUCTION.md`, `docs/RELEASE_CHECKLIST.md`, and this
report; new `docs/INFRA_VALIDATION_HANDOFF.md`.

---

## 7. Remaining risks

1. **CI never executed** — the Postgres-16/Redis-7 gate is unproven until
   `.github/` is committed and the workflow runs green. Highest priority.
2. **Live topology unproven** — 2-worker startup, readiness gating, secure
   cookies, distributed rate-limit sharing, worker-kill recovery,
   duplicate-confirm under real parallelism.
3. **Backup / restore / rollback drills** not executed (no Postgres).
4. **`/preview` and `/validate` remain synchronous hot spots** on large files
   (measured); follow-ups flagged, not implemented.
5. **Multi-container metric aggregation** designed/documented, not runtime-verified.
6. **Python version skew** (local 3.14.4 vs CI 3.12) — low risk; CI authoritative.

*No changes were committed. No secrets, customer data, or generated artifacts
appear in the tracked tree or in this report.*
