# MicroAI Enterprise Hub — Invoice OCR & Document AI Platform

Convert PDF invoices, scanned bills, and receipt photos into validated, structured financial records — ready for side-by-side human review, bulk approval, vendor spend tracking, analytics, and automated ERP integration.

Built with **FastAPI**, **Tesseract OCR**, **pypdf**, **SQLite (WAL)**, and a clean dark-mode web workspace designed for the **MSME360** ecosystem.

---

## Table of Contents

- [Screenshots](#screenshots)
- [What It Does](#what-it-does)
- [How It Works](#how-it-works)
- [Quickstart](#quickstart)
  - [Option 1: Local Python Setup](#option-1-local-python-setup)
  - [Option 2: Docker Compose (Production)](#option-2-docker-compose-production)
- [First Sign-In](#first-sign-in)
- [Roles & Permissions (RBAC)](#roles--permissions-rbac)
- [Environment Configuration](#environment-configuration)
- [REST API Overview](#rest-api-overview)
- [Headless ERP Ingestion Example](#headless-erp-ingestion-example)
- [Running Tests](#running-tests)
- [Security Highlights](#security-highlights)
- [Project Structure](#project-structure)
- [License](#license)

---

## Screenshots

### 1. Enterprise Sign-In
Clean username/email authentication with password visibility toggle, JWT access/refresh token rotation, and Viewer self-registration.

![Enterprise Sign-In](docs/screenshots/01-sign-in.png)

### 2. Ingestion & Multi-Document Batch Upload
Upload a single invoice for instant review or drag and drop up to 20 files at once for automated batch OCR processing. Includes collapsible reference invoice templates for quick pipeline checks.

![Ingestion and Batch Upload](docs/screenshots/02-ingestion-batch.png)

### 3. Side-by-Side Review Workspace
Inspect the original PDF or image alongside extracted supplier metadata, line items, taxes, discounts, totals, validation checks, raw OCR text, and audit history.

![Side-by-Side Review Workspace](docs/screenshots/03-review-workspace.png)

### 4. Document History & Bulk Operations
Search and filter processed invoices by status, select multiple rows, and run bulk approval or CSV/JSON exports with formula-injection protection.

![Document History and Bulk Actions](docs/screenshots/04-document-history.png)

### 5. Vendor Master Intelligence Directory
Automatically aggregates suppliers from processed invoices with GST/Tax ID, invoice count, cumulative spend, and editable contact details for managers and admins.

![Vendor Master Directory](docs/screenshots/05-vendor-directory.png)

### 6. Executive Financial Analytics
Tracks cumulative spend, extracted tax/GST liability, discounts captured, mean OCR confidence, review workflow distribution, monthly trends, top suppliers, and currency exposure.

![Executive Financial Analytics](docs/screenshots/06-analytics-dashboard.png)

### 7. ERP Integrations, API Keys & Webhooks
Generate revocable `mki_` API keys for server-to-server ingestion and register HMAC-SHA256 signed webhooks for invoice lifecycle events (`processed`, `approved`, `rejected`, `deleted`).

![ERP Integrations, API Keys and Webhooks](docs/screenshots/07-integrations.png)

### 8. Admin & Security Control
Provision users, change roles dynamically, monitor live service readiness (`DB` and `OCR` checks), review the RBAC permission matrix, and inspect system audit logs.

![Admin and Security Control](docs/screenshots/08-admin-security.png)

---

## What It Does

| Area | Capabilities |
|---|---|
| **Ingestion** | Single-file upload or batch queue (up to 20 files), max 25 MB per file, supports `PDF`, `PNG`, `JPG`, `JPEG` |
| **OCR & Parsing** | Digital PDF text extraction (`pypdf`), image preprocessing (`Pillow`), and **Tesseract OCR** with rule-based extraction for vendor, invoice #, dates (ISO-8601), GSTIN/Tax ID, currency (`USD`, `INR`, `EUR`, `GBP`), line items, and totals |
| **Validation** | Mandatory field checks, math consistency (`Subtotal + Tax - Discount ≈ Total`), line-item sum checks, and confidence scoring (`VERIFIED` vs `NEEDS_REVIEW`) |
| **Review & Export** | Side-by-side preview with zoom controls, inline editing, draft/approve/reject workflow, document audit timeline, and JSON / CSV export |
| **Vendor & Analytics** | Automatic vendor directory synchronization, contact profile management, and financial spend/tax/confidence analytics |
| **Integrations** | Revocable `X-API-Key` headless ERP endpoint, HMAC-SHA256 signed webhooks with SSRF protection, and delivery logs |
| **Security** | 4-tier RBAC, `bcrypt` password hashing, rotating JWT refresh tokens, rate limiting, security headers, and rotating logs |

---

## How It Works

```text
  PDF / PNG / JPG Upload  (UI, Batch Queue, or ERP X-API-Key)
                 │
                 ▼
    Signature, Size & Path Validation
                 │
                 ▼
    pypdf Text Extraction / Tesseract OCR
                 │
                 ▼
    Field, Line-Item & Math Validation Parser
                 │
                 ▼
    SQLite (WAL) Storage  +  Vendor Directory Sync
                 │
        ┌────────┴─────────┐
        ▼                  ▼
  Review Workspace    HMAC-SHA256 Webhooks
  & Bulk Exports      & Financial Analytics
```

---

## Quickstart

### Prerequisites
- **Python 3.10+** (or Docker)
- **Tesseract OCR** installed on your system (optional for pure digital PDFs, required for scanned images/receipts)
  - Windows: `C:\Program Files\Tesseract-OCR\tesseract.exe` (or set `TESSERACT_PATH`)
  - Ubuntu/Debian: `sudo apt-get install tesseract-ocr tesseract-ocr-eng`
  - macOS: `brew install tesseract`

### Option 1: Local Python Setup

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env to customize secrets and admin credentials if desired
$env:PYTHONPATH = "."
python run.py
```

**macOS / Linux (Bash):**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
PYTHONPATH=. python run.py
```

Open **`http://127.0.0.1:8000`** in your browser.
Check service health anytime at **`http://127.0.0.1:8000/api/health`**.

### Option 2: Docker Compose (Production)

```bash
cp .env.example .env
# Edit .env and set strong MICROAI_SECRET_KEY, MICROAI_REFRESH_SECRET_KEY, and MICROAI_ADMIN_PASSWORD
docker compose up -d --build
```

The container runs as a non-root user (`microai`), includes Tesseract OCR, mounts `./storage` for persistence, and defines a built-in `/api/health` healthcheck.

---

## First Sign-In

On first launch with an empty database, the app automatically creates a single bootstrap administrator account from environment variables (or safe local defaults):

| Field | Default (override in `.env`) |
|---|---|
| Username / Email | `admin` / `admin@microai.hub` |
| Password | `Admin@MicroAI2026` |

> **Important:** Change the default admin password immediately from **Profile → Security & Password** after your first login, or set `MICROAI_ADMIN_PASSWORD` in `.env` before starting the server.

---

## Roles & Permissions (RBAC)

| Capability | Viewer | Reviewer | Manager | Admin |
|---|:---:|:---:|:---:|:---:|
| View own documents & OCR text | Yes | Yes | Yes | Yes |
| Upload single & batch invoices | No | Yes | Yes | Yes |
| Edit fields, approve, reject & bulk approve | No | Yes | Yes | Yes |
| Export JSON / CSV / bulk exports | No | Yes | Yes | Yes |
| Document visibility scope | Own only | Own only | All org docs | All org docs |
| Vendor directory access | No | Read-only | Full edit | Full edit |
| Financial analytics, API keys & webhooks | No | No | Yes | Yes |
| Delete documents & purge files | No | No | Yes | Yes |
| Audit log inspection | No | No | Yes | Yes |
| Provision users & change roles | No | No | No | Yes |

Self-registration always creates a **Viewer** account. Admins can upgrade or deactivate accounts from the **Admin** tab.

---

## Environment Configuration

Copy [`.env.example`](.env.example) to `.env` and adjust as needed:

| Variable | Default | Description |
|---|---|---|
| `MICROAI_ENV` | `production` | Runtime environment (`production` hides tracebacks on 500s) |
| `MICROAI_HOST` | `127.0.0.1` | Bind host (`0.0.0.0` in Docker) |
| `MICROAI_PORT` | `8000` | HTTP port |
| `MICROAI_WORKERS` | `1` | Uvicorn worker count |
| `MICROAI_SECRET_KEY` | Auto-generated | HS256 JWT signing key (persisted in `storage/.runtime_secrets.json` if unset) |
| `MICROAI_REFRESH_SECRET_KEY` | Auto-generated | Refresh token signing key |
| `MICROAI_ADMIN_USER` | `admin` | Initial admin username (empty DB only) |
| `MICROAI_ADMIN_EMAIL` | `admin@microai.hub` | Initial admin email (empty DB only) |
| `MICROAI_ADMIN_PASSWORD` | `Admin@MicroAI2026` | Initial admin password (empty DB only) |
| `MICROAI_CORS_ORIGINS` | `*` | Comma-separated allowed CORS origins |
| `MICROAI_RATE_LIMIT_LOGIN` | `30` | Max login attempts per IP per minute |
| `MICROAI_RATE_LIMIT_API` | `300` | Max API requests per IP per minute |
| `MICROAI_MAX_FILE_SIZE_MB` | `25` | Maximum upload size per file |
| `MICROAI_MAX_BATCH_FILES` | `20` | Maximum files per batch job |
| `MICROAI_ALLOW_PRIVATE_WEBHOOKS` | `false` | Keep `false` in production to block SSRF to private/loopback IPs |
| `TESSERACT_PATH` | Auto-detected | Explicit path to the `tesseract` binary |

---

## REST API Overview

Interactive OpenAPI docs are available at **`http://127.0.0.1:8000/docs`** while the server is running.

| Group | Endpoints | Purpose |
|---|---|---|
| **Health** | `GET /api/health`, `GET /api/ready` | Database, storage, and OCR readiness checks |
| **Auth** | `POST /api/auth/login`, `/register`, `/refresh`, `/logout`, `/logout-all` | Login by username or email, JWT rotation, revocation |
| **Profile & Admin** | `GET/PUT /api/auth/me*`, `GET/POST/PUT /api/auth/admin/*` | Profile management, user provisioning, role updates, audit logs |
| **Invoices** | `POST /api/invoice/upload`, `/process`, `GET /api/invoice/history` | Upload, OCR processing, role-scoped document history |
| **Review & Export** | `GET/DELETE /api/invoice/{id}`, `POST .../review`, `GET .../export`, `GET .../file` | Detail view, save/approve/reject/draft, JSON/CSV export, file stream |
| **Batch & Bulk** | `GET /api/enterprise/batch`, `POST .../batch/upload`, `GET .../batch/{id}`, `POST .../invoices/bulk-approve`, `.../bulk-export` | Multi-document batch queue and bulk actions |
| **Vendors** | `GET /api/enterprise/vendors`, `GET/PUT .../vendors/{id}`, `POST .../vendors/sync` | Vendor directory, contact updates, catalog reconciliation |
| **Analytics** | `GET /api/enterprise/analytics` | Spend, tax, discount, confidence, trend, and currency summaries |
| **Integrations** | `GET/POST /api/enterprise/api-keys`, `POST .../revoke`, `GET/POST/DELETE /api/enterprise/webhooks`, `GET .../deliveries`, `POST /api/enterprise/v1/ingest` | ERP API keys, HMAC webhooks, delivery logs, headless ingestion |
| **Templates** | `GET /api/sample-documents`, `POST /api/sample-documents/load/{id}` | 6 built-in reference invoices for testing |

---

## Headless ERP Ingestion Example

Create an API key under **Integrations → Enterprise API Keys**, then submit invoices from SAP, Zoho Books, Tally, QuickBooks, or any backend service:

```bash
curl -X POST http://127.0.0.1:8000/api/enterprise/v1/ingest \
  -H "X-API-Key: mki_your_generated_api_key" \
  -F "file=@/path/to/invoice.pdf" \
  -F "auto_approve=false"
```

Verify incoming webhook payloads using the `X-MicroAI-Signature` header (`sha256=<hmac_hex>` computed over the raw request body with your webhook secret).

---

## Running Tests

Tests automatically run inside an isolated temporary storage directory (configured in [`tests/conftest.py`](tests/conftest.py)), so your local `storage/` folder and database stay completely clean.

```powershell
# Windows (PowerShell)
$env:PYTHONPATH = "."
.\.venv\Scripts\pytest.exe -v
```

```bash
# macOS / Linux
PYTHONPATH=. pytest -v
```

The suite covers **28 automated tests** across:
- [`tests/test_auth_rbac.py`](tests/test_auth_rbac.py) — Authentication, token rotation, RBAC enforcement, privacy scoping, deletion permissions, and query-token preview streaming
- [`tests/test_ocr_pipeline.py`](tests/test_ocr_pipeline.py) — All 6 reference invoice formats, inline edits, JSON/CSV exports, path traversal defense, and CSV injection sanitization
- [`tests/test_enterprise_production.py`](tests/test_enterprise_production.py) — Readiness probes, security headers, analytics, vendor sync, API key lifecycle, headless ERP ingest, webhook HMAC/SSRF protection, batch uploads, and bulk operation scoping

---

## Security Highlights

- **Passwords & Tokens**: Salted `bcrypt` hashing, separate access/refresh signing secrets, SHA-256 hashed refresh tokens and API keys in SQLite, unique `jti` per JWT.
- **Upload Safety**: Bounded chunked reads (`MAX_FILE_SIZE_BYTES`), magic-byte signature verification (`%PDF`, PNG, JPEG), filename sanitization, and `Path.is_relative_to()` boundary checks (immune to sibling-prefix bypass).
- **SSRF & Export Defense**: Webhook URL validation blocks loopback, private, link-local, multicast, and cloud metadata endpoints with `follow_redirects=False`; CSV exports escape leading formula characters (`=`, `+`, `-`, `@`, `\t`, `\r`).
- **HTTP Hardening**: Sliding-window rate limiting with stale-bucket pruning, `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy`, `Permissions-Policy`, and `Cache-Control: no-store` on API JSON responses.
- **Safe Logging**: Structured rotating file logs (`storage/logs/microai_app.log`) exclude request query strings and auth secrets.

---

## Project Structure

```text
microai-invoice-ocr/
├── app/
│   ├── auth.py                    # JWT creation/verification, bcrypt, RBAC matrix
│   ├── auth_routes.py             # Auth, profile, user management & audit routes
│   ├── config.py                  # Environment settings, persistent secrets & limits
│   ├── database.py                # SQLite (WAL) schema, CRUD & analytics queries
│   ├── enterprise_routes.py       # Batch, bulk, vendors, analytics, API keys, webhooks, ERP ingest
│   ├── logger.py                  # Console + rotating file logging
│   ├── main.py                    # FastAPI app, core document routes & health checks
│   ├── middleware.py              # Rate limiter, tracing, security headers & error handling
│   ├── models.py                  # Pydantic schemas & status validators
│   ├── samples/                   # 6 reference invoices + generator script
│   ├── services/
│   │   ├── export_service.py      # JSON & formula-safe CSV exporters
│   │   ├── ocr_service.py         # pypdf & Tesseract OCR pipeline
│   │   ├── parsing_service.py     # Field, total & line-item extraction engine
│   │   ├── validation_service.py  # Business rules & confidence scoring
│   │   ├── vendor_service.py      # Vendor master synchronization
│   │   └── webhook_service.py     # Async HMAC-SHA256 webhook dispatcher + SSRF guard
│   └── static/                    # Frontend SPA (index.html, styles.css, app.js)
├── docs/
│   └── screenshots/               # UI screenshots used in this README
├── tests/
│   ├── conftest.py                # Isolated temp storage fixture for clean test runs
│   ├── test_auth_rbac.py          # Auth, RBAC & privacy tests
│   ├── test_enterprise_production.py # Enterprise & security hardening tests
│   └── test_ocr_pipeline.py       # OCR, parsing, export & upload security tests
├── .dockerignore                  # Excludes runtime/docs artifacts from image
├── .env.example                   # Environment variable template
├── .gitattributes                 # Marks sample PDFs/images as binary
├── .gitignore                     # Keeps storage, secrets & caches out of Git
├── Dockerfile                     # Non-root production container with Tesseract OCR
├── docker-compose.yml             # One-command containerized deployment
├── LICENSE                        # Project license
├── pytest.ini                     # Pytest configuration
├── README.md                      # Project documentation
├── requirements.txt               # Pinned Python dependencies
└── run.py                         # Application bootstrap & server launcher
```

---

## License

Licensed under the terms in [LICENSE](LICENSE).
