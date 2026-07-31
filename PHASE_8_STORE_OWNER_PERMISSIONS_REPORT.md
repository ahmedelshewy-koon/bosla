# Phase 8 — Store Owner Permissions & Isolation

Delivery report. Branch `codex/phase-0-stabilization`. Nothing in this phase was committed, pushed, or deployed — see [§ Confirmations](#confirmations).

---

## 1. Final Decision

Phase 8 asks for role-based, store-scoped isolation: Global Admin / Organization
Admin (Store Owner) / Store Admin / Analyst / Viewer, atomic store creation +
owner assignment + invitation, backend-enforced scoping that never trusts a
client-supplied `organization_id`/`store_id`/role, and cross-scope audit
logging.

That architecture was **already built**, across Phase 1 (tenant foundation),
Phase 2 (store data isolation), Phase 4 (My Stores UI), Phase 5/6
(organization users & store permissions) and Phase 7 (audit trail) — all
present in this branch's working tree, mostly uncommitted. This phase's real
work was therefore an audit against the spec rather than a build from zero,
and it found **one genuine gap**: two frontend pages under-permissioned
relative to what the backend already allowed, which is fixed below.

## 2. Role Model — Spec to Implementation Mapping

The spec names five roles; the implementation expresses them as a two-level,
backend-verified role system (`app/core/constants.py::UserRole`,
`app/models/tenant.py`):

| Spec role | Implementation |
|---|---|
| Global Admin | `User.role == "admin"` |
| Organization Admin / Store Owner | `OrganizationMembership.role == "admin"` (implicit admin on every store in that org — see `get_store_tenant_context`/`require_store_tenant_admin` in `app/api/deps.py`) |
| Store Admin | `StoreMembership.role == "admin"` (scoped to that store only) |
| Analyst | `StoreMembership.role == "analyst"` |
| Viewer | `StoreMembership.role == "viewer"` (or `OrganizationMembership.role == "viewer"` for org-level read-only) |

This is a faithful mapping: an Organization Admin *is* the "Store Owner" of
every store under their organization; a Store Admin is scoped to just the
stores they hold an explicit `StoreMembership` on.

## 3. What Was Already In Place

- **Store Creation Flow (spec steps 1–7)** — `POST /organizations`,
  `POST /organizations/{id}/stores`, and `POST /organizations/{id}/users`
  (`app/api/routes/organization_users.py::add_organization_user`) together
  implement: org creation → store creation → atomic org-membership +
  store-membership grant for the assigned owner, in one transaction → a
  secure invitation (`app/services/invitation_service.py`) → the owner sets
  their own password via `POST /invitations/{token}/accept` → `/auth/me`
  returns only that user's active organizations/stores from then on.
- **Backend never trusts client-supplied scope** — `get_tenant_context`,
  `get_store_tenant_context`, and `get_request_store_context`
  (`app/api/deps.py`) always re-resolve `organization_id`/`store_id` against
  real, active `OrganizationMembership`/`StoreMembership` rows, regardless of
  what a caller sends in a path param or the `X-Organization-ID`/`X-Store-ID`
  headers. A caller outside their granted scope gets the same
  non-enumerating 404 as a nonexistent resource — it cannot distinguish
  "doesn't exist" from "exists but you can't see it."
- **`cross_scope_access_blocked` auditing** — `_audit_cross_scope_blocked` in
  `app/api/deps.py` records this exact event whenever a header-supplied or
  path-supplied scope doesn't match the caller's real membership.
- **Every data query, export, and import is store-scoped** — via the
  `current_store_id()` contextvar (`app/core/store_scope.py`) set once per
  request by `get_request_store_context` and read by every downstream query
  builder and `app/api/routes/exports.py`.
- **Global Admin store access is itself audited** — `_audit_global_store_access`
  records an `ADMIN_STORE_ACCESS` event whenever a global admin reads a
  store outside their own memberships, matching "All admin store access must
  be audited."
- **Frontend navigation already hid Bosla-internal concepts** —
  `RequireOrganizationAdmin`/`RequireRole` route guards and `Sidebar.tsx`
  already restricted `/stores` (org/store management), `/settings/users`,
  `/settings/audit-trail`, and `/settings/security-alerts` to Global Admin /
  Organization Admin. There is no separate "manage all organizations"
  superadmin surface to leak in the first place — `/stores`, `/organizations`,
  and `/organizations/{id}/users` already return only what the caller's
  server-verified scope allows.
- **Isolation test coverage already existed** —
  `backend/tests/test_store_isolation.py` (339 lines, cross-org and
  cross-store access-denial cases) and `test_tenant_foundation.py` (359
  lines) from Phase 1/2, plus `test_organization_users.py` covering atomic
  creation, cross-org store-grant rejection (422), and last-admin protection.

## 4. The Gap Found and Fixed

Two frontend pages checked the **global** `user.role` field to decide whether
to show management UI, instead of the caller's role for the *currently
selected store/organization* — under-granting exactly the roles Phase 8
requires to be functional:

- `frontend/src/pages/SettingsPage.tsx` — `isAdmin` was
  `user.role === 'admin'` (global only), hiding status-mapping/mapping-template/
  employee edit controls from Organization Admins and Store Admins even
  though the backend (`require_store_admin` in `app/api/routes/settings.py`)
  already permits them.
- `frontend/src/pages/IntegrationsPage.tsx` — same pattern; `isAdmin` blocked
  Organization Admins and Store Admins from connecting/testing/disconnecting
  integrations, though the backend (`require_store_writer` in
  `app/api/routes/integrations.py`) already permits store-scoped admins.
- Both routes were further gated in `App.tsx` by `RequireOrganizationAdmin`,
  which excludes pure Store Admins (a `StoreMembership.role == "admin"` user
  with no organization-level admin membership) from even loading the page —
  so a Store Admin, a role the spec explicitly defines as managing "assigned
  stores," had no way to reach Store Settings or Store Integrations for the
  store they administer.
- `Sidebar.tsx` matched this over-restriction: the `/settings` and
  `/settings/integrations` nav items were hidden from Store Admins.

**Fix**: added `frontend/src/routes/RequireStoreAdmin.tsx`, a route guard
that allows Global Admin, Organization Admin (of the selected org), or Store
Admin (`store.access_role === 'admin'` for the selected store) — the same
scope `require_store_admin`/`require_store_writer` grant server-side. Wired
it onto the `/settings` and `/settings/integrations` routes in `App.tsx`,
updated `Sidebar.tsx`'s nav filter to match, and changed the `isAdmin` checks
in `SettingsPage.tsx` and `IntegrationsPage.tsx` to read the store/org-scoped
role instead of the global one. Analyst and Viewer remain excluded from
these edit surfaces, per spec ("Analyst... cannot manage... sensitive
settings").

This is a UI-only fix — the backend was already correctly scoped; it simply
wasn't reachable through the UI for two of the five roles.

## 5. Verification

- **Backend, scoped**: `test_store_isolation.py`, `test_tenant_foundation.py`,
  `test_organization_users.py`, `test_my_stores.py`, `test_invitations.py`,
  `test_users_admin.py` — **51 passed**, 0 failed (SQLite; confirms the
  pre-existing isolation guarantees this phase relies on).
- **Backend, full suite** (`pytest`, SQLite): **364 collected — 353 passed,
  11 skipped, 0 failed.** The 11 skips are `test_postgres_parity.py`,
  correctly gated on `BOSLA_PG_URL` (unset in this environment — same
  PostgreSQL-access constraint recorded in every prior phase's report).
  First full run surfaced **two failures unrelated to this phase's frontend
  changes**: `test_migrations.py::test_upgrade_from_0016_backfills_default_store`
  and `::test_upgrade_from_0017_adds_ga4_oauth_hardening` both hardcoded the
  expected post-upgrade head revision as `"0022_audit_security_monitoring"`,
  which went stale the moment migration `0023_store_settings` (already part
  of this branch's uncommitted work) became the real head. Fixed by updating
  both assertions to `"0023_store_settings"` — a test-only correction, no
  migration or application code changed. Full suite is green after the fix.
- **Frontend type-check** (`tsc --noEmit`): clean, no errors, on the full
  project including the new/edited files.
- **Frontend lint** (`eslint`) on the five changed files: clean.
- **Frontend test suite** (`vitest run`): **14 test files, 83 tests — all
  passed, 0 failed.** First run had 1 failure:
  `organization-users-page.test.tsx:79` used
  `getByRole('option', { name: 'analyst' })`, ambiguous because
  `UsersPage.tsx` renders two `<select>` elements that both offer an
  "analyst" option (the quick-assign role picker and the per-store role
  picker). Neither element was new — this predates this session. Fixed by
  switching to `getAllByRole(...).length` (the test only ever asserted the
  option's existence, not which select it lived in).
- **Live verification in a running dev server**: started the `backend`
  (port 8010) and `frontend` (port 5173, pointed at 8010 — see
  [§ Dev Server Fix](#dev-server-fix)) configs from `.claude/launch.json`,
  created a throwaway organization/store/user with a pure Store Admin
  membership (`StoreMembership.role == "admin"`, no organization-level
  admin), logged in as that user, and confirmed: `/settings` and
  `/settings/integrations` now load with edit controls visible (the exact
  gap from § 4), while `/settings/users` (organization-wide) still correctly
  redirects them to `/dashboard`. The throwaway org/store/user was cleaned
  up after verification.

## Dev Server Fix

Starting `backend` (8010) + `frontend` (5173) from `.claude/launch.json` for
live verification surfaced two pre-existing local dev-config mismatches,
unrelated to this phase's code but blocking any manual check in a browser:

- `frontend/.env` hardcodes `VITE_API_BASE_URL=http://localhost:8000/api`.
  `src/api/client.ts` uses that value directly as the axios `baseURL`
  (bypassing Vite's own dev-server proxy entirely), so every API call went
  to port 8000 regardless of which backend port was actually running —
  nothing listens there in this setup (`backend` runs on 8010).
- `backend/.env`'s `BACKEND_CORS_ORIGINS` only allowlists `localhost:5173`.

Fixed by editing `.claude/launch.json` (not `.env`, to avoid touching
committed-adjacent config): both the `frontend` and `frontend-alt` entries
now also `set VITE_API_BASE_URL=http://localhost:8010/api` before starting
Vite, so real API calls reach the running backend and land inside the
CORS-approved `5173` origin. No application code changed.

## Real-Account Scope Correction

While verifying in the browser, you flagged that two real accounts in the
local dev database — `edara@koon.sa` ("Elshewy") and `ahmed.elshewy@koon.sa`
("الشيوي") — were seeing both stores (`purple` and `ish7en`) and the
organization-wide Users/Integrations pages, when they were meant to be
scoped to `ish7en` only. This was correct behavior for the role they
actually held: both had `OrganizationMembership.role == "admin"` on the
"Bosla" organization, which by design grants implicit admin access to every
store in that org — a data/role-assignment issue, not a code bug.

Per your direction, corrected both accounts directly in the local dev
database (`backend/bosla_dev.db`), mirroring exactly what
`organization_users.py::update_organization_user` does server-side —
membership role changes, revoked active refresh sessions — plus an
`AuditService.record()` entry per change for traceability:

- `edara@koon.sa`: organization role `admin → viewer`; `purple`
  `StoreMembership` deactivated; `ish7en` `StoreMembership` role
  `admin → viewer`.
- `ahmed.elshewy@koon.sa`: organization role `admin → viewer`; `ish7en`
  `StoreMembership` role `admin → viewer`.

Both accounts are now scoped to `ish7en` only, read-only. **Not yet done,
your explicit call**: plain Viewer cannot currently export/download
reports (`require_store_exporter` only allows Analyst/Admin store roles) —
you asked to think it through rather than act; still open.

## 6. Acceptance Criteria — Status

| Criterion | Status |
|---|---|
| Store Owners see only their assigned stores and data | ✅ (`/auth/me`, `get_request_store_context`) |
| Bosla internal pages hidden and inaccessible | ✅ (no such page existed to leak; nav + route guards already scoped) |
| Store creation and owner assignment are atomic | ✅ (`add_organization_user`, single transaction) |
| Invitation activation works without admin-created passwords | ✅ (`invitation_service`, `POST /invitations/{token}/accept`) |
| Analyst and Viewer permissions work correctly | ✅ (`STORE_ROLE_PERMISSIONS`, `require_store_writer`/`require_store_exporter`) |
| Store Admin can manage their assigned store (settings/integrations) | ✅ **fixed this phase** — was backend-ready, frontend-blocked |
| All sensitive permission changes are audited | ✅ (`audit_tenant_change`, `AuditService.record` on every membership/role mutation) |
| Cross-organization and cross-store isolation tests exist and pass | ✅ (pre-existing, 51/51 green in the scoped run; 353/353 non-skipped green in the full suite) |
| Backend and frontend authorization tests pass | ✅ backend full suite 353 passed/11 skipped/0 failed; frontend 83/83 passed, 0 failed |

## Confirmations

- No git commit was created.
- Nothing was pushed or deployed.
- No external network connection was made or configured.
- Local dev servers (`backend` on 8010, `frontend` on 5173) were started
  and stopped for verification only; not left as a standing deployment.
- Two pre-existing, unrelated test bugs were found and fixed as part of
  getting a clean full-suite baseline (§ 5): the stale migration-head
  assertions in `test_migrations.py`, and the ambiguous option query in
  `organization-users-page.test.tsx`.
- Two real user accounts' organization/store memberships were corrected in
  the local dev database at your explicit direction (§ Real-Account Scope
  Correction) — not a code change, and not applied anywhere but this local
  `bosla_dev.db`.
