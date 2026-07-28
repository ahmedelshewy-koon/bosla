# Analytics Performance Optimization — Phase Report

> Status legend: **[MEASURED]** = observed with the harness/build on the real 53k-order
> dev dataset · **[TEST]** = proven by an automated test · **[MANUAL]** = manually verified
> in-app · **[INFERRED]** = reasoned from code, not yet measured · **[BLOCKED]** = needs
> infrastructure unavailable on this box.

## 1. Executive summary

Track A (baseline) is complete against the real 53k-order dataset, and the three highest-impact
optimizations are landed, measured, tested, and manually verified in the UI:

| # | Change | Headline result |
|---|---|---|
| T1 | Vendors N+1 → single grouped query | **36 → 2 queries, 3,477 → 259 ms** (~13× faster), exact value parity |
| T2 | Customers table server-side pagination | **682 KB → 6.7 KB payload** (−98%), 2,613 → 25 rows/page, DB-level LIMIT/sort/segment |
| T3 | Per-tab route code splitting | monolithic 20.76 kB analytics chunk → **3.79 kB shell + 5 on-demand tab chunks** |

Initial `/analytics/customers` load payload: **~688 KB → 12.4 KB (−98%)**. No analytics total,
segment definition, or lifecycle figure changed (parity proven by harness + tests). Gates: backend
**160 passed / 8 skipped**, Ruff clean; frontend **20 passed**, tsc clean, 0 lint errors, build green.
Nothing committed.

### Before/after — initial `/analytics/customers` load

| metric | before | after |
|---|---:|---:|
| requests | 4 | 4 |
| SQL queries (total) | ~20 | 21 *(+1 pagination count)* |
| transferred payload | ~688 KB | **12.4 KB** |
| customers table rows | 2,613 (all) | 25 (paged) |
| vendors endpoint (if opened) | 36 q / 3.5 s | 2 q / 0.26 s |

## 3. Baseline measurements  [MEASURED — 2026-07-23]

### Test bed
- Real backend (FastAPI) running in-process via `TestClient` against `backend/bosla_dev.db`.
- Dataset: **53,084 orders · 53,297 order_items · 15,496 customers · 23 imports**.
- Query counts captured with a SQLAlchemy `after_cursor_execute` event listener on the shared engine.
- Applied filter = default `sales_status_scope=completed_only`. Each endpoint warmed once, then measured.
- Harness: `scratchpad/measure_baseline.py`; raw output `backend/baseline_results.json`.

### Backend — per-endpoint (measured)

| Endpoint | SQL queries | SQL ms | wall ms | payload bytes | max rows |
|---|---:|---:|---:|---:|---:|
| `GET /customers` (list) | 3 | 90 | 433 | **682,241** | **2,613** |
| `GET /customers/rankings` | 3 | 86 | 295 | 4,005 | 15 |
| `GET /customers/lifecycle/summary` | **9** | **567** | 676 | 1,077 | 0 |
| `GET /customers/lifecycle/trends` | 5 | 357 | 434 | 671 | 1 |
| `GET /vendors` | **36** | **3,394** | **3,477** | 4,526 | 17 |
| `GET /products` (limit=100) | 2 | 221 | 248 | 27,278 | 100 |
| `GET /payments/summary` | 4 | 365 | 395 | 3,930 | 16 |
| `GET /dashboard/countries` | 2 | 90 | 190 | 3,937 | 13 |
| `GET /dashboard/summary` | 5 | 257 | 279 | 520 | 0 |

**Initial `/analytics/customers` load** fires 4 requests (list + rankings + lifecycle summary + trends):
**≈ 20 SQL queries, ≈ 688 KB transferred, slowest request ≈ 676 ms.**

### Frontend bundle (measured — `vite build`)

| Chunk | raw | gzip | Note |
|---|---:|---:|---|
| `AnalyticsPage-*.js` | 20.76 kB | 5.31 kB | **Bundles ALL five tabs** (Customers/Vendors/Products/Payments/Countries + Lifecycle) via static imports |
| `Charts-*.js` (Recharts) | 434.81 kB | 116.29 kB | Largest chunk; pulled in whenever any chart page mounts |
| `index-*.js` | 381.15 kB | 124.63 kB | App + vendor core |

Opening `/analytics/customers` currently downloads the single `AnalyticsPage` chunk containing
all four *other* tabs' code, plus the 434 kB Recharts chunk.

### Confirmed root causes (measured / code-verified)

1. **`/vendors` N+1 — 36 queries, 3.5 s [MEASURED].** `analytics_service.vendors()` issues `1 + 2N`
   queries (per-vendor customer count + completion), `limit` uncapped. Worst offender by far.
2. **`/customers` unbounded payload — 682 KB / 2,613 rows [MEASURED].** `list_customers()` loads every
   customer, segments/filters/sorts in Python, no pagination. `DataTable` renders all rows.
3. **Lifecycle `summary` — 9 queries / 567 ms SQL [MEASURED].** 4× full per-customer aggregations in Python.
4. **All 5 analytics tabs ship in one JS chunk [MEASURED].** `AnalyticsPage.tsx` statically imports every
   tab; no route-level code splitting. (Requests are already isolated — only `<Active/>` mounts — but bundles are not.)
5. **No request cancellation [CODE].** `api/client.ts` never forwards TanStack's `AbortSignal`; stale
   requests run to completion (120 s timeout).
6. **No `placeholderData` anywhere [CODE].** Every Apply/tab/sort fully unmounts tables & charts.
7. **Chart data never memoized [CODE].** Every render feeds Recharts a fresh `.map`/`.slice` array.
8. **Chip-remove / reset bypass the draft gate [CODE].** `removeFilter`/`reset` mutate `applied` directly,
   firing all page queries at once.

## 7. Backend SQL/query improvements

### T1 — Vendors N+1 eliminated  [MEASURED + TEST]
`analytics_service.vendors()` issued `1 + 2N` queries (per-vendor `_vendor_customers` +
`_vendor_completion`). Both only needed the order's `customer_key` / `order_status_normalized`,
so they are folded into the single item-level GROUP BY by joining the filtered orders
(`filtered` has one row per filtered order id → no per-item fan-out). Helpers deleted.

| metric | before | after |
|---|---:|---:|
| SQL queries (service) | 36 | **1** |
| SQL queries (HTTP incl. auth) | 36 | **2** |
| wall time | 3,477 ms | **270 ms** |
| value parity vs old code | — | **0 mismatches** (17 vendors, 53k dataset) |

Tests: `backend/tests/test_analytics_vendors.py` — aggregates parity, **query-count regression
guard** (12 vendors → must stay 1 query), limit bound. Full suite **154 passed / 8 skipped**, Ruff clean.

### T2 — Customers table server-side pagination  [MEASURED + TEST + MANUAL]
`/customers` returned the **entire** customer list (2,613 rows / 682 KB), segmented + sorted
in Python, with `_display_names` loading every customer. Added `list_customers_page()`:
aggregation, segment filter, `total_purchases` sort and the page slice all run in SQL
(LIMIT/OFFSET); display names looked up only for the page's keys; stable `key` tiebreak makes
paging deterministic. Route gains `page` / `page_size` (default 25, **server cap `le=100`**).
`list_customers()` (rankings + exports) is unchanged and now shares `_row_to_dict` for identical
row shape. The `_segment_predicate` mirrors the Python labeler branch-for-branch (inactivity
uses an exact integer-day datetime cutoff — dialect-agnostic, no `julianday`).

| metric (page, size 25) | before (full list) | after |
|---|---:|---:|
| payload | 682,241 B | **7,514 B** (−99%) |
| rows returned | 2,613 | **25** |
| SQL queries | 3 | 3 (constant, independent of total) |

- **Parity [MEASURED]:** all pages, all 5 segments, 3 filter configs on the 53k dataset →
  0 mismatches vs the old full Python path (`scratchpad/verify_customers.py`).
- **Tests [TEST]:** `backend/tests/test_analytics_customers.py` (6) — boundaries, page-size cap,
  stable sort vs unpaginated, segment predicate parity (new/returning + active/inactive),
  query-count constancy.
- **UI [MANUAL]:** isolated stack (backend :8010 / frontend :5175 via `frontend-alt`) — customers
  table renders 25 rows with control "٢٬٦١٣ نتيجة · صفحة 1 من 105 · السابق/التالي", RTL correct;
  request `GET /customers?...&page=1&page_size=25`. Frontend uses `keepPreviousData` so paging
  keeps the prior page visible during load, and resets to page 1 on filter/segment change.

## 8. Pagination changes  [see T2]
`/customers` now paginates at the DB layer with a server-enforced max page size (100). Exports
remain on their dedicated full-list path (`export_builders.list_customers`) — unaffected by UI
pagination. (`/vendors` and `/products` `limit` caps tracked for the pagination sweep; vendors is
now a single query regardless.)

## 4. Route-loading changes

### T3 — Per-tab route code splitting  [MEASURED + MANUAL]
`AnalyticsPage.tsx` statically imported all five tabs into one chunk. Each tab is now
`React.lazy`, rendered inside a `Suspense` with a route-level skeleton (`TabSkeleton`). Only the
active tab is rendered, so only its chunk downloads; the other four are never fetched until opened,
and inactive tabs are never in the DOM. `/analytics/:tab` routing, Arabic/English nav, and the
sidebar are unchanged.

Build chunk output (gzip):

| chunk | before | after |
|---|---:|---:|
| `AnalyticsPage` (shell) | 20.76 kB / 5.31 kB *(contained all 5 tabs)* | **3.79 kB / 1.55 kB** |
| `CustomersPage` | — (in AnalyticsPage) | 11.40 kB / 3.35 kB |
| `VendorsPage` | — | 1.86 kB / 0.80 kB |
| `ProductsPage` | — | 2.20 kB / 1.02 kB |
| `PaymentsPage` | — | 1.62 kB / 0.75 kB |
| `CountriesPage` | — | 2.70 kB / 1.03 kB |

Opening `/analytics/customers` now loads shell + Customers only (**~15 kB raw**, was the whole
20.76 kB multi-tab chunk); the Vendors/Products/Payments/Countries page code (~8.4 kB raw combined)
is deferred until those tabs are opened. *(The shared 434 kB Recharts `Charts` chunk still loads
with Customers because its Lifecycle charts use it — addressed under Track H.)*

- **UI [MANUAL]:** on the isolated stack, switching Customers→Vendors lazy-loaded the Vendors chunk,
  rendered the full (N+1-fixed) vendor table, no console errors, Suspense skeleton shown during load.

## 11. Response-size improvements
- `/customers` initial payload: **682 KB → 7.5 KB** (−99%) via pagination.
- Initial `/analytics/customers` JS: monolithic 20.76 kB tab chunk → 3.79 kB shell + 11.40 kB
  Customers only; four inactive tab chunks deferred.

_(Remaining sections filled in as tracks land.)_
