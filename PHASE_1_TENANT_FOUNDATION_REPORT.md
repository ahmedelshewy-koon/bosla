# Phase 1 — Tenant Foundation Report

Generated: 2026-07-29 (Africa/Cairo)

## A. Final Decision

**Ready for Phase 2**

Phase 1 established organizations, stores, tenant memberships, tenant-scoped
authorization, management APIs, an enriched authentication response, and the
Settings management UI. It intentionally did not attach sales data to stores or
change any sales query.

Real-data import and reconciliation remain deferred under the accepted Phase
0.5 decision: **Ready for Phase 1 — with deferred real-data reconciliation**.

## B. Preflight Evidence

The protected PostgreSQL configuration was loaded directly from the approved
file outside Git into the process environment. The URL and credentials were
never printed or copied into the repository.

The same SQLAlchemy engine used by the application reported:

- dialect: `postgresql`
- current database: `bosla_fresh`
- starting Alembic revision: `0015_two_role_permissions`
- `imports = 0`
- `orders = 0`
- `customers = 0`
- `users = 1`
- user state: one active `admin`
- `GET /api/health`: HTTP `200`
- `GET /api/health/ready`: HTTP `200`, database check `ok`

The initial worktree contained approved Phase 0.5 edits to
`PHASE_0_5_POSTGRESQL_READINESS_REPORT.md` and `backend/requirements.txt`, plus
an unrelated pre-existing edit to `frontend/src/pages/LoginPage.tsx`. The latter
was preserved and excluded from every Phase 1 commit.

A task-only environment loader and database guard were added under
`backend/scripts`. The guard fails closed unless the engine is PostgreSQL and
the current database equals the expected name supplied by the task environment.
It does not hard-code a production database-name restriction.

## C. Schema Design

### Organization

- Integer primary key, matching the existing project convention.
- `name`, globally unique normalized `slug`, `is_active`.
- Timezone-aware `created_at` and `updated_at`.
- Search and status indexes.
- No hard-delete API.

### Store

- Integer primary key and protected `organization_id` foreign key.
- `name`, organization-scoped unique normalized `slug`.
- Normalized nullable hostname-only `domain`.
- validated IANA `timezone` and three-letter ISO 4217-form currency code.
- `is_active`, `created_at`, and `updated_at`.
- Foreign-key, search, domain, and status indexes.
- No hard-delete API.

### OrganizationMembership

- Integer primary key.
- Protected `organization_id` and `user_id` foreign keys.
- Unique organization/user pair.
- Tenant role restricted to the existing two-role meanings: `admin` or
  `viewer`.
- `is_active`, `created_at`, and `updated_at`.
- Foreign-key, role, and status indexes.

The global `User.role` remains separate from the membership role. A global
Admin receives no automatic access to organizations for which no active
membership exists.

## D. Migration and Bootstrap

- New Alembic revision: `0016_tenant_foundation`.
- Upgrade paths verified:
  - empty database to head;
  - `0015_two_role_permissions` to head;
  - historical `0001_initial` to head.
- PostgreSQL disposable-database downgrade from `0016` to `0015`, followed by
  upgrade to head, passed while preserving the existing user.
- Migration code uses only Alembic and SQLAlchemy schema objects; it does not
  import live ORM models.
- SQLite migration tests and PostgreSQL integration tests both passed.
- PostgreSQL schema drift after migration: `0`.

The formal `bootstrap-tenant` command:

- requires the configured active Admin to already exist;
- never creates a User;
- creates one default organization, store, and Admin membership;
- remains idempotent after the organization or store is renamed by using the
  oldest existing Admin membership and store as defaults.

It was executed twice on `bosla_fresh`; both runs returned the same organization,
store, and membership identifiers.

## E. APIs Implemented

### Organizations

- `GET /api/organizations`
- `GET /api/organizations/{organization_id}`
- `POST /api/organizations`
- `PATCH /api/organizations/{organization_id}`

Organization creation is restricted to a global Admin and atomically grants
that actor an Admin membership. Read/update operations require an active
membership. Tenant Admins can reactivate their inactive organization through
the management path.

### Stores

- `GET /api/organizations/{organization_id}/stores`
- `GET /api/organizations/{organization_id}/stores/{store_id}`
- `POST /api/organizations/{organization_id}/stores`
- `PATCH /api/organizations/{organization_id}/stores/{store_id}`

Every store identifier is checked together with its organization identifier.
Inactive stores cannot be retrieved as usable store context, while tenant
Admins can activate or deactivate them through the management endpoint.

### Memberships

- `GET /api/organizations/{organization_id}/memberships`
- `POST /api/organizations/{organization_id}/memberships`
- `PATCH /api/organizations/{organization_id}/memberships/{membership_id}`

These endpoints add an existing user, update tenant role/status, reject
duplicates, prevent self-elevation, and prevent disabling or demoting the final
active tenant Admin. No membership delete endpoint exists.

Separate Pydantic v2 Create, Update, and Response schemas are used.

## F. Authorization Matrix

| Operation | Global Admin without membership | Tenant Admin | Tenant Viewer | No membership |
| --- | --- | --- | --- | --- |
| List own organizations | Own memberships only | Allowed | Allowed | Empty |
| Create organization | Allowed; gets Admin membership | Only if also global Admin | Denied | Denied |
| Read active organization/store | Denied | Allowed | Allowed | Denied with uniform `404` |
| Create/update store | Denied | Allowed | `403` | Denied with uniform `404` |
| List/update memberships | Denied | Allowed | `403` | Denied with uniform `404` |
| Use inactive organization/store | Denied | Denied as tenant context | Denied | Denied |
| Reactivate inactive organization/store | Denied | Allowed through management path | Denied | Denied |

Cross-tenant lookup failures use a uniform non-enumerating `404`; authorized
viewers attempting write operations receive `403`.

## G. Tenant Context and Security

The central request-local `TenantContext` verifies:

- the organization exists and is active;
- the user has an active membership;
- an optional store belongs to that exact organization and is active;
- the membership role permits the operation.

Tenant context is constructed per request through FastAPI dependencies. No
selected store is kept in global or cross-session state. Frontend identifiers
are never trusted without backend lookup.

Security coverage proves:

- Organization A cannot read Organization B.
- A store cannot be addressed through another organization.
- global Admin status alone does not bypass membership checks.
- tenant Viewers cannot write.
- inactive organizations and stores cannot be used.
- manually swapping organization/store identifiers returns the uniform denial.
- duplicate memberships are rejected.
- the last active tenant Admin is protected.
- bootstrap reruns do not create duplicates.

## H. Authentication Response

`GET /api/auth/me` remains backward compatible: existing top-level user fields
are unchanged. It now also returns:

- active organizations available to the user;
- the membership role in each organization;
- active stores in each organization;
- default organization and store identifiers when available.

No tokens, password hashes, secrets, or extra sensitive fields were added.

## I. Frontend Implementation

The Settings page now includes organization, store, and membership management:

- organization and store creation/editing/activation;
- membership addition and role/status updates;
- role-based hiding/disabling of write controls;
- confirmation before deactivation;
- loading, empty, error, and save-error states;
- correct TanStack Query invalidation for organization, store, and membership
  mutations;
- English and Arabic labels with RTL verification.

The UI explicitly states that sales analytics are not store-scoped in this
phase. Analytics queries and pages were not connected to the selected store.

## J. Audit Trail

The existing immutable `audit_logs` table records:

- organization create/update/activate/deactivate;
- store create/update/activate/deactivate;
- membership create/update/activate/deactivate;
- actor user id, entity type/id, field changes, and timestamp.

Audit metadata contains no passwords, tokens, URLs with credentials, or other
secrets.

## K. Test and Quality Results

### Backend

- Full backend suite, including PostgreSQL parity: `249 passed`, `0 failed`.
- PostgreSQL parity: `9 passed`, `0 failed`.
- Tenant/migration targeted suite: `10 passed`, `0 failed`.
- Ruff over the full backend: passed.
- Known non-failing warning: Starlette's deprecated HTTP 422 constant in
  existing exception code.

### Frontend

- Full test suite: `54 passed`, `0 failed`.
- Tenant Settings tests: `4 passed`, `0 failed`.
- ESLint: `0 errors`, `3 existing fast-refresh warnings`.
- TypeScript typecheck: passed.
- Production build: passed.

## L. Final Runtime Verification

After migration and two bootstrap runs, `bosla_fresh` reported:

- Alembic revision: `0016_tenant_foundation`
- schema drift: `0`
- `users = 1`
- one active global Admin
- `organizations = 1`
- `stores = 1`
- `organization_memberships = 1`
- one active Admin membership
- `imports = 0`
- `orders = 0`
- `customers = 0`
- `/api/health = 200`
- `/api/health/ready = 200`

The local `phase-0-baseline` tag still resolves to
`50d8ea414d42b125e4b28383a058d3f3726176be`.

No database file or protected secrets file is tracked by Git. No import, push,
deployment, or Phase 2 work was performed.

## M. Deferred Real-Data Reconciliation

Real sales source inventory, import, mapping verification, data-quality review,
and numeric reconciliation remain intentionally deferred until the first
approved source is available. Phase 1 does not imply that real-data
compatibility has passed.

## N. Known Limitations

1. Orders, customers, imports, source rows, analytics, and aggregate tables do
   not yet contain `store_id`; this is the intentional Phase 2 boundary.
2. Sales and analytics APIs are not tenant/store isolated yet and must not be
   represented as isolated to users.
3. The membership UI adds an existing user by numeric user id; user discovery
   remains in the existing global user-management screen.
4. Validation used the approved local PostgreSQL 18 environment, not an exact
   PostgreSQL 16 server.
5. Existing frontend lint warnings and Starlette deprecation warnings remain
   non-blocking and unchanged in behavior.

## O. Exact Phase 2 Prerequisites

Before enabling store-scoped sales behavior, Phase 2 must:

1. define ownership and backfill policy for every existing/future sales record;
2. add protected, indexed `store_id` foreign keys to all required sales,
   customer, import, source, and aggregate tables through reviewed migrations;
3. require a backend-verified TenantContext for every sales read/write,
   import, export, background job, and analytics path;
4. pass the selected store into the canonical processing pipeline without
   allowing direct connector writes to canonical sales tables;
5. update uniqueness, deduplication, cache, job, export, and aggregation keys
   where tenant/store scope changes their meaning;
6. add PostgreSQL concurrency and cross-tenant tests for every affected API and
   worker path;
7. make the frontend selector drive only APIs that are proven tenant-isolated;
8. execute approved real-data import and exact reconciliation before relying on
   migrated business totals.

Stop here. Do not begin Phase 2 from this report.
