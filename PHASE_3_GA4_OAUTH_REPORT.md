# Phase 3 — Store-scoped GA4 OAuth Report

Generated: 2026-07-29 (Africa/Cairo)

## Decision

**Ready for Phase 4 — live Google validation deferred**

The store-scoped OAuth, property selection, reports, cache, reconciliation,
management, and security paths are implemented and verified with synthetic
Google API mocks. The approved runtime has no Google OAuth client credentials
or dedicated GA4 encryption key, so no live Google account was connected and
no claim of live validation is made.

## Initial Inspection and Tracking Removal

The existing codebase already contained an OAuth/GA4 reporting foundation,
including the Integration model, GA4 integration card, Google REST client,
site analytics routes, and reconciliation service. Phase 2 had already made
Integration and OAuth state records store-scoped.

A source scan found no Measurement ID form, GA4 page loader, route tracker,
`gtag` injection, Google Tag Manager loader, or `G-789LPP6174`. None was added.
Bosla does not send its own page usage to GA4 or use Measurement Protocol.

## Store Isolation and Migration

- Revision: `0018_store_scoped_ga4_oauth`.
- Existing `(store_id, provider)` uniqueness remains enforced.
- Integration status, OAuth start, property selection, testing, reconnect,
  property change, and disconnect all run under the verified TenantContext.
- OAuth state is tied to the initiating user and store. The callback restores
  that exact store context before reading or writing an Integration.
- Inactive organizations/stores, inactive memberships, mismatched identifiers,
  cross-organization swaps, and Viewer writes are rejected.
- New persisted safe metadata:
  - Google subject identifier and email;
  - GA4 account identifier;
  - numeric GA4 property identifier and display name;
  - site domain, connection status, last sync, and last error.
- OAuth state now stores a hash of the exact configured redirect URI.
- Empty→head, `0017→head`, and PostgreSQL migration paths passed.

## OAuth and Credential Security

- Backend Authorization Code Flow.
- Exact scopes: `openid`, `email`, and
  `https://www.googleapis.com/auth/analytics.readonly`.
- Cryptographically random, HMAC-hashed, ten-minute, one-time OAuth state.
- CSRF replay, expiry, and redirect-URI mismatch protection.
- OAuth cannot start unless client ID, client secret, a valid callback URI,
  and a dedicated encryption key are all configured.
- The GA4 encryption key may not fall back to or equal the application signing
  key.
- Refresh tokens use Fernet authenticated encryption at rest.
- Access tokens are memory-only and short-lived.
- No token field exists in API response schemas.
- API errors, application logs, and audit metadata contain no tokens or client
  secrets.
- Reconnect revokes the previous token when possible before replacing it.
- Disconnect attempts Google revocation, then always deletes the encrypted
  local credential and clears report/token caches.
- Expired or revoked grants move the connection to a clear reconnect-required
  state.

## Property Discovery and Reports

The backend uses the Analytics Admin API to enumerate accessible accounts and
properties, then reads web data streams for the available domain. The Property
ID is never hard-coded. `ish7an.kounworld.com` is only used to highlight the
suggested match; a tenant Admin must confirm the property.

The Analytics Data API remains the source of truth. It provides:

- users, new users, sessions, views, and engagement;
- purchases, revenue, and average purchase revenue;
- daily trends;
- sources/mediums and campaigns;
- devices and countries;
- top pages and landing pages;
- products, transactions, and ecommerce funnel;
- realtime active users when supported;
- current/previous date comparisons.

The frontend renders backend-computed outputs and does not recompute raw GA4
data.

## Cache, Quotas, and Reconciliation

- Standard report cache TTL: five minutes.
- Realtime cache TTL: fifteen seconds.
- Cache keys include store, property, report type, and the complete request
  body/date filters.
- Cache capacity is bounded and cleared on reconnect, property change,
  refresh-token failure, and disconnect.
- Google calls use bounded retry/exponential backoff for quota throttling,
  transient server failures, and network failures.
- Report date windows are validated and limited to 366 days.
- Reconciliation joins GA4 `transactionId` to Bosla `order_number` inside the
  current store only.
- Outputs include matched orders, Bosla-only orders, GA4-only transactions,
  revenue differences, counts, and conversion by source.
- With the approved empty sales database, the reconciliation Empty State is
  correct.

## Verification

- Full backend suite: `266 passed`, `0 failed`.
- PostgreSQL parity: `11 passed`, `0 failed`.
- Focused migration/GA4/isolation suite: `46 passed`, `0 failed`.
- Ruff: passed.
- Frontend suite: `57 passed`, `0 failed`.
- ESLint: `0 errors`; 3 pre-existing Fast Refresh warnings.
- TypeScript typecheck: passed.
- Production build: passed.
- Schema drift: `0`.
- Health: HTTP `200`.
- Readiness: HTTP `200`.

Final `bosla_fresh` state:

- dialect: `postgresql`
- revision: `0018_store_scoped_ga4_oauth`
- `users / organizations / stores / memberships = 1 / 1 / 1 / 1`
- one active global Admin and one active Admin membership
- `imports / orders / customers = 0 / 0 / 0`
- `integrations / oauth_states = 0 / 0`
- Google client ID configured: no
- Google client secret configured: no
- dedicated GA4 encryption key configured: no

The annotated `phase-0-baseline` tag still resolves to
`50d8ea414d42b125e4b28383a058d3f3726176be`. No database, protected secrets
file, or real token is tracked. The pre-existing
`frontend/src/pages/LoginPage.tsx` edit remains uncommitted and excluded.

No Import, Push, Deployment, Search Console, WhatsApp, sales connector,
canonical pipeline change, or Phase 4 work was performed.

## Live Validation Prerequisites

Live validation requires environment-only values for:

- `GOOGLE_OAUTH_CLIENT_ID`
- `GOOGLE_OAUTH_CLIENT_SECRET`
- `GOOGLE_OAUTH_REDIRECT_URI`
- `GA4_TOKEN_ENCRYPTION_KEY`

The callback URI must exactly match the Google Cloud OAuth client
configuration. After those values are provided, a tenant Admin can connect the
Google account, select the GA4 property for `ish7an.kounworld.com`, test the
connection, and validate live report parity.
