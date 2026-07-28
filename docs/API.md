# API Reference — Bosla

Base prefix: `/api` · Auth: `Authorization: Bearer <access_token>` · Interactive docs at
`/api/docs` (Swagger) when the backend runs.

All responses use a consistent envelope:

```jsonc
// success
{ "success": true, "data": { /* ... */ } }
// error
{ "success": false, "error": {
    "code": "IMPORT_INVALID_DATE",
    "message_ar": "تعذر قراءة بعض التواريخ.",
    "message_en": "Some dates could not be parsed.",
    "details": {}
} }
```

Every dashboard/analytics endpoint accepts the **shared filter** as typed query params:
`date_from, date_to, customer_key, vendor_name, product_name, product_id, order_status,
payment_method, payment_type, payment_brand, import_id, sales_status_scope`.

## Auth
| Method | Path | |
|---|---|---|
| POST | `/api/auth/login` | → tokens + user |
| POST | `/api/auth/refresh` | rotate access token |
| POST | `/api/auth/logout` | |
| GET | `/api/auth/me` | current user |

## Imports (upload → confirm)
| POST | `/api/imports/upload` | multipart file → import_id, sheets, duplicate info |
|---|---|---|
| POST | `/api/imports/{id}/preview` | sheet + header detection + mapping suggestions |
| POST | `/api/imports/{id}/map-columns` | validate & store mapping |
| POST | `/api/imports/{id}/validate` | in-memory pipeline summary |
| POST | `/api/imports/{id}/confirm` | persist (with `duplicate_action`) |
| POST | `/api/imports/{id}/reprocess` | admin |
| GET | `/api/imports` · `/api/imports/{id}` | history |
| DELETE | `/api/imports/{id}` | soft delete (admin) |

## Dashboard
`GET /api/dashboard/{summary,trends,vendors,products,payments,customers,statuses,alerts}`

## Orders / Customers / Vendors / Products / Payments
| GET | `/api/orders` · `/api/orders/incomplete` · `/api/orders/{id}` |
|---|---|
| GET | `/api/customers` · `/api/customers/rankings` · `/api/customers/{key}` · `/api/customers/{key}/orders` · `/api/customers/{key}/analytics` |
| GET | `/api/vendors` · `/api/vendors/{name}` |
| GET | `/api/products` · `/api/products/{name}` |
| GET | `/api/payments/{summary,methods,types,brands}` |

## Data quality
`GET /api/data-quality/summary` · `GET /api/data-quality/issues` ·
`PATCH /api/data-quality/issues/{id}` (resolve + note)

## Settings
`GET /api/settings` · `GET|POST /api/settings/status-mappings` ·
`DELETE /api/settings/status-mappings/{id}` · `GET|POST /api/settings/mapping-templates`

## Integrations (reusable foundation + GA4 OAuth reporting)
Read endpoints are available to every authenticated role (safe status only, never
secrets); connect/select-property/test/disconnect are admin-only.

Bosla **reads** analytics data from the Ish7an store's website via GA4 — it does not
track itself. The GA4 integration is a real Google OAuth connection
(`analytics.readonly` scope), not a client-side Measurement ID.

| Method | Path | |
|---|---|---|
| GET | `/api/integrations` | status of every provider (`ga4`, `google_search_console`, `whatsapp`) — GA4's row here is the generic, minimal shape |
| GET | `/api/integrations/{provider}` | status of one provider (generic shape) |
| GET | `/api/integrations/ga4/status` | GA4's full status: Google account, property, site domain, last sync, last error — never a token field |
| POST | `/api/integrations/ga4/oauth/start` | admin — mints a CSRF state and returns `{ authorize_url }` for the browser to navigate to |
| GET | `/api/integrations/ga4/oauth/callback` | Google's redirect target (no bearer auth — protected by the CSRF `state` param instead); 302s back to `{FRONTEND_URL}/settings/integrations?ga4=connected` or `?ga4=error&reason=<code>` |
| GET | `/api/integrations/ga4/properties` | admin — lists the connected Google account's GA4 accounts/properties, flagging the one matching `ISH7AN_GA4_DOMAIN` as `suggested` |
| PUT | `/api/integrations/ga4/property` | admin — `{ account_id, property_id }`; re-validated against a fresh live list, never trusts a client-supplied domain |
| POST | `/api/integrations/ga4/test` | admin — runs a minimal GA4 Realtime call to confirm the stored connection actually works |
| POST | `/api/integrations/ga4/disconnect` | admin — best-effort token revoke at Google, clears the encrypted token + all GA4 fields |

`google_search_console` and `whatsapp` are catalog-only in this phase (`implemented: false`,
always `status: "coming_soon"`) — no OAuth/credentials flow exists yet.

## Site Analytics (GA4 Data API reports for the Ish7an property)
Read-only, any authenticated role. Every endpoint first requires a connected GA4
integration with a property selected (`GA4_NOT_CONNECTED` / `GA4_PROPERTY_NOT_SELECTED`
otherwise). All figures are computed server-side — the frontend only renders what these
endpoints return.

Every endpoint except `/realtime` accepts `date_from`, `date_to` (required, `YYYY-MM-DD`)
and `compare` (optional bool — adds an equal-length preceding-period comparison, same
convention as the dashboard's `previous_period_filter`).

| Method | Path | |
|---|---|---|
| GET | `/api/site-analytics/overview` | users, new users, sessions, engagement rate, views (+ growth when `compare=true`) |
| GET | `/api/site-analytics/realtime` | active users right now |
| GET | `/api/site-analytics/acquisition` | sessions/users/conversions by source/medium |
| GET | `/api/site-analytics/campaigns` | sessions/users/conversions by campaign |
| GET | `/api/site-analytics/geo` | users/sessions by country |
| GET | `/api/site-analytics/devices` | users/sessions by device category |
| GET | `/api/site-analytics/pages` | top pages by views |
| GET | `/api/site-analytics/products` | top products (items viewed/purchased/revenue) |
| GET | `/api/site-analytics/ecommerce-funnel` | session_start → view_item → add_to_cart → begin_checkout → purchase, with drop-off % |
| GET | `/api/site-analytics/purchases` | transactions, revenue, average order value (+ growth when `compare=true`) |
| GET | `/api/site-analytics/reconciliation` | GA4 `transactionId` ↔ Bosla `order_number`: matched (+ revenue diff), missing-from-GA4, missing-from-Bosla, conversion-by-source |

**Reconciliation limitation**: the GA4-side transaction report is fetched in a single
page capped at 10,000 rows (`_RECONCILIATION_ROW_LIMIT` in `site_analytics_service.py`);
date ranges producing more purchases than that will only reconcile the first page.

## Exports (return binary blobs)
`POST /api/exports/dashboard/{excel,pdf}` · `/api/exports/report/pdf` ·
`/api/exports/{orders,customers,vendors,products,incomplete-orders,data-quality}/excel`
