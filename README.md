<div dir="rtl">

# بوصلة | Bosla

**منصة ذكية لتحليل المبيعات والعملاء** — Arabic-first sales analytics platform.

</div>

Upload an Excel/CSV sales file and Bosla parses it, validates every cell, detects
incomplete orders, deduplicates customers, aggregates multi-line orders, and produces
a full analytics dashboard — with the **backend as the single source of truth** for all
parsing, validation, aggregation and analytics. The interface is fully **Arabic RTL**
(with English i18n scaffolding), using Saudi Riyal and `Asia/Riyadh` by default.

> This is a complete, working full-stack application — not a prototype. Every KPI,
> chart, table, warning and record is computed from the uploaded data.

---

## Tech stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18 · TypeScript (strict) · Vite · Tailwind CSS · React Router · TanStack Query · Zustand · Axios · React Hook Form · Zod · Recharts · Lucide · date-fns · i18next |
| **Backend** | Python 3.12 · FastAPI · Pandas · OpenPyXL · SQLAlchemy 2 · Pydantic v2 · Alembic · PostgreSQL · XlsxWriter · ReportLab (Arabic RTL PDF) · Pytest |
| **Infra** | Docker · docker-compose · PostgreSQL 16 · nginx |

---

## Quick start (Docker — recommended)

```bash
cp .env.example .env          # adjust SECRET_KEY etc.
docker compose up --build
```

Then open:

- **App:** http://localhost:5173
- **API docs (Swagger):** http://localhost:8000/api/docs

The backend container automatically runs migrations (`alembic upgrade head`) and seeds
the bootstrap admin + status mappings. Default login:

```
admin@bosla.local  /  Admin@12345
```

To load a rich demo dataset (development only):

```bash
docker compose exec backend python -m app.cli demo
```

---

## Local development (without Docker)

### Zero-dependency quick run (SQLite)

No PostgreSQL or Docker? The app is portable — `JSONType`, date bucketing and age
math are dialect-aware, so it runs on SQLite for a local demo (production still uses
Postgres/JSONB). A local `backend/.env` points `DATABASE_URL` at a SQLite file.

```bash
# Backend
cd backend
python -m venv .venv && source .venv/Scripts/activate
pip install -r requirements.txt          # (Docker image uses Python 3.12)
python -m app.cli createdb               # build schema (SQLite, no Alembic needed)
python -m app.cli seed                   # bootstrap admin + status mappings
python -m app.cli demo                   # generate + import demo data
uvicorn app.main:app --port 8000

# Frontend (new terminal)
cd frontend && npm install && npm run dev   # http://localhost:5173  (proxies /api → :8000)
```

Log in at http://localhost:5173 with `admin@bosla.local` / `Admin@12345`.

### Backend (PostgreSQL)

```bash
cd backend
python -m venv .venv && source .venv/Scripts/activate   # Windows Git Bash
pip install -r requirements.txt

# Point DATABASE_URL at a running PostgreSQL, then:
export DATABASE_URL="postgresql+psycopg://bosla:bosla_password@localhost:5432/bosla"
alembic upgrade head          # create schema
python -m app.cli seed        # bootstrap admin + status mappings
python -m app.cli demo        # optional: generate + import demo data
uvicorn app.main:app --reload --port 8000

pytest                        # run the test suite
```

> No PostgreSQL handy? `python -m app.cli createdb` builds the schema on whatever
> `DATABASE_URL` points at (Postgres recommended — the models use JSONB).

### Frontend

```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173 (proxies /api → :8000)
npm run build                 # type-check + production build
npm test                      # vitest
```

---

## Project structure

```
bosla/
├── backend/
│   └── app/
│       ├── api/routes/          # auth, imports, dashboard, orders, customers,
│       │                        #   vendors, products, payments, data-quality,
│       │                        #   exports, settings
│       ├── core/                # config, security, constants, exceptions
│       ├── database/            # engine + declarative Base
│       ├── models/              # SQLAlchemy models (10 tables)
│       ├── schemas/             # Pydantic (incl. the shared AnalyticsFilter)
│       ├── services/            # ← the engines (see below)
│       ├── utils/               # numbers, dates, phone, text normalization
│       ├── cli.py               # seed / demo / createdb
│       └── main.py
├── frontend/
│   └── src/
│       ├── api/                 # axios client + typed endpoint modules
│       ├── components/          # charts, common UI (KPI, DataTable, FilterBar…)
│       ├── features/ pages/     # 14 pages
│       ├── layouts/             # RTL app shell (sidebar + header)
│       ├── locales/{ar,en}/     # organized i18n — no hardcoded strings in JSX
│       ├── stores/              # auth, filters (draft/applied), theme
│       └── types/               # API contract types
├── docs/                        # calculation rules + database diagram
├── docker-compose.yml
└── .env.example
```

### The engines (`backend/app/services/`)

| Module | Responsibility |
|---|---|
| `column_normalizer` / `column_aliases` / `column_mapper` | Smart column detection with a safe alias dictionary + confidence scoring (AR/EN) |
| `header_detector` | Finds the real header row among titles/blank rows |
| `excel_parser` | Sheet listing, preview, row extraction with true Excel row numbers |
| `status_normalizer` | Configurable order-status normalization (7 canonical statuses) |
| `row_processor` | Maps + parses each row → per-row data-quality issues |
| `order_aggregation_service` | Multi-line order grouping + total/cost/profit rules |
| `customer_service` | Customer identity + deduplication |
| `processing_pipeline` | Orchestrates the above into one `ProcessingResult` |
| `analytics_service` + `incomplete_service` + `customer_analytics` + `data_quality_summary` + `insights_service` | Every dashboard number, filtered by the shared filter |
| `import_service` | Upload → preview → map → validate → confirm/persist, dedupe, soft-delete |
| `excel_export_service` / `pdf_export_service` | Styled Excel (formula-injection safe) + Arabic RTL PDF |

---

## Key business rules (see [`docs/CALCULATION_RULES.md`](docs/CALCULATION_RULES.md))

- **Orders are counted as `COUNT DISTINCT order_number`** — never one-row-per-order.
- **Multi-line orders**: auto-detects whether `total` is a repeated order-level value
  (counted once) or per-line totals (summed); ambiguous patterns are flagged for review.
- **Missing values are never silently zeroed** — they become typed data-quality issues
  that always cite the order number *or* the source Excel row.
- **Calculated vs original** provenance is tracked for total / cost / profit.
- **Invalid dates keep the row** but exclude it from date-based analytics (no invented
  midnight peak hour for date-only sources).
- **Default revenue = completed orders only**, with an "all statuses" toggle.
- **Duplicate imports** are detected by file hash and require an explicit decision
  (cancel / replace / merge / force); analytics exclude soft-deleted imports.

---

## Verification status

| Check | Result |
|---|---|
| Backend unit tests (`pytest`) | ✅ 27 passing — normalization, mapping, dates, numbers, phone, status, multi-line aggregation, totals, calculated profit, missing-value messages, invalid dates, customer identity, header detection |
| Backend app import + OpenAPI | ✅ 54 endpoints registered |
| Frontend type-check (`tsc`) | ✅ 0 errors |
| Frontend production build (`vite build`) | ✅ succeeds |
| Frontend tests (`vitest`) | ✅ passing |

---

## Roles

- **Admin** — manage users, delete/replace/reprocess imports, edit status mappings, resolve issues, export.
- **Analyst** — upload, view analytics, apply filters, export, mark issues reviewed.
- **Viewer** — view dashboards/reports, apply filters, export.

## License

Internal project scaffold. Configure secrets via `.env`; never commit real credentials.
