# تقرير المرحلة — Release Blockers + Customer Lifecycle Intelligence

**Date:** 2026-07-21 · **Scope:** Track A (release blockers) + Track B (Customer Lifecycle) per the phase spec.

## Verification commands & results

| Check | Command | Result |
|---|---|---|
| Backend tests | `pytest` (backend/.venv, Python 3.14) | **71 passed** (38 pre-existing + 33 new) |
| Clean-DB migration | `alembic upgrade head` on fresh SQLite | **Pass** (was **failing** before this phase — see A1) |
| Frontend typecheck | `tsc --noEmit` | Pass |
| Frontend build | `npm run build` (Vite) | Pass |
| Live verification | Backend + frontend dev servers against the 144 MB dev DB (23 imports) | Lifecycle summary/trends/movements + UI drill-down verified |

## Track A — Release blockers

### A1. Frozen initial migration (was a real, reproducible break)
`0001_initial.py` ran `Base.metadata.create_all`, so on a **fresh database** it created every *current* model table — including `product_suggestion_actions` — and then `0002` crashed with `table product_suggestion_actions already exists`. **Fresh installs were broken.**

- `0001_initial.py` is now a frozen, explicit snapshot (`op.create_table`/`op.create_index`), generated from the model metadata and excluding the `0002` table. Revision IDs unchanged; already-migrated databases are untouched (verified against the local dev DB).
- New `tests/test_migrations.py`: empty → head; `0001` → head with data retained; schema-drift check (migrated schema ≡ ORM metadata).

### A2. Upload policy + parser hardening
- `.xls`/`.xlsb`/`.xlsm` now rejected with bilingual re-save-as-xlsx guidance (openpyxl never supported legacy `.xls`). UI `accept` and both locale strings updated.
- New `app/services/upload_guard.py`: magic-byte validation (ZIP signature + `[Content_Types].xml` for xlsx; OLE2 payloads renamed to `.xlsx` are caught), plain-text check for CSV, zip-bomb guards (total uncompressed cap + per-entry compression-ratio cap). Rejected files are deleted from storage.
- Parser limits (new settings): `MAX_IMPORT_SHEETS=20`, `MAX_IMPORT_COLUMNS=300`, `MAX_CELL_CHARS=32767`, `MAX_UNCOMPRESSED_SIZE_MB=400`; row cap uses existing `MAX_IMPORT_ROWS`. Applied to both xlsx and CSV paths; workbooks open `read_only + data_only + keep_links=False`.
- `defusedxml==0.7.1` added — openpyxl auto-uses it for XML-attack hardening (verified active).
- New `tests/test_upload_guard.py` (11 tests): fake/legacy/bomb payloads, Arabic cp1256 CSV, shape/cell limits.

## Track B — Customer Lifecycle Intelligence

### Backend (`app/services/lifecycle_service.py`, `app/schemas/lifecycle.py`)
All classification runs in SQL per-customer aggregates over **distinct qualifying orders** (soft-delete + `SalesStatusScope` respected); no raw order rows are loaded into Python. Definitions implemented exactly per spec: New / Existing / Reactivated (`reactivation_gap_days`, default 30) / Retained / Lost (`revenue_at_risk` = comparison-period revenue, labeled) / Active–Inactive (`inactivity_days`), with `cohort_scope: global|filtered`, auto-generated equal-length comparison period, and **null** (never 0/∞) rates on empty denominators.

Routes (existing envelope + shared `AnalyticsFilter`, extended by `lifecycle_filter_params`):
- `GET /api/customers/lifecycle/summary` · `/trends?group_by=month|week` · `/movements?segment=…` (paginated, searchable; lost customers include brands/products)
- `GET /api/customers/{key}/analytics` — now includes `lifecycle`: segment, previous-last/return dates, gap, best weekday (distinct orders), peak hour (**only `has_valid_time` orders** — date-only rows can never fake a midnight peak; `time_data_available=false` when none), deterministic tie-breaks, sample sizes.
- Exports: `POST /api/exports/customer-lifecycle/{excel,pdf}`, `POST /api/exports/customers/{key}/{excel,pdf}` — same numbers as the API (parity-tested), Arabic RTL, formula-injection guard inherited from the existing report services.

Every lifecycle response carries `filter_context`, `period`, `comparison_period`, `business_timezone`, `cohort_scope`, `as_of`, `data_version`.

### Frontend (`components/customers/LifecycleSection.tsx` on the Customers tab)
KPI deck (New/Existing/Reactivated/Retained/Lost + Retention/Churn/Active/Inactive) — clicking a card opens the backend-filtered drill-down table (paginated + search); two monthly charts (New vs Existing vs Reactivated; Retained vs Lost); gap/inactivity/scope controls; Excel+PDF export buttons; "New to filtered scope" relabeling under `filtered` cohort scope. All strings in `ar`/`en` locales; existing design system reused; no analytics computed client-side.

### Tests (33 new)
`test_lifecycle.py` covers the 15 mandatory acceptance scenarios (gap boundaries, null denominators, multi-row orders, date-only peak-hour honesty, soft-delete exclusion, GLOBAL vs FILTERED, points orders, response contract). `test_lifecycle_exports.py` proves Excel KPI values equal API values and PDFs generate.

## Verified against live data
On the 144 MB dev DB: `retained 1,277 + lost 706 = 1,983` comparison customers; `retention 64.4% + churn 35.6% = 100%`; `new 446 + existing 1,349 + reactivated 0 = 1,795` period customers. UI drill-down showed 2,613 new customers over 105 pages with correct Arabic dates/currency.

## Known limitations & remaining verified debt (not in this phase's scope)

- **Token storage (P0.3, confirmed):** `bosla-auth` persists access+refresh tokens in localStorage via Zustand persist; no rotation/revocation server-side. Needs HttpOnly-cookie refresh + rotation. High-risk debt, unchanged this phase.
- **Rate limiting (P0.4, confirmed):** in-memory limiter on upload only (`app/main.py`); login/refresh/export/lifecycle endpoints unlimited; resets on restart, not shared across workers.
- No user-management endpoints despite Admin role (P1.4); country filter still resolved in Python (P1.5); imports/exports run inside the request lifecycle (P1.6); duplicate-confirm concurrency unguarded (P1.7); single-tenant by design — should be documented explicitly (P1.8).
- Frontend has no test files yet, and `eslint` is not installed (the `lint` script fails on a missing binary; ESLint 9 also needs a flat-config migration). `tsc --noEmit` + build are the working gates.
- Trends' first bucket reports `retained/lost = null` (no pre-range presence data) — intentional, documented in code.
- PostgreSQL parity is by construction (dialect-branched `date_trunc`/`strftime`, portable aggregates) and unit-tested on SQLite only; a PG 16 CI job remains recommended.

## Rollout / rollback
- Deploy = normal migration path (`alembic upgrade head`); no schema changes in this phase beyond the frozen rewrite of `0001` (no-op for migrated DBs).
- Rollback = revert the commit; no data migrations to unwind. `.xls` uploads start being rejected on deploy — communicate the re-save-as-xlsx guidance to analysts.
