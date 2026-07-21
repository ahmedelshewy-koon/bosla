# API Reference — Namaa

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

## Exports (return binary blobs)
`POST /api/exports/dashboard/{excel,pdf}` · `/api/exports/report/pdf` ·
`/api/exports/{orders,customers,vendors,products,incomplete-orders,data-quality}/excel`
