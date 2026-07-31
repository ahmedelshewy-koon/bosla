# Phase 2 — Store Data Isolation Report

Generated: 2026-07-29 (Africa/Cairo)

## Decision

**Ready for Phase 3**

Phase 2 is complete on the approved PostgreSQL `bosla_fresh` runtime. No sales
data was imported, and no push, deployment, or external connector was
performed.

## Delivered

- Alembic revision `0017_store_data_isolation` adds required, indexed,
  protected `store_id` ownership to imports, source rows, customers, orders,
  order items, data-quality issues, suggestions, employees, mapping/status
  settings, jobs, integrations, and OAuth state.
- The migration safely backfills to the default store. The approved database
  was empty; historical databases with scoped rows but no tenant receive an
  explicit legacy tenant and Admin access before backfill.
- Customer identity and order-number uniqueness are store-scoped. Identical
  keys are allowed between stores and rejected within one store.
- A central request-local tenant context validates the active organization,
  active store, active membership, store/organization relationship, and write
  role. ORM reads, updates, deletes, and inserts receive automatic store scope.
- All sales, dashboard, customer, order, vendor/brand, product, payment,
  data-quality, suggestion, export, employee, site analytics, settings, job,
  and integration paths use verified store context. Background jobs and OAuth
  completion restore the originating store scope.
- Imports carry `store_id` through the unchanged canonical processing,
  validation, deduplication, and aggregation pipeline. `source_type` supports
  `MANUAL_UPLOAD` and reserves `API_SYNC`; no connector was implemented.
- The authenticated frontend has an Arabic/English store selector. Selection
  is kept in memory per user, attached to data requests, and switching stores
  cancels and clears TanStack Query data before activating the new context.

## Security Evidence

Automated coverage verifies:

- Store A data, drill-downs, and Excel exports never appear in Store B.
- Manually changing organization/store headers cannot bypass membership.
- duplicate customer/order identities fail only within the same store.
- inactive organizations and stores are rejected.
- Viewers cannot import or mutate data.
- frontend request headers and query-cache clearing follow the selected user
  and store, including Arabic RTL rendering.

## Migration and Quality Results

- Empty database → head: passed.
- `0016_tenant_foundation` → head with backfill: passed on SQLite and
  PostgreSQL.
- PostgreSQL parity suite: `10 passed`, `0 failed`.
- Full backend suite: `256 passed`, `0 failed`.
- Phase 2 security suite: `6 passed`, `0 failed`.
- Ruff: passed.
- Frontend suite: `57 passed`, `0 failed`.
- ESLint: `0 errors`; 3 pre-existing Fast Refresh warnings.
- TypeScript typecheck: passed.
- Production build: passed.

## Final Runtime Evidence

The application SQLAlchemy engine reported:

- dialect: `postgresql`
- database: `bosla_fresh`
- revision: `0017_store_data_isolation`
- schema drift: `0`
- `users / organizations / stores / memberships = 1 / 1 / 1 / 1`
- one active global Admin and one active Admin membership
- `imports / orders / customers = 0 / 0 / 0`
- every Phase 2 store-owned table has non-null `store_id`
- `/api/health = 200`
- `/api/health/ready = 200`

The annotated `phase-0-baseline` tag still resolves to
`50d8ea414d42b125e4b28383a058d3f3726176be`. No database or secrets file is
tracked. The pre-existing `frontend/src/pages/LoginPage.tsx` edit remains
uncommitted and is excluded from all Phase 2 commits.

## Deferred

- Real-data import and reconciliation remain deferred.
- `API_SYNC` is a pipeline source type only; no external connector exists.
- Production deployment and push remain explicitly out of scope.
