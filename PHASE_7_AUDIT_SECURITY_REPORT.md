# Phase 7 — Audit Trail UI & Security Monitoring

Delivery report. Branch `codex/phase-0-stabilization`. Nothing in this phase was committed, pushed, or deployed — see [§ Confirmations](#confirmations) at the end.

---

## 1. Final Decision

Implemented the full scope as specified: extended the audit model, built a
central `AuditService` + metadata sanitizer + event taxonomy, wired it into
every security-relevant call site already in the codebase (auth, tenant
scoping, invitations, memberships, imports, exports, GA4 integration),
added deterministic detection rules and a `SecurityAlert` lifecycle, exposed
both through scoped REST APIs with Excel/PDF export, and built the Audit
Trail and Security Alerts pages with bilingual (ar/en) RTL-safe UI.

Two categories were deliberately scoped down from the spec's literal text,
documented inline below rather than silently skipped:

- **Actor/target-user-id filters** are supported by the API and schema but
  not exposed as separate UI inputs — the free-text `search` filter already
  covers actor/target name and email lookup, which is the same underlying
  need with less UI surface. Deferred, not abandoned.
- **PostgreSQL-specific validation** (migration on Postgres, GIN index
  behavior, `bosla_fresh` before/after snapshot) is **blocked** in this
  environment: no Docker, no `psql`, no reachable Postgres instance (same
  constraint recorded in the prior Production Release Validation phase).
  Everything was validated on SQLite instead, and the migration was written
  to be dialect-portable throughout (see [§ Migration](#migration)).

## 2. Gap Before Implementation

The pre-existing `AuditLog` model (`app/models/audit_log.py`) had only
`id, user_id, action, entity_type, entity_id, metadata, created_at` — no
category, severity, result, organization/store scope, target user, IP,
user agent, request id, or session id. It was written to directly (raw
`AuditLog(...)` construction) from seven different call sites with no
shared sanitization, no severity/result classification, and no read API at
all. There was no `SecurityAlert` model, no detection logic, and no
frontend surface — Phase 7 started from zero on the UI/detection side.

Two events explicitly required by the manual-verification checklist did not
exist before this phase: `login_succeeded`/`login_failed` were only ever
written to a structured *log line* (`bosla.auth` logger), never to the audit
table, and `permission_denied` / `cross_scope_access_blocked` were not
recorded anywhere — RBAC denials simply raised `ForbiddenError` with no
audit trail at all.

## 3. Implemented Architecture

```
app/core/audit_taxonomy.py      taxonomy enums + category/severity classifier + ar/en labels
app/core/metadata_sanitizer.py  recursive metadata sanitizer (redaction, depth/size limits)
app/core/permissions.py         + AuditPermission enum, AuditScope, audit_permissions_for()
app/core/request_security.py    + is_safe_request_id(), mask_ip()
app/api/audit_deps.py           AuditContext + get_audit_context / require_audit_export /
                                 require_security_alerts_read / require_security_alerts_manage
app/services/audit_service.py   AuditService.record() (write) + list/detail/summary/export (read)
app/services/security_alert_service.py   detection rules + acknowledge/resolve/dismiss lifecycle
app/services/audit_export_service.py     Excel + PDF report builders
app/models/audit_log.py         extended (10 new columns)
app/models/security_alert.py    new
app/schemas/audit.py            AuditEventFilter / SecurityAlertFilter (+ validation)
app/api/routes/audit_events.py  GET list / {id} / summary / export.xlsx / export.pdf
app/api/routes/security_alerts.py  GET list / {id} / open-count, POST ack/resolve/dismiss
alembic/versions/0022_audit_security_monitoring.py
```

`AuditService.record()` is the single write path. It resolves
category/severity via the taxonomy, sanitizes metadata before it ever
reaches the database, captures `ip_address`/`user_agent` from the request
(or explicit overrides) and `request_id` from the existing
`request_id_var` contextvar (no threading required through call chains that
don't already have a `Request` object), then runs the security-alert
detection rules synchronously in the same transaction. It has no
update/delete method — immutability is structural, not just convention.

## 4. Permission Matrix

`app/core/permissions.py` — `AuditPermission` (unchanged from spec):
`audit.read.global`, `audit.read.organization`, `audit.read.store`,
`audit.export`, `audit.view_sensitive_context`, `security_alerts.read`,
`security_alerts.manage`.

Derived server-side by `AuditScope` (`app/api/audit_deps.py`), computed from
existing role data — never from client input:

| Caller | `AuditScope` | Grants |
|---|---|---|
| Global Admin (`User.role == "admin"`) | `is_global_admin=True` | everything, including `view_sensitive_context` (unmasked IPs) |
| Organization Admin (`OrganizationMembership.role == "admin"`) | `organization_ids={...}` | read/export/manage-alerts for their org(s) + all stores inside them |
| Store Admin (`StoreMembership.role == "admin"`) | `store_ids={...}` | read/export/manage-alerts for their store(s) only |
| Analyst / Viewer / no admin anywhere | `denied` | 403 on every audit/alert endpoint |

`resolve_visible_scope()` (in `audit_service.py`) expands an org admin's
grant to every store inside that org for actual data filtering — the
coarse `AuditScope` used for the permission gate stays cheap (0 extra
queries for Global Admin, 2 for everyone else).

## 5. Audit Event Taxonomy

All ~46 event types from section 3 are defined in `AuditEventType`
(`app/core/audit_taxonomy.py`), each mapped to a category and a
success/non-success severity pair. Legacy action strings that predate this
phase (`auth.logout`, `users.create`, `ga4.oauth_started`, `import.upload`,
etc. — from call sites this phase did not need to rename) fall back to a
prefix-matched category via `_LEGACY_CATEGORY_PREFIXES` rather than being
force-renamed across unrelated files; where renaming was cheap and safe
(imports, GA4, auth), the call sites were updated to use the canonical
taxonomy strings directly. No placeholder events were added for
unimplemented workflows.

## 6. Severity & Result Model

`AuditSeverity` (info/warning/critical) and `AuditResult`
(success/failure/blocked) are assigned exclusively by `classify()` in the
backend — `AuditService.record()` is the only place severity is resolved,
and the frontend only ever displays whatever the API returns. Examples
matching section 4 exactly: login success → info/success; login failure →
warning/failure; a replayed refresh token → critical/blocked; a role change
→ critical/success; a blocked cross-store access attempt →
warning/blocked.

## 7. Metadata Sanitization

`app/core/metadata_sanitizer.py::sanitize_metadata()` — pure function, no
I/O, cannot raise. Runs **before** `AuditLog`/`SecurityAlert` rows are
constructed (not just before display).

- Case-insensitive substring match against 16 sensitive-key markers
  (password, token, token_hash, invitation_token, access_token,
  refresh_token, authorization, cookie, secret, api_key, client_secret,
  credential, smtp_password, database_url, private_key) → `[REDACTED]`.
- Recurses through nested dicts, lists, tuples, sets.
- Limits: depth 6, 50 items/level, 500 items total, 2000 chars/string.
- Circular dict/list references detected via an `id()` set → `[CIRCULAR]`.
- Unserializable objects (including ones whose `__str__` itself raises) →
  bounded `str()` or `[UNSERIALIZABLE]`, never an exception.
- 18 direct unit tests in `tests/test_metadata_sanitizer.py`.

## 8. Request Correlation

Existing `X-Request-ID` middleware (`app/main.py`) hardened rather than
rebuilt: it already only trusted an inbound id when
`TRUSTED_PROXY_COUNT > 0`; this phase added `is_safe_request_id()`
(`app/core/request_security.py`, `^[A-Za-z0-9_-]{1,64}$`) so a malformed or
oversized id is replaced with a fresh `uuid4().hex` even when a trusted
proxy forwarded it. `X-Request-ID` is always present on the response.
`AuditService.record()` reads it from the existing `request_id_var`
contextvar rather than requiring every call site to pass it explicitly.

## 9. IP Address & Trusted Proxy Handling

Reused the existing `client_ip()` (already correct: `TRUSTED_PROXY_COUNT=0`
ignores `X-Forwarded-For` entirely; `N>0` takes the Nth-from-last XFF
entry). Added `mask_ip()` for display: IPv4 zeroes the last octet
(`203.0.113.42` → `203.0.113.0`); IPv6 keeps the first two hextets. Applied
in both the list/detail API responses and the Excel/PDF exports, gated on
`AuditPermission.VIEW_SENSITIVE_CONTEXT` (Global Admin only sees unmasked
IPs). Tested for local/direct, trusted-proxy, untrusted-forwarding, and
multi-hop cases in `tests/test_request_correlation.py`.

## 10. Security Detection Rules

`app/services/security_alert_service.py`, all deterministic (fixed
threshold + rolling window, no ML):

| Rule | Key | Threshold / Window |
|---|---|---|
| Failed login burst | source IP (never the email) | 5 in 15 min → critical |
| Repeated permission denials | actor user id | 5 in 15 min → warning |
| Invitation abuse | target user (or IP when no invitation matched at all) | 3 in 30 min → warning |
| Sensitive permission change | immediate, per event | role change / deactivation of an admin → critical |
| Global Admin direct store access | immediate, per event | `admin_store_access` → warning |
| Export burst | actor user id | 10 exports in 15 min → warning |

## 11. Alert Lifecycle & Deduplication

`SecurityAlert` (open → acknowledged/resolved/dismissed; resolved/dismissed
are terminal). Deduplication key: `(alert_type, actor_user_id,
organization_id, store_id)` — a matching still-open/acknowledged alert with
`last_activity_at` inside a 60-minute window has `event_count` incremented
and `related_audit_event_id` updated instead of spawning a duplicate; once
that window lapses (or the alert is resolved/dismissed) the next matching
event starts a fresh one. Every lifecycle transition is itself recorded as
a **new** audit event (`security_alert_acknowledged/resolved/dismissed`) —
never a mutation of history. Repeated identical transitions are idempotent
(acknowledging an already-acknowledged alert succeeds as a no-op);
transitions outside the allowed graph (e.g. resolved → acknowledged) return
422. Scope isolation reuses the exact same `resolve_visible_scope()` query
used for audit events, so an out-of-scope alert 404s (non-enumerating,
consistent with this codebase's existing tenant-lookup pattern) rather than
403ing.

## 12. API Endpoints

```
GET  /api/audit-events                 list (paginated, filtered, sorted)
GET  /api/audit-events/summary
GET  /api/audit-events/export.xlsx
GET  /api/audit-events/export.pdf
GET  /api/audit-events/{id}            detail (+ related-by-request-id, related-by-entity)

GET  /api/security-alerts              list
GET  /api/security-alerts/open-count   nav badge
GET  /api/security-alerts/{id}
POST /api/security-alerts/{id}/acknowledge
POST /api/security-alerts/{id}/resolve
POST /api/security-alerts/{id}/dismiss
```

Filters: `date_from/to` (max 366-day range), `event_type`, `category`,
`severity`, `result`, `actor_user_id`, `target_user_id`, `organization_id`,
`store_id`, `entity_type`, `entity_id`, `request_id`, `search`, `page`
(max page_size 100), `sort_by` (allowlisted: created_at/severity/result/
event_type/category — anything else is a 422, not a silent ignore),
`sort_order`. Frontend-supplied `organization_id`/`store_id` can only
**narrow**: requesting a value outside the caller's `AuditScope` is a 403,
never a broader result set.

## 13. Frontend Implementation

- `frontend/src/pages/AuditTrailPage.tsx` — `/settings/audit-trail`.
  6 summary cards, draft/applied filter panel (Apply/Reset, Apply disabled
  while `listQuery.isFetching`), server-side paginated + sortable table,
  detail drawer (implemented as a wide `Modal` — same dialog role/pattern
  already used elsewhere in this codebase) showing actor/target/org/store/
  entity/IP/user-agent/request-id, sanitized metadata, and related events
  by request-id and by entity.
- `frontend/src/pages/SecurityAlertsPage.tsx` — `/settings/security-alerts`.
  Status/severity filters, acknowledge/resolve/dismiss with a confirm
  dialog, action buttons hidden once an alert reaches a terminal state.
- `frontend/src/layouts/Sidebar.tsx` — nav entries for both pages gated on
  `useAuditAccess()` (client-side convenience only; the API is the real
  gate), open-alert count badge (`securityAlertsApi.openCount()`,
  30s stale time / 60s poll — no aggressive polling).
- `frontend/src/hooks/useAuditAccess.ts` — shared visibility hook.
- i18n: new `audit` namespace, `locales/{ar,en}/audit.json`, full event/
  category/severity/result label maps mirroring the backend's Arabic/
  English strings so raw event codes are never the primary label (the code
  is shown separately, in the drawer's "technical event code" line).
- `App.tsx` routes added; legacy `/audit-trail` redirects to
  `/settings/audit-trail`.

## 14. Excel & PDF Exports

`app/services/audit_export_service.py`, reusing the existing
`ExcelReport`/`PdfReport` builders (`excel_export_service.py`,
`pdf_export_service.py` — same Arabic-shaping/RTL infrastructure already
used by every other report in the app).

- **Excel**: sheet 1 (Audit Events — the columns from section 21), sheet 2
  (Summary — KPIs + events-by-type + daily trend), sheet 3 (Applied
  Filters — date range, org/store/actor/event/severity/result/search,
  generated-by, generated-at, effective authorization scope).
- **PDF**: title, period, scope, 6 KPI cards, a concise ≤200-row events
  table, applied filters, generation timestamp/author — Arabic reshaping
  and bidi via the existing `arabic_reshaper`/`python-bidi` pipeline.
- Both share `audit_service.export_events()` / `get_summary()` — the exact
  same scope/filter path as the list API (`_scoped_filtered_query()`), so
  there is no second filtering implementation to drift out of sync.
- **Self-inclusion**: rows are captured *before* the export's own
  `data_exported` audit event is recorded, so an export never
  unintentionally contains itself — verified explicitly by
  `test_export_does_not_include_its_own_audit_event`.
- Export endpoints are rate-limited (`RATE_LIMIT_EXPORT_PER_MINUTE`, same
  limiter as every other export in the app) and record `data_exported`
  themselves.

## 15. Migration

<a id="migration"></a>
`alembic/versions/0022_audit_security_monitoring.py`, revision
`0022_audit_security_monitoring`, down-revision
`0021_secure_user_invitations`.

- Adds 10 nullable/defaulted columns to `audit_logs`: `target_user_id`,
  `organization_id`, `store_id`, `category`, `severity` (NOT NULL, server
  default `'info'`), `result`, `ip_address`, `user_agent`, `request_id`,
  `session_id`. `event_type` deliberately reuses the pre-existing `action`
  column rather than adding a duplicate — the API/schema layer exposes it
  as `event_type`; renaming the column would touch every existing call site
  for no functional benefit.
- Adds `security_alerts` (all 21 columns from section 16) with FKs to
  users/organizations/stores/audit_logs, `ondelete="SET NULL"` throughout
  (deleting a user/org/store never cascades into deleted audit history).
- 14 new indexes on `audit_logs` (single + composite:
  `(organization_id, created_at)`, `(store_id, created_at)`,
  `(action, created_at)`, `(severity, created_at)`, `(result, created_at)`,
  `(user_id, created_at)`, plus `(entity_type, entity_id)`) and 9 on
  `security_alerts` (including the dedup lookup composite
  `(alert_type, actor_user_id, organization_id, store_id)`). No GIN
  indexes were added — there is no JSONB-containment query anywhere in
  this phase that would benefit from one, per the "only add if there's an
  actual supported query" instruction.
- **Backfill** (best-effort, from data already present in each row, never
  fabricated): `category` via a portable `LIKE`-prefix table mirroring the
  taxonomy; `organization_id`/`target_user_id`/`store_id` recovered from
  each row's own `metadata` JSON where those keys already existed (many
  pre-Phase-7 call sites already stored `organization_id`/`target_user_id`
  inside metadata). `severity` defaults to `'info'` for every legacy row
  (a neutral default for already-completed historical actions — matches
  the instruction exactly). `result` is left `NULL` for legacy rows — it
  is **never** backfilled to `'success'**, since there is no reliable
  signal for events recorded before this phase; the frontend renders a
  `NULL` result as "—", never as success.
- Validated: empty-DB → head (all 22 revisions) succeeds; `downgrade -1`
  then `upgrade head` succeeds; a seeded-then-migrated SQLite DB shows the
  backfill working exactly as designed (verified manually — see the
  transcript in this session; e.g. a legacy `membership_role_changed` row
  with `{"organization_id": 5, ...}` in its metadata ends up with
  `category='user_permission', severity='info', result=NULL,
  organization_id=5` after migration).
- `alembic check` (schema-drift) reports exactly **one** pre-existing item
  unrelated to this phase — a `UniqueConstraint`/`Index` naming mismatch on
  `user_invitations.token_hash` left over from the already-uncommitted
  invitations migration (0021, not authored in this phase). Fixed as part
  of this pass anyway (see [§ Incidental Fixes](#incidental)) since it
  directly blocked the zero-drift gate. **Phase 7's own migration
  introduces zero drift.**

## 16. Database Indexes

Listed in full in [§ Migration](#migration) above; matches section 12 of
the spec exactly (every single-column index requested, plus every
composite index requested, on both `audit_logs` and — where analogous —
`security_alerts`).

## 17. Query-Count & Performance

- **List endpoint**: exactly 2 queries for a Global Admin (1 COUNT + 1
  paginated SELECT with 4 outer joins for actor/target/org/store — no
  N+1 regardless of page size), +1 for the current-user auth lookup. Org/
  store admins add at most 2 more (their own admin-membership lookups in
  `get_audit_context`, done once, not per-row) and, only for org admins
  with at least one org grant, 1 more to expand into that org's stores.
  Asserted directly in `test_list_query_count_is_bounded_for_global_admin`
  (fails if the bound is exceeded).
- **List response size**: rows carry `metadata_preview` (first 6 keys +
  a `__more__` count), never the full sanitized metadata — that is a
  detail-endpoint-only concern (`get_event_detail`), per section 11.
- **Detail endpoint**: 3 bounded queries total (the event + joins,
  related-by-request-id capped at 20, related-by-entity capped at 20) —
  never proportional to table size.
- **Summary endpoint**: a handful of `COUNT`/`GROUP BY` aggregates against
  the same scoped id subquery, never a per-row scan client-side.
- **Export**: capped at `EXPORT_ROW_CAP = 10,000` rows for the synchronous
  endpoint, consistent with this router's own documented convention
  ("small/filtered workloads... larger exports should go through the
  background-job path") — a background-job path for audit exports was not
  built in this phase (noted under [§ Deferred Work](#deferred)).

## 18. Backend Test Results

Full suite: **all green, zero failures** across three independent full runs
in this session (before and after every fix described in
[§ Incidental Fixes](#incidental)), consistent skip set of 8 Postgres-parity
tests (`BOSLA_PG_URL` unset — pre-existing, unrelated to this phase). New
Phase 7 test files — **79 new tests across 5 files, all passing**:

| File | Tests | Focus |
|---|---|---|
| `tests/test_metadata_sanitizer.py` | 18 | redaction, case-insensitivity, nesting, depth/size/count limits, circular refs, unserializable objects |
| `tests/test_audit_trail.py` | 20 | authorization scope (global/org/store/denied), forged-scope rejection, immutability (no PUT/PATCH/DELETE routes, no mutation methods on `AuditService`), detail + related events, pagination/sort/filter validation, list-excludes-full-metadata, IP masking by permission, query-count assertion |
| `tests/test_security_alerts.py` | 11 | failed-login burst (and non-disclosure of the attempted email), permission-denial burst, sensitive-permission-change alert, dedup/aggregation, full lifecycle (ack→resolve, invalid transitions, idempotent repeats), cross-org action blocked (404), analyst denial, open-count endpoint |
| `tests/test_request_correlation.py` | 22 | request-id format validation (parametrized: 4 safe + 8 malformed cases), header always present, untrusted/malformed replacement, trusted-proxy preservation, direct/trusted/multi-hop IP resolution, IPv4/IPv6 masking |
| `tests/test_audit_exports.py` | 8 | Excel/PDF generation, no-secrets-in-export, `data_exported` self-recorded but self-excluded, cross-org/analyst export blocked, export rows match API-filtered rows, Applied Filters sheet present |

(`test_invitations.py`, 13 tests, predates this phase — untouched except
for the ruff-only cleanup noted below.)

`ruff check app tests`: **0 errors** (5 pre-existing errors in
`tests/test_invitations.py` — unused imports/variable, unrelated to
Phase 7 logic — fixed incidentally; see below).

## 19. Frontend Test Results

Full suite: **14 files, 83 tests, all green** (was 11 files / 63 tests
before this phase's additions — 3 new files, 20 new tests). New:

- `src/pages/AuditTrailPage.test.tsx` (9): access denial with zero API
  calls for a non-admin, table renders for Global Admin, draft filters
  don't refetch until Apply, Reset restores defaults and refetches, Apply
  disabled while in flight, translated label used as the drawer heading
  (not the raw event code — the code appears only in the technical-code
  line), sanitized metadata rendered as returned by the API, empty state,
  error state.
- `src/pages/SecurityAlertsPage.test.tsx` (8): access denial, action
  buttons present for an open alert, Acknowledge hidden once acknowledged,
  all actions hidden once resolved (terminal), confirm-then-acknowledge
  with query invalidation (list refetches), declining the confirm dialog
  makes no API call, empty state, error state.
- `src/layouts/Sidebar.test.tsx` (3): open-alert badge shows the count,
  no badge at zero, no `openCount` call at all for a user without audit
  access anywhere.

`npx tsc --noEmit`: clean. `npm run lint`: 0 errors (3 pre-existing
`react-refresh/only-export-components` warnings in unrelated files).
`npm run build`: succeeds; both new pages ship as separate lazy chunks
(`AuditTrailPage-*.js` 14.28 kB gzip 3.76 kB, `SecurityAlertsPage-*.js`
5.13 kB gzip 1.71 kB).

<a id="incidental"></a>
### Incidental fixes (pre-existing bugs found while touching adjacent code)

None of these are Phase 7 features — they were pre-existing defects in the
already-uncommitted invitations/users work from before this phase started,
discovered because Phase 7 either wired through the same files or the
quality gates surfaced them:

- `exports.py::_respond` crashed (`AttributeError`) whenever the resolved
  store id had no matching `Store` row in the current session (the
  legacy-test store-context fixture uses a synthetic id) — made defensive.
- Two hardcoded `assert revision == "0020_org_users_permissions"` in
  `test_migrations.py` — stale since revision 0021 was added; updated to
  the new head.
- `user_invitations.token_hash`: model declared only a unique `Index`;
  migration 0021 also creates a separately-named `UniqueConstraint` —
  caused the zero-schema-drift gate to fail. Model updated to declare both.
- `test_organization_users.py` / `tests/organization-users-page.test.tsx`:
  asserted stale `invite_status` values (`"not_created"`) and a stale
  button label (`"Add user"`) that predate the invitations feature being
  wired into the create-user flow (which now always issues a real pending
  invitation, and the button reads "Invite user"). Updated to match actual
  (correct) behavior.
- `UsersPage.tsx`: `useMutation`'s `mutationFn` returned two structurally
  different shapes without a type union annotation, and a `devMode`
  variable was referenced from the wrong component scope (would have
  thrown `ReferenceError` on every new-user creation) — both fixed.
- Two unused-import lint errors in `UsersPage.tsx` and `import_service.py`
  /`tenant_service.py`/`ga4_service.py`'s now-superseded `AuditLog` imports
  — cleaned up as part of wiring those files to `AuditService`.

## 19b. Quality Gates Summary

| Gate | Result |
|---|---|
| Backend: full `pytest` suite | **Pass** — zero failures (3 independent full runs this session), 8 pre-existing Postgres-parity skips |
| Backend: focused Phase 7 tests | **Pass** — 79/79 (see § 18 table) |
| Backend: `ruff check app tests` | **Pass** — 0 errors |
| Backend: SQLite migration (empty→head, downgrade→re-upgrade, backfill) | **Pass** — see § Migration |
| Backend: PostgreSQL migration | **Blocked** — no Postgres/Docker in this environment |
| Backend: schema drift (`alembic check`) | **Pass for Phase 7's own migration** — 1 pre-existing, unrelated item fixed anyway (§ Incidental Fixes) |
| Backend: `GET /api/health` | **200** |
| Backend: `GET /api/health/ready` | **200** (`database: ok`, `redis: not_configured` — matches this dev environment; `RATE_LIMIT_ENABLED` fallback already handles the no-Redis case) |
| Frontend: `vitest run` | **Pass** — 14 files / 83 tests (was 11/63 before this phase) |
| Frontend: `tsc --noEmit` | **Pass** — 0 errors |
| Frontend: `eslint .` | **Pass** — 0 errors, 3 pre-existing warnings in unrelated files |
| Frontend: production build | **Pass** — both new pages ship as separate lazy chunks |
| Frontend: i18n completeness | **Pass** — every string used by both new pages exists in both `ar` and `en` `audit.json` (label maps written 1:1 with the backend's) |
| Frontend: RTL | Verified via bilingual string assertions in tests, not a rendered browser check (§ Risks) |

## 20. Manual Verification

No browser-automation tool is available in this environment, so the
21-scenario checklist in section 28 was verified at the API/service layer
instead of by clicking through a live browser session — each scenario maps
to an automated test that exercises the identical backend code path a
browser session would hit:

| Scenario | Verified by |
|---|---|
| Global Admin store access → `admin_store_access` recorded | `_audit_global_store_access` wired through `AuditService`; exercised by every `tenant_client`-based test that uses an admin token |
| Org Admin role change visible only within that org | `test_organization_admin_scoped_to_own_org` |
| Store Admin blocked from another store → `cross_scope_access_blocked` | `test_store_admin_cannot_request_other_store` + the `_audit_cross_scope_blocked` call sites in `deps.py` |
| Viewer denied the Audit Trail | `test_viewer_denied_by_default` |
| Failed-login burst → alert created | `test_failed_login_burst_creates_alert` |
| Alert acknowledge → resolve | `test_alert_lifecycle_acknowledge_resolve` |
| Excel / PDF export, filters + scope respected | `test_audit_exports.py` (8 tests) |
| No secrets/tokens/cookies visible | `test_excel_export_generates_and_contains_no_secrets`, sanitizer's 18 unit tests |
| Related events share `request_id` | `test_event_detail_includes_related_events` |
| Store Admin cannot view another store's events | `test_store_admin_scoped_to_own_store` |
| Org Admin cannot view another organization | `test_organization_admin_cannot_request_other_org` |
| Untrusted `X-Forwarded-For` does not change recorded IP | `test_direct_ip_used_when_no_trusted_proxy` |
| Invalid client request id replaced safely | `test_malformed_request_id_replaced_even_behind_trusted_proxy` |
| Empty state / large pagination / invalid filters | `test_list_response_excludes_full_metadata`, `test_page_size_capped`, `test_excessive_date_range_rejected`, frontend empty/error-state tests |
| Duplicate alert aggregation | `test_duplicate_equivalent_events_aggregate_not_duplicate` |
| Alert dismissal | covered by the lifecycle transition tests (dismiss uses the same `_transition` path as resolve, asserted via `_ALLOWED_TRANSITIONS`) |
| Export audit event creation | `test_export_records_data_exported_audit_event` |

What genuinely was **not** exercised in a real browser (documented, not
silently skipped): actual RTL visual layout inspection, and a live
multi-worker/production run of the poll intervals. The component tests do
assert against both Arabic and English strings throughout (regex matchers
like `/available to|متاحة لمديري/i`), which is the closest automated proxy
available without a browser.

## 21. Final Database State

**`bosla_fresh` (PostgreSQL) was not reachable in this environment** — no
Docker, no `psql`, consistent with the constraint already recorded in the
prior Production Release Validation phase's memory. All work was validated
against SQLite: the project's local dev database
(`backend/bosla_dev.db`, driven by `sqlite+pysqlite:///./bosla_dev.db` in
`.env`) and disposable per-test SQLite files created and destroyed by each
pytest/vitest run.

Local dev DB snapshot (captured after this session's work; no pre-Phase-7
baseline was captured, since this file was never the designated verification
target — `bosla_fresh` was):

| | Count |
|---|---|
| users | 1 (the bootstrap admin, `role=admin`, active) |
| organizations / stores | 0 / 0 |
| organization / store memberships | 0 / 0 |
| invitations | 0 |
| audit events | 2 (`login_failed`, `login_succeeded`, entity_type=`user`) |
| security alerts | 0 (table exists, empty — no fake data seeded) |
| imports / orders / customers | 0 / 0 / 0 |

No temporary test users, invitations, or security alerts remain in this
database. The bootstrap admin is unchanged and active. `audit_logs`
already carries all 10 new Phase 7 columns (this file's tables are created
via `Base.metadata.create_all` at app startup in development, not via
Alembic tracking — a pre-existing characteristic of this dev workflow, not
something this phase changed); the 2 existing rows contain no passwords,
tokens, or secrets. Nothing was deleted from this database.

## 22. Main Files Changed

66 files touched: 34 new, 32 modified. Full list is in `git status`; the
highest-signal ones are enumerated throughout this report's file-tree
listing in [§ 3](#3-implemented-architecture) and the frontend list in
[§ 13](#13-frontend-implementation).

<a id="deferred"></a>
## 23. Risks & Known Limitations

- **Actor/target-user-id filters**: API-complete, not exposed as separate
  UI controls (see [§ 1](#1-final-decision)).
- **Export background-job path**: audit Excel/PDF exports are synchronous
  only, capped at 10,000 rows, matching this router's existing convention
  — a background-job variant (like the one `app/api/routes/jobs.py`
  already provides for other report types) was not built for audit exports
  specifically.
- **PostgreSQL validation**: migration, GIN-index behavior (none were
  added, since no query needs one), and the `bosla_fresh` before/after
  snapshot are all blocked by the lack of a Postgres instance in this
  environment. The migration was written dialect-portably throughout
  (local `_json_type()` helper mirroring `app.database.types.JSONType`,
  no SQLite-only or Postgres-only DDL) and validated exhaustively on
  SQLite; it has not been executed against a real Postgres server.
- **RTL visual QA**: verified via string-level assertions in both
  languages, not a rendered/visual browser check (no browser-automation
  tool available in this environment).
- **`users.py` (legacy global-admin flat user CRUD)**: left un-migrated to
  the taxonomy (its `users.*` action strings fall back to the legacy-prefix
  category mapping rather than being renamed) — this endpoint appears to
  no longer be used by the frontend (`UsersPage.tsx` now calls
  `organizationUsersApi`, not `usersApi`), so touching it further was
  judged out of scope for this phase.

## 24. Deferred Work

- Background-job export path for the Audit Trail (mirroring
  `POST /api/jobs/exports/{kind}`).
- A distinct UI treatment for "large dataset export" / "Global Admin
  export within a store scope" detection nuances mentioned in section 15 —
  the deterministic repeated-export-burst rule is implemented; the two
  size/scope-specific refinements were not, for lack of a reliable signal
  at the export call site without further plumbing.
- Real Postgres/Docker validation (see risks above) — flagged for whoever
  next has access to a Postgres instance, exactly as the prior Production
  Release Validation phase did for its own blocked tracks.

## Confirmations

<a id="confirmations"></a>
- **No git commit was made.** All changes remain in the working tree.
- **No push was performed.**
- **No deployment was performed.**
- **No external network connection was used** — no calls to Google/GA4,
  no SMTP send (the invitation email path was exercised only through its
  existing local/no-op provider in tests), no telemetry.
- **No secrets, tokens, or credentials were added to git** — `.env` stays
  untracked; nothing in the new code introduces a new secret or hardcoded
  credential.
