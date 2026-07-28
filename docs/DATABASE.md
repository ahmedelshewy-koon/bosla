# Database Schema — Bosla

PostgreSQL 16. Managed by SQLAlchemy 2 models (`backend/app/models/`) and Alembic
migrations (`backend/alembic/`). Soft-delete via `deleted_at`; all analytics exclude
soft-deleted imports/orders. JSONB is used for `raw_data`, `mapping_json`, `settings_json`
and audit `metadata`.

## Entity-relationship diagram

```mermaid
erDiagram
    users ||--o{ imports : "created_by"
    users ||--o{ audit_logs : "user_id"
    users ||--o{ integrations : "created_by"
    users ||--o{ oauth_states : "created_by"
    imports ||--o{ source_rows : "import_id"
    imports ||--o{ orders : "import_id"
    imports ||--o{ order_items : "import_id"
    imports ||--o{ customers : "import_id"
    imports ||--o{ data_quality_issues : "import_id"
    orders ||--o{ order_items : "order_id"
    orders ||--o{ data_quality_issues : "order_id"
    source_rows ||--o{ order_items : "source_row_id"
    source_rows ||--o{ data_quality_issues : "source_row_id"

    users {
        int id PK
        string name
        string email UK
        string password_hash
        string role
        bool is_active
    }
    imports {
        int id PK
        string original_filename
        string stored_filename
        string file_hash "indexed"
        bigint file_size
        string file_type
        string sheet_name
        int header_row
        jsonb mapping_json
        jsonb settings_json
        int row_count
        int valid_row_count
        int issue_count
        int order_count
        numeric total_sales
        datetime date_from
        datetime date_to
        string status
        string duplicate_action
        int duplicate_of_id FK
        datetime deleted_at "soft delete"
    }
    source_rows {
        int id PK
        int import_id FK
        string sheet_name
        int excel_row_number
        jsonb raw_data
    }
    orders {
        int id PK
        int import_id FK
        string order_number "indexed"
        string reference_number
        string customer_key "indexed"
        string created_at_original
        datetime created_at_parsed "indexed"
        bool has_valid_time
        string order_status_original
        string order_status_normalized "indexed"
        string payment_method
        string payment_type
        string payment_brand
        numeric order_total
        string total_source
        string total_calculation_mode
        numeric total_cost
        string cost_source
        numeric profit
        string profit_source
        numeric total_qty
        int item_count
        string calculation_warning
        datetime deleted_at "soft delete"
    }
    order_items {
        int id PK
        int order_id FK
        int source_row_id FK
        int import_id FK
        string product_id
        string product_name "indexed"
        string brand_name
        string vendor_name "indexed"
        numeric unit_price
        numeric cost_price
        numeric qty
        numeric line_total
        numeric cost_sold
        numeric profit
        jsonb raw_data
    }
    customers {
        int id PK
        int import_id FK
        string customer_key "unique per import"
        string customer_id
        string display_name
        string mobile_normalized "indexed"
        datetime first_purchase_at
        datetime last_purchase_at
    }
    data_quality_issues {
        int id PK
        int import_id FK
        int source_row_id FK
        int order_id FK
        string order_number "indexed"
        int excel_row_number
        string field_name "indexed"
        string original_value
        string issue_type "indexed"
        string severity "indexed"
        string message_ar
        string message_en
        bool is_resolved
        string resolution_note
    }
    status_mappings {
        int id PK
        string original_value UK
        string normalized_status
    }
    mapping_templates {
        int id PK
        string name UK
        jsonb column_mapping
    }
    audit_logs {
        int id PK
        int user_id FK
        string action "indexed"
        string entity_type
        int entity_id
        jsonb metadata
    }
    integrations {
        int id PK
        string provider UK "ga4, google_search_console, whatsapp"
        string status
        string display_name
        jsonb public_settings "non-secret only"
        string account_identifier
        bool enabled
        datetime last_tested_at
        datetime last_success_at
        string last_error
        int created_by FK
        text encrypted_refresh_token "GA4 OAuth — Fernet ciphertext, never returned by any endpoint"
        string google_account_email "GA4 OAuth"
        string ga4_account_id "GA4 OAuth"
        string ga4_property_id "GA4 OAuth — numeric property id"
        string site_domain "GA4 OAuth — e.g. ish7an.kounworld.com"
        datetime last_sync_at "GA4 OAuth"
    }
    oauth_states {
        int id PK
        string provider "ga4"
        string state_hash UK "HMAC-SHA256 of the raw CSRF state — never the raw value"
        int created_by FK
        datetime created_at
        datetime expires_at "10 minutes from creation"
        datetime consumed_at "set on first use — makes replay impossible"
    }
```

`integrations.encrypted_refresh_token` is the only long-lived secret in this schema: a
Fernet ciphertext (`app/core/encryption.py`, keyed from `GA4_TOKEN_ENCRYPTION_KEY` or a
`SECRET_KEY`-derived fallback). GA4 access tokens are never persisted anywhere — they live
only in an in-process cache (`ga4_service._token_cache`) and are re-minted from the
refresh token on expiry or after a restart. `oauth_states` mirrors `refresh_sessions`'
hash-stored/replay-guarded shape and exists purely as short-lived CSRF protection for the
OAuth authorization-code redirect.

## Notable indexes (analytics performance)
- `orders (import_id, order_status_normalized)`, `(import_id, created_at_parsed)`
- `order_items (import_id, product_name)`, `(import_id, vendor_name)`
- `data_quality_issues (import_id, severity)`, `(import_id, field_name)`
- `imports (file_hash)` for duplicate detection
- `customers (import_id, customer_key)` unique

## Migrations
```bash
alembic upgrade head                       # apply
alembic revision --autogenerate -m "msg"   # new migration after model changes
alembic downgrade -1                        # roll back
```
