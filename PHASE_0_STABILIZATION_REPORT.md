# Phase 0 — Project Stabilization Report

**Project:** Bosla  
**Audit date:** 2026-07-28  
**Scope:** Stabilize the current single-tenant release baseline only. No multi-tenancy implementation was performed.

## A. Executive Decision

**Decision: Ready after committing/stabilizing listed changes.**

The current working tree is not ready to be used as the base of Phase 1 because it contains 68 uncommitted entries: 59 tracked file changes and 9 untracked files. However, the current code state is internally consistent in local validation:

- Backend Ruff passed.
- Backend SQLite suite passed: **233 passed, 8 PostgreSQL-only tests skipped, 0 failed**.
- Frontend suite passed: **50 passed, 0 failed**.
- Frontend lint completed with **0 errors and 3 warnings**.
- TypeScript typecheck passed.
- Production frontend build passed.
- Alembic has one file head: `0015_two_role_permissions`.
- Empty SQLite database upgraded to head successfully.
- Static schema drift against SQLAlchemy metadata is zero on SQLite.
- Upgrade from `0001_initial` to head preserved synthetic test data.
- No Production database, Production credentials, or real customer data were used.

The remaining release blockers are repository stabilization, PostgreSQL 16 parity validation, confirmation of the deployment path after deletion of `render.yaml`, and read-only identification of the Production Alembic revision.

## B. Git State Classification

### Repository identity

- Branch: `main`
- HEAD: `e425c8aaf8b935f55017e94345fcf4cf1b181a86`
- Remote-tracking state: `HEAD`, `main`, and `origin/main` currently point to the same commit.
- Staged changes: none.
- Current state: 59 tracked changed files and 9 untracked files.
- `git diff --check`: passed with no whitespace errors.

### Feature completed — Custom REST integrations

The following files form one full-stack feature. The implementation has API validation, encrypted secret storage, SSRF protections, frontend management UI, and tests. All related local tests passed.

- `backend/app/api/routes/integrations.py`
- `backend/app/core/encryption.py`
- `backend/app/models/integration.py`
- `backend/app/schemas/integrations.py`
- `backend/app/services/integrations_service.py`
- `backend/app/services/custom_api_client.py` — untracked
- `frontend/src/api/endpoints.ts`
- `frontend/src/components/integrations/CustomIntegrationCard.tsx` — untracked
- `frontend/src/components/integrations/CustomIntegrationModal.tsx` — untracked
- `frontend/src/components/integrations/IntegrationCatalogCard.tsx` — untracked
- `frontend/src/components/integrations/ComingSoonCard.tsx` — deleted and superseded by the catalog component
- `frontend/src/pages/IntegrationsPage.tsx`
- `frontend/src/types/index.ts`
- `frontend/src/locales/ar/pages.json`
- `frontend/src/locales/en/pages.json`

Dependencies:

- Requires migration `0014_custom_integrations`.
- Backend services depend on `Integration.encrypted_secret`.
- Frontend types/endpoints/components and translations must be committed with the feature.

### Feature completed — Two-role permissions and user management

This group changes the current operational model to admin/viewer, converts existing lowercase `analyst` rows to `viewer`, makes upload/admin write paths admin-only, and adds user summary counts.

- `backend/app/api/deps.py`
- `backend/app/api/routes/users.py`
- `backend/app/models/user.py`
- `backend/app/schemas/auth.py`
- `frontend/src/App.tsx` — mixed with navigation consolidation
- `frontend/src/layouts/Sidebar.tsx`
- `frontend/src/pages/UsersPage.tsx`
- `frontend/src/stores/auth.ts`

Dependencies:

- Requires migration `0015_two_role_permissions`.
- `0015` must follow `0014` because that is the current Alembic chain.
- Existing code still defines `UserRole.ANALYST` for compatibility, but new account creation accepts only admin/viewer and write dependencies require admin.

### Feature completed — Payment-brand normalization

- `backend/app/services/analytics_service.py`
- `backend/app/services/row_processor.py`
- `backend/app/utils/payment.py`
- `backend/app/utils/dates.py` — comment cleanup only

This group normalizes brand variants during imports and in SQL analytics for legacy rows. Its dedicated SQLite tests passed.

### Feature completed — Navigation and analytics UI consolidation

- `frontend/src/components/charts/Charts.tsx`
- `frontend/src/components/common/Card.tsx`
- `frontend/src/components/common/Modal.tsx`
- `frontend/src/components/common/Toast.tsx`
- `frontend/src/lib/i18n.ts`
- `frontend/src/lib/routeTitles.ts`
- `frontend/src/pages/AnalyticsPage.tsx`
- `frontend/src/pages/DashboardPage.tsx`
- `frontend/src/pages/DataQualityPage.tsx`
- `frontend/src/pages/IncompletePage.tsx`
- `frontend/src/pages/OrdersPage.tsx`
- `frontend/src/pages/SettingsPage.tsx`
- `frontend/src/pages/SuggestionsPage.tsx`

The changes consolidate data quality and suggestions into Analytics tabs, move incomplete orders into Orders, improve chart legends, and adjust shared UI components. Typecheck, tests, and build passed.

### Feature completed — Dependency and dead-code cleanup

- `backend/app/core/exceptions.py`
- `backend/app/schemas/common.py`
- `backend/app/schemas/ga4.py`
- `backend/app/utils/numbers.py`
- `backend/app/utils/text.py`
- `backend/app/repositories/__init__.py` — deleted empty package
- `backend/app/tasks/__init__.py` — deleted empty package
- `backend/requirements.txt`
- `frontend/package.json`
- `frontend/tsconfig.node.json`

Removed dependencies and helpers have no remaining references according to the passing lint, typecheck, test, and build gates.

### Migration

- `backend/alembic/versions/0014_custom_integrations.py` — untracked
- `backend/alembic/versions/0015_two_role_permissions.py` — untracked

### Test

- `backend/tests/test_integrations.py`
- `backend/tests/test_site_analytics.py`
- `backend/tests/test_users_admin.py`
- `backend/tests/test_custom_api_client.py` — untracked
- `backend/tests/test_payment_normalization.py` — untracked
- `frontend/tests/integrations-page.test.tsx`
- `frontend/tests/require-role.test.tsx`

### Deployment / Infrastructure

- `backend/Dockerfile`
- `render.yaml` — deleted; intent still needs owner confirmation

### Documentation

- `README.md`
- `docs/INFRA_VALIDATION_HANDOFF.md`
- `docs/PRODUCTION.md`

The two deployment documents remove claims that `render.yaml` is committed, but other Render-specific operational guidance remains.

### Generated / temporary files

- `backend/package-lock.json` — deleted empty npm lockfile inside the Python backend.
- `frontend/vite.config.d.ts` — deleted generated TypeScript output.
- `frontend/vite.config.js` — deleted generated JavaScript output.
- `package-lock.json` — untracked empty root lockfile; unrelated to the frontend package and should not be committed without an explicit root npm project decision.

### Feature incomplete

No code feature was proven incomplete by local validation. The deployment transition represented by deleting `render.yaml` is incomplete as an operational decision because no replacement deployment manifest or explicit decommission record exists.

### Change with unclear intent

- The deletion of `render.yaml` is technically coherent with the documentation edits, but its business/operational intent cannot be inferred safely.
- The untracked root `package-lock.json` appears generated accidentally, but it was preserved and not deleted.

## C. 0014/0015 Migration Review

### Chain

The discovered chain is linear:

`0013_employees → 0014_custom_integrations → 0015_two_role_permissions`

- `0014` revision: `0014_custom_integrations`
- `0014` down revision: `0013_employees`
- `0015` revision: `0015_two_role_permissions`
- `0015` down revision: `0014_custom_integrations`
- `alembic heads`: one head, `0015_two_role_permissions`
- No merge revision is required.

### Migration 0014

- Adds nullable `integrations.encrypted_secret`.
- Matches the current SQLAlchemy model exactly in the SQLite drift check.
- Required by the current custom integration service.
- Normal Alembic replay is safe because an already recorded revision is not re-applied.
- The raw `upgrade()` operation itself is not independently idempotent: manually replaying it against a schema that already has the column would fail.
- Downgrade drops the column and therefore destroys stored custom-integration secrets. Once Production has data in this column, rollback should use a forward fix or application rollback, not `downgrade` through `0014`.

### Migration 0015

- Data-only migration; it makes no schema changes.
- Converts lowercase `analyst` roles to `viewer`.
- A synthetic `analyst` row was upgraded locally and became `viewer`.
- Repeating `alembic upgrade head` was a successful no-op.
- Its SQL update is outcome-idempotent.
- `downgrade()` is intentionally empty and cannot reconstruct which viewer rows were formerly analysts. This is an irreversible semantic migration and should use a forward fix if role policy changes.
- It only matches lowercase `analyst`; this matches the application enum. Any unexpected role casing in Production should be audited read-only before rollout.

### Coverage and dependencies

- SQLite migration-to-model drift count: `0`.
- No current SQLAlchemy model was found missing from the migrated head schema.
- The working tree migration graph depends on untracked `0014` and `0015`. A clean checkout of current `HEAD` does not contain them.
- The custom integration code depends on untracked `0014`.
- The two-role release behavior depends on untracked `0015` for historical analyst rows.

## D. Deployment and render.yaml Findings

Git history:

- `131ef12` introduced the Render blueprint.
- `e425c8a` also contains a tracked `render.yaml`.
- The file is now deleted only in the working tree.

The last tracked blueprint provisioned:

- PostgreSQL database.
- Redis.
- Backend web service.
- RQ worker.
- Frontend web service.
- Backend readiness health check.

Current `docker-compose.yml` still describes the same five-part topology and runs:

1. `alembic upgrade head`
2. application seed
3. multi-worker API
4. separate RQ worker

Findings:

- Documentation edits deliberately remove statements that `render.yaml` is committed.
- `docs/PRODUCTION.md` still contains Render-specific proxy, metrics, scheduler, and timeout guidance.
- No replacement production deployment manifest was added.
- Therefore the deletion is **plausibly intentional but not sufficiently documented to approve**.

Required decision:

- If Render Blueprint deployment is still active, restore/update `render.yaml` in a dedicated infrastructure change.
- If Render is now configured manually or replaced, commit its deletion separately and document the authoritative deployment process, migration release command, worker command, volumes/object storage, and rollback procedure.

## E. Backend Test Results

All commands used an explicit local SQLite `DATABASE_URL`, a synthetic test secret, no Redis URL, and no Production data.

| Command | Result | Details |
|---|---|---|
| `.venv/Scripts/ruff.exe check app` | Passed | 0 errors |
| `.venv/Scripts/python.exe -m pytest -q -ra` | Passed | 233 passed, 8 skipped, 0 failed |
| `.venv/Scripts/python.exe -m pytest -q tests/test_migrations.py` | Passed | 3 passed |
| `alembic heads` | Passed | One head: `0015_two_role_permissions` |
| `alembic history` | Passed | Linear history through `0015` |
| `alembic upgrade head` on empty SQLite | Passed | All revisions applied |
| `alembic current` on test DB | Passed | `0015_two_role_permissions` |
| Repeated `alembic upgrade head` | Passed | No-op |
| `git diff --check` | Passed | No whitespace errors |

Backend type checking:

- No mypy, pyright, or equivalent backend type-check command is configured in CI.
- Ruff is the configured backend static gate.

PostgreSQL:

- Eight tests in `tests/test_postgres_parity.py` were skipped because `BOSLA_PG_URL` was intentionally unset.
- Docker, a local PostgreSQL server, and `psql` are unavailable in this environment.
- PostgreSQL 16 migration, JSONB, `date_trunc`, and advisory-lock behavior remain mandatory release gates.

## F. Frontend Test and Build Results

| Command | Result | Details |
|---|---|---|
| `npm ci --dry-run --ignore-scripts` | Passed | Lockfile accepted; three removed dependencies identified |
| `npm run lint` | Passed with warnings | 0 errors, 3 warnings |
| `npm run typecheck` | Passed | TypeScript strict check successful |
| `npm run test -- --reporter=verbose` | Passed | 7 files, 50 tests passed |
| `npm run build` | Passed | 2,387 modules transformed; production assets generated |

The production build output is ignored by Git and did not alter the tracked working-tree classification.

## G. Migration and Schema Validation

### Empty database to head

- A new temporary SQLite database upgraded from base to `0015`.
- Final Alembic revision was `0015_two_role_permissions`.
- All 16 model tables were present.
- Schema drift count was zero.

### Historical revision to head

The migration test upgraded a database to `0001_initial`, inserted one synthetic user, upgraded to head, and verified:

- The user row was preserved.
- Later tables were present.
- No test data was lost.

### `0014` to `0015` data conversion

A separate temporary database was upgraded to `0014`, given one synthetic lowercase `analyst` user, then upgraded to head:

- Resulting role: `viewer`.
- Re-running upgrade to head succeeded as a no-op.

### `createdb` versus Alembic

`python -m app.cli createdb` on a new temporary SQLite database produced:

- 16 model tables.
- Zero schema drift against current SQLAlchemy metadata.
- No Alembic revision (`alembic_version` state was absent).

Synthetic `seed` then produced:

- One synthetic admin user.
- 49 status mappings.

Conclusion:

- `createdb` matches current model shape but bypasses migration history.
- It is acceptable only for disposable local/demo databases.
- It must not be used for managed, shared, staging, or Production databases.
- Alembic is the authoritative creation and upgrade path.

## H. Pre-existing Failures

There were no failing tests, lint errors, type errors, migration errors, or build errors.

Warnings in the current baseline:

- Backend: Starlette deprecation warning for the old HTTP 422 constant.
- Frontend lint: three `react-refresh/only-export-components` warnings in Charts, Toast, and SiteAnalyticsFilterBar.
- Frontend tests: React Router v7 future-flag warnings.

These are non-blocking. The warnings are located in existing patterns or unchanged code paths and are not evidence of a regression in the current feature groups. They should be handled in later isolated maintenance commits, not mixed into Phase 0 stabilization.

## I. Release Baseline Recommendation

The current committed HEAD `e425c8a` is not the desired release baseline because it excludes the validated working-tree features and migrations.

Recommended baseline:

1. Preserve the current working tree exactly until commit grouping is approved.
2. Resolve the `render.yaml` deployment decision.
3. Commit the validated feature groups in dependency order.
4. Run CI on a clean checkout with Python 3.12, Node 20, PostgreSQL 16, and Redis 7.
5. Obtain the Production Alembic revision through an authorized read-only procedure.
6. Do not deploy `0014/0015` until backup/restore readiness and the Production revision are confirmed.
7. Tag or record the final stabilization commit as the Phase 0 release baseline.

Migration disposition:

- `0014`: adopt after committing with its feature and passing PostgreSQL drift/migration tests.
- `0015`: adopt after committing with the role-policy change, auditing Production role values, and accepting forward-only semantic rollback.
- Neither migration requires modification based on current SQLite results.

## J. Proposed Commit Groups

No commits were created.

Recommended order:

1. **Dependency and generated-output cleanup**
   - Remove unused Python/frontend dependencies and dead helpers.
   - Delete empty/generated backend/frontend files.
   - Do not include the root `package-lock.json` unless a root npm project is intentionally introduced.

2. **Payment-brand normalization**
   - Backend normalization, analytics behavior, and dedicated tests.

3. **Custom REST integration backend + migration**
   - `0014`, model/schema/service/client/routes, encryption adjustment, backend tests.

4. **Custom integration frontend**
   - API types, components, page, translations, and frontend tests.

5. **Two-role permissions + migration**
   - `0015`, backend RBAC/user changes, user tests, frontend user management and route guards.

6. **Analytics/navigation UI consolidation**
   - Orders tabs, Analytics tabs, chart/UI shared changes, route titles, related translations.

7. **Deployment decision**
   - Either restore/update Render blueprint or commit its deletion with replacement operational documentation.

8. **Documentation synchronization**
   - README and operational handoff updates that reflect the final committed state.

Some files contain mixed concerns (`App.tsx`, `types/index.ts`, locale files, and `IntegrationsPage.tsx`). Creating the proposed history will require careful hunk-level staging or a temporary safety branch, without resetting or discarding work.

## K. Remaining Production Questions

1. What revision is recorded in the Production `alembic_version` table?
2. Is Production currently deployed by Render Blueprint, manual Render services, Docker Compose, or another platform?
3. Was deletion of `render.yaml` intentional and approved?
4. Is an RQ worker currently deployed and using the same release image as the API?
5. Are uploads and exports stored on persistent volumes, and are they included in backups?
6. Has a recent Production backup been restored successfully into an isolated scratch database?
7. Are there user role values other than lowercase `admin`, `analyst`, and `viewer`?
8. Does Production already contain an `integrations.encrypted_secret` column created outside Alembic?
9. Which exact commit/image is currently running for Purple?

## L. Blockers Before Phase 1

1. Current validated changes and migrations are not committed.
2. PostgreSQL 16 parity and full PostgreSQL suite have not run in this environment.
3. Production Alembic revision is unknown.
4. `render.yaml` deletion has no confirmed deployment decision.
5. A clean-checkout CI run has not yet validated the proposed commit baseline.
6. Production backup/restore readiness has not been confirmed.
7. Current Production role values have not been audited before applying `0015`.
8. The empty root `package-lock.json` remains an unclassified untracked artifact pending owner approval.

## M. Exact Next Safe Step

The next safe step is:

1. Obtain owner confirmation for the fate of `render.yaml` and the root `package-lock.json`.
2. Create a safety branch from the current working tree without discarding any file.
3. Stage and commit the proposed groups separately, beginning with cleanup and ending with deployment documentation.
4. Push the branch and run the full GitHub Actions matrix, especially PostgreSQL 16 + Redis.
5. Separately query only the Production Alembic revision through an authorized read-only connection and record the deployed commit/image.
6. Re-run the release gates from a clean checkout.

Only after those steps pass should the final stabilization commit be declared the Phase 0 baseline and Phase 1 design work begin.

## Approved Multi-Tenancy Inputs for Phase 1

The following decisions are recorded only; none were implemented:

- One Organization may own multiple Stores.
- A user may belong to multiple Stores.
- User email is globally unique in Bosla.
- Operational roles belong to Memberships.
- Customer identity is isolated per Store, even when phone numbers match.
- Status Mappings and Mapping Templates are Store-scoped.
- Purple data will later be assigned to a Default Organization and Default Purple Store.
- Platform Super Admin store access requires explicit Support Mode.
- Every Support Mode entry must be written to the Audit Log.
- Excel and API ingestion may coexist inside one Store.
- Excel/API orders must not be merged automatically by `order_number` alone.
- Proposed external identity: `(store_id, source_system, source_account_id, external_order_id)`.
- Future duplicate-file identity: `(store_id, file_hash)`.
- Initial connectors: Ish7an, then Purple.
- Redis + RQ remain the proposed Background Sync foundation.
