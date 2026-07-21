# Calculation Rules — Namaa

All rules below are implemented centrally in `backend/app/services/` and covered by
`backend/tests/`. The backend is the single source of truth; the frontend never
recomputes analytics from raw rows.

## 1. Column normalization (`utils/text.normalize_column_name`)
1. strip invisible/zero-width chars → 2. fold Arabic digits → 3. lowercase →
4. trim → 5. spaces & hyphens → underscore → 6. collapse repeated underscores.
`"Created At"`, `"created-at"`, `"CREATED_AT"`, `"  created at  "` → `created_at`.

## 2. Column mapping (`services/column_mapper`)
- Exact alias hit → confidence `1.0` (`matched`).
- Otherwise fuzzy similarity (with Arabic normalization) + token containment.
- `≥ 0.9` → matched · `0.6–0.9` → suggested · `< 0.6` → unmapped (manual required).
- Two source columns mapping to the same field → **blocked** (duplicate mapping).
- Missing any required field (`order_number`, `created_at`, `total`) → **blocked**.

## 3. Order status (`services/status_normalizer`, `core/constants.DEFAULT_STATUS_MAP`)
Normalized to one of `COMPLETED, PENDING, PROCESSING, FAILED, CANCELLED, REFUNDED, UNKNOWN`.
Both English and Arabic variants are mapped; the mapping table is configurable in
Settings. Any unmapped non-empty value → `UNKNOWN` (a MEDIUM issue). Original value is
preserved as `order_status_original`.

## 4. Dates (`utils/dates.parse_date`)
Handles Excel serials, ISO, `yyyy-mm-dd`, `dd/mm/yyyy`, `mm/dd/yyyy`, with/without time.
- `has_valid_time` records whether a real time-of-day existed → time-of-day analytics
  show **"الوقت غير متوفر"** instead of inventing midnight.
- Invalid date → row kept, `created_at_parsed = NULL`, **CRITICAL** issue, excluded from
  date-based charts only.

## 5. Numbers (`utils/numbers.parse_number`)
Handles commas, currency symbols, Arabic digits, text-numbers, whitespace, negatives,
accounting parentheses `(500) → -500`, and both decimal separators. Empty tokens
(`"", null, NaN, N/A, NA, -, --, undefined, none`) → `None`. **Invalid numeric values are
never coerced to zero** — they raise a data-quality issue.

## 6. Customer identity (`services/row_processor`, `services/customer_service`)
Key priority: **normalized mobile/phone → customer_id → customer_name → user_name**.
Saudi `05XXXXXXXX` → `9665XXXXXXXX`, displayed `+9665XXXXXXXX`. Customers are never
merged on name similarity alone.

## 7. Multi-line orders & totals (`services/order_aggregation_service`)
One order may span many product rows. Orders = `COUNT DISTINCT order_number`.
Total-detection strategy per order:
- All rows share the **same** `total` → order-level total, **counted once** (`ORDER_LEVEL`).
- Each row a **different** `total` → per-line totals, **summed** (`LINE_TOTALS`).
- Mixed/ambiguous → `NEEDS_REVIEW` (best-guess sum + MEDIUM issue).
- Import setting can force `total_per_order` or `per_row`.
- If a row has no `total`, it is calculated `unit_price × qty` (`total_source=calculated`).
- If uncalculable → **CRITICAL** issue, excluded from sales totals (not zeroed).

## 8. Cost & profit
- **Cost** = `cost_sold`, else `cost_price × qty` (fallback → `cost_source=calculated`).
- **Profit** = `profit`, else `total − cost` (fallback → `profit_source=calculated`).
- Calculated cost/profit raise **LOW** issues and are flagged in tables/exports.

## 9. Dashboard KPIs (`services/analytics_service.summary`)
```
Total Sales        = Σ order_total where status = COMPLETED   (toggle: all statuses)
Distinct Orders    = COUNT(orders)
Average Order Value= Completed Sales / Distinct Completed Orders
Profit Margin      = Total Profit / Total Sales × 100
Completion Rate    = Completed Distinct Orders / All Distinct Orders × 100
Incomplete Rate    = Incomplete Distinct Orders / All Distinct Orders × 100
Cancellation Rate  = Cancelled Distinct Orders / All Distinct Orders × 100
New Customers       = first valid order date inside the selected period
Returning Customers = purchased before the period AND inside it
```
When the comparison-period value is 0, growth % is `null` (shown as "جديد"), never ∞.

## 10. Incomplete orders (`services/incomplete_service`)
Default incomplete = `PENDING, PROCESSING, FAILED, UNKNOWN`. `CANCELLED`/`REFUNDED`
optional via filters. Age computed against `Asia/Riyadh` now.

## 11. Data-quality severity (`core/constants.FIELD_SEVERITY`)
`CRITICAL`: order_number / created_at / total missing-or-invalid, duplicate mapping,
missing required column · `HIGH`: order_status / user_name / vendor_name / product_name
missing, all identity fields missing · `MEDIUM`: payment_* / reference_number missing,
unknown status · `LOW`: profit/cost calculated, optional fields unavailable.

Missing-value messages always cite context:
- `الطلب رقم 123456 يحتوي على بيانات ناقصة: payment_brand`
- `رقم الطلب غير متوفر — صف Excel رقم 82: order_number`
