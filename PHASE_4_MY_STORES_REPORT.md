# Phase 4 — My Stores & Manual Upload Flow Report

Generated: 2026-07-29 (Africa/Cairo)

## Final Decision

**Ready for next internal phase**

Phase 4 adds a bilingual, RTL-capable **My Stores / متاجري** workspace and
connects store selection to the existing canonical Excel/CSV flow. It does not
connect any external account, start OAuth, request credentials, import real
data, push, or deploy.

## Delivered

- Added `/stores` and a visible sidebar item in Arabic and English.
- Added responsive store cards with initials, identity, platform, country,
  currency, timezone, active state, manual-upload source, connection state,
  order/customer counts, and latest-import state.
- Added local-only store create/edit forms for Ish7an, Salla, Zid, Shopify,
  WooCommerce, and custom stores.
- Added normalized organization-scoped domain uniqueness, supported ISO country
  validation, ISO currency normalization, and IANA timezone validation.
- Added Admin-only create/update/activate/deactivate controls with audit events.
- Prevented deactivation of an organization's last active store.
- Kept inactive stores unavailable to the selector and upload flow.
- Reused the existing Store Selector, persisted the selection per user, canceled
  old requests, cleared TanStack Query cache, and routed to the selected
  dashboard or upload page.
- Reused the canonical Preview → Mapping → Validation → Confirm import pipeline.
  No calculation rule was changed; all produced data remains store-scoped.
- Added a grouped store-summary query with no N+1 query pattern.
- Kept every external connector, including GA4 OAuth and custom APIs, behind
  `EXTERNAL_CONNECTORS_ENABLED=false` and
  `VITE_EXTERNAL_CONNECTORS_ENABLED=false`.
- Added loading, empty, error, inactive, no-import, and no-permission states.
- Added revision `0019_my_stores`.

Logo upload was intentionally not introduced. Cards use store initials, avoiding
an unnecessary file-storage surface while still satisfying the requested card
identity behavior.

## Security and Isolation

- Every management write verifies organization, active membership, and tenant
  Admin role.
- Cross-organization resources retain the uniform non-enumerating 404 behavior.
- Store context continues to be verified server-side from organization/store
  headers; manually altered identifiers are rejected.
- Store selection never makes an inactive store usable.
- Deactivation is non-destructive and preserves imports, orders, customers,
  analytics, reports, and exports.
- Audit metadata contains no credentials or secrets.
- No credential field is displayed on the Phase 4 store form.
- External connector mutation and OAuth entry points return 403 while the
  feature flag is closed.

## Verification

- Full backend suite: **269 passed**, **11 skipped**, **0 failed**.
- PostgreSQL parity: **11 passed**, **0 failed**.
- Focused migration and Phase 4 suite: **20 passed**, **0 failed**.
- Ruff: passed.
- Frontend suite: **60 passed**, **0 failed**.
- ESLint: **0 errors**; 3 pre-existing Fast Refresh warnings.
- TypeScript typecheck: passed.
- Production build: passed.
- Empty → head and prior-revision → head migration tests: passed.

Final approved PostgreSQL evidence:

- database: `bosla_fresh`
- revision: `0019_my_stores`
- schema drift: `0`
- `users / organizations / stores / memberships = 1 / 1 / 1 / 1`
- `imports / orders / customers = 0 / 0 / 0`
- external connectors enabled: `false`
- Health: HTTP `200`
- Readiness: HTTP `200`

The annotated `phase-0-baseline` tag was not moved. The pre-existing
`frontend/src/pages/LoginPage.tsx` edit remains uncommitted and is excluded from
all Phase 4 commits.

## Explicit Non-Actions

- No real or demo sales file was uploaded.
- No row was added to imports, orders, or customers in `bosla_fresh`.
- No API key, token, OAuth credential, external account, webhook, or live
  connector was requested or used.
- The old `bosla` database was not opened or modified.
- No push or deployment was performed.
