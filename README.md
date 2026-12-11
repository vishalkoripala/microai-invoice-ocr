# MicroAI Enterprise Hub — Invoice OCR & Document AI Platform

An enterprise production Document AI & Invoice Extraction platform for the MSME360 ecosystem. Converts PDF invoices, scanned documents, and receipt images into validated, reviewable digital records with multi-file batch queues, automated vendor intelligence, financial analytics, RBAC security, API keys, and HMAC-signed ERP webhooks.

---

## Key Capabilities

1. **Multi-Format & Batch Document Ingestion**:
   - Single-document ingestion (PDF, PNG, JPG, JPEG up to 25 MB) with immediate side-by-side review.
   - Multi-file batch queue (`POST /api/enterprise/batch/upload`) supporting up to 20 simultaneous invoices.
   - Headless Server-to-Server ERP endpoint (`POST /api/enterprise/v1/ingest`) authenticated via `X-API-Key`.

2. **OCR & Intelligent Extraction Pipeline**:
   - **Tesseract OCR** with Pillow pre-processing (contrast normalization, grayscale conversion, sharpening) and multi-page digital PDF parsing via `pypdf`.
   - Extracts Vendor Name, Invoice Number, Invoice Date & Due Date (ISO-8601), GSTIN/Tax ID, Currency (`USD`, `INR`, `EUR`, `GBP`), Subtotal, Tax, Discount, Grand Total, and itemized Line Items.

3. **Validation & Consistency Engine**:
   - Mandatory field checks, cross-field math verification (`Subtotal + Tax - Discount ≈ Grand Total`), line-item sum verification, and confidence scoring (`NEEDS_REVIEW` vs `VERIFIED`).

4. **Side-by-Side Review & Bulk Operations**:
   - Interactive PDF/image viewer with zoom controls, inline field & line-item editor, raw OCR inspection, and document audit lineage.
   - Bulk Approve and Bulk Export (JSON / CSV with formula-injection protection) in Document History.

5. **Vendor Master Intelligence & Financial Analytics**:
   - Automatic vendor ledger synchronization (`vendors` table) tracking cumulative spend, invoice counts, GSTIN, and contact details.
   - Executive Financial Analytics dashboard summarizing spend, tax exposure, discounts, average confidence, workflow distribution, monthly trends, and currency exposure.

6. **Enterprise Security, RBAC & Observability**:
   - **4-Tier RBAC**: `VIEWER`, `REVIEWER`, `MANAGER`, `ADMIN`.
   - Salted `bcrypt` passwords, HS256 JWT access tokens with rotating refresh tokens, and persistent runtime secrets (`MICROAI_SECRET_KEY` / `.runtime_secrets.json`).
   - Sliding-window rate limiting, HTTP security headers, `X-Request-ID` tracing, `X-Response-Time-MS`, rotating file logs (`storage/logs/microai_app.log`), and `/api/health` readiness probes.
   - HMAC-SHA256 signed webhooks (`X-MicroAI-Signature`) with delivery audit logs.

---

## REST API Overview

| Group | Method & Endpoint | Description |
|---|---|---|
| **Health** | `GET /api/health`, `GET /api/ready` | Database, storage, and OCR engine readiness probe |
| **Auth** | `POST /api/auth/login`, `/register`, `/refresh`, `/logout`, `/logout-all` | JWT authentication and session lifecycle |
| **Profile & Admin** | `GET/PUT /api/auth/me*`, `/api/auth/admin/*` | Self-service profile, user provisioning, role updates, system audit logs |
| **Invoices** | `POST /api/invoice/upload`, `/process`, `GET /api/invoice/history` | Upload, OCR processing, scoped document history |
| **Review & Export** | `GET/DELETE /api/invoice/{id}`, `POST .../review`, `GET .../export`, `.../file` | Inspect, approve/reject, export JSON/CSV, stream preview, purge |
| **Batch & Bulk** | `POST /api/enterprise/batch/upload`, `POST .../invoices/bulk-approve`, `.../bulk-export` | Multi-document batch queue and bulk actions |
| **Vendors** | `GET /api/enterprise/vendors`, `PUT .../vendors/{id}`, `POST .../vendors/sync` | Vendor Master directory & contact management |
| **Analytics** | `GET /api/enterprise/analytics` | Financial spend, tax, confidence, and trend analytics |
| **Integrations** | `/api/enterprise/api-keys*`, `/api/enterprise/webhooks*`, `POST /api/enterprise/v1/ingest` | ERP API keys, HMAC webhooks, headless ingestion |

---

## Quickstart & Production Deployment

### Option A: Docker Compose (Recommended for Production)
```bash
cp .env.example .env
# Edit .env and set strong MICROAI_SECRET_KEY, MICROAI_REFRESH_SECRET_KEY, and MICROAI_ADMIN_PASSWORD
docker compose up -d --build
```
Health check: `http://localhost:8000/api/health`

### Option B: Local Python Runtime
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Run the complete test suite:
```powershell
$env:PYTHONPATH="."; .\.venv\Scripts\pytest.exe -v
```

Launch the production server:
```powershell
$env:PYTHONPATH="."; .\.venv\Scripts\python.exe run.py
```
Open `http://127.0.0.1:8000`. On an empty database, the initial administrator is bootstrapped from `MICROAI_ADMIN_USER` / `MICROAI_ADMIN_PASSWORD` (default `admin` / `Admin@MicroAI2026` — change immediately after first sign-in).

---

## Project Structure

```
microai-invoice-ocr/
├── app/
│   ├── auth.py                    # JWT token management, bcrypt, RBAC matrix
│   ├── auth_routes.py             # Auth, profile, user management & audit routes
│   ├── enterprise_routes.py       # Analytics, vendors, API keys, webhooks, batch, ERP ingest
│   ├── config.py                  # Env configuration, persistent runtime secrets, limits
│   ├── database.py                # SQLite schema, migrations, queries & audit persistence
│   ├── logger.py                  # Rotating file + stdout structured logging
│   ├── middleware.py              # Rate limiting, request IDs, latency & security headers
│   ├── models.py                  # Pydantic request/response schemas
│   ├── main.py                    # FastAPI app, core document routes & health checks
│   ├── services/
│   │   ├── ocr_service.py         # Tesseract OCR & PyPDF extraction pipeline
│   │   ├── parsing_service.py     # Field & line-item extraction engine
│   │   ├── validation_service.py  # Mathematical consistency & confidence scoring
│   │   ├── export_service.py      # JSON & formula-safe CSV exporters
│   │   ├── vendor_service.py      # Vendor master synchronization
│   │   └── webhook_service.py     # Async HMAC-SHA256 webhook dispatcher
│   ├── samples/                   # Reference invoice templates
│   └── static/                    # Production SPA (HTML/CSS/JS)
├── tests/
│   ├── test_auth_rbac.py          # Auth, RBAC, token rotation & privacy tests
│   ├── test_ocr_pipeline.py       # OCR pipeline, validation, export & security tests
│   └── test_enterprise_production.py # Analytics, vendors, API keys, webhooks & batch tests
├── Dockerfile                     # Non-root production container with Tesseract OCR
├── docker-compose.yml             # Production service definition with persistent volume
├── .env.example                   # Environment variables template
├── requirements.txt               # Pinned Python dependencies
├── pytest.ini                     # Pytest configuration
└── run.py                         # Production application launcher
```
