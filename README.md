# MicroAI Hub — Invoice OCR & Document AI Service
### Built for the MSME360 Ecosystem (5-Day Sprint Prototype)

An enterprise-grade, execution-ready prototype that converts invoices, bills, purchase documents, and receipts into structured digital records that can be searched, validated, reviewed side-by-side, stored, and exported.

---

## 🌟 Key Features

1. **Multi-Format Document Ingestion**:
   - Native support for PDF documents (digital vector text + image fallback), PNG, JPG, and JPEG up to 15MB.
   - Drag-and-drop web dropzone with animated scanning indicators.

2. **OCR & Parsing Engine**:
   - Integration with **Tesseract OCR (v5.5)** with automatic image pre-processing (contrast normalization, grayscale conversion, and sharpening via Pillow).
   - Multi-page digital PDF parser using `pypdf`.
   - Advanced rule-based regex and heuristic parser detecting:
     - Vendor / Supplier Name
     - Invoice / Bill Number
     - Invoice Date & Due Date (ISO-8601 normalization)
     - GSTIN (Indian 15-char tax ID), VAT, PAN, and Tax ID
     - Multi-Currency detection (`USD`, `INR`, `EUR`, `GBP`)
     - Financial Totals: Subtotal, Tax Amount, Discount, and Grand Total
     - Tabular Line Items: Item Name, Quantity, Unit Price, Tax %, Line Total

3. **Validation & Consistency Engine**:
   - Mandatory field presence checks (Vendor, Invoice #, Date, Total).
   - Cross-field mathematical verification (`Subtotal + Tax - Discount ≈ Grand Total`).
   - Line items summation check.
   - Extraction confidence scoring (0 – 100%) and automatic status recommendation (`NEEDS_REVIEW` vs `VERIFIED`).

4. **Side-by-Side Review Dashboard**:
   - **Left Pane**: Interactive document viewer with zoom (in/out/reset) and PDF/Image rendering.
   - **Right Pane**: Inline editable form for header fields, totals, and tabular line-item editor (+ Add Row, Delete Row, auto row-total recalculation).
   - **Data/ML Debugging Layer**: Expandable raw OCR text view with 1-click clipboard copy.
   - **Audit Trail**: Real-time lifecycle logging for upload, OCR parse, manual edits, and approval.

5. **Structured Exports**:
   - **JSON Export**: Full structured schema with metadata, header, financial summary, and line items.
   - **CSV Export**: Accounting & ERP-compatible CSV format (Tally, QuickBooks, Zoho, SAP).

6. **Sample Testing Suite (6 Pre-configured Categories)**:
   - Category 1: Clean Digital Invoice PDF (*TechCorp Cloud Solutions*)
   - Category 2: Scanned Invoice Image (*Apollo Freight & Logistics*)
   - Category 3: Cropped Mobile Photo Receipt (*Corner Mart & Provisions*)
   - Category 4: Detailed Line-Items Invoice (*Apex Hardware Supplies*)
   - Category 5: Tax-Exempt Service Invoice (*Creative Design Studio*)
   - Category 6: Multi-Page Consignment Note (*Bharat Logistics & Trading*)

---

## 🏗️ Project Architecture & Team Work Split

| Layer | Responsibility | Implementation Details |
|---|---|---|
| **Data Engineering** | OCR cleanup, text normalization, date/currency parsers | `app/services/parsing_service.py`, `app/services/ocr_service.py` |
| **ML Engineering** | Extraction pipeline, rule-based field parser, confidence scoring | `app/services/parsing_service.py`, `app/services/validation_service.py` |
| **Backend Engineering** | SQLite models, REST endpoints, storage, export generators | `app/database.py`, `app/main.py`, `app/services/export_service.py` |
| **Frontend & UI/UX** | Side-by-side review workspace, responsive tables, dark aesthetics | `app/static/index.html`, `app/static/css/styles.css`, `app/static/js/app.js` |
| **Fullstack Integration**| End-to-end demo flow, automated sample loader, pytest suite | `run.py`, `tests/test_ocr_pipeline.py` |

---

## 🗄️ Database Entities (SQLite)

Located at `storage/invoices.db`:
- `documents`: Stores file references, mime types, upload status, timestamps.
- `document_ocr_text`: Page-by-page raw OCR text output.
- `extracted_documents`: Normalized fields, totals, currency, confidence score, review status (`NEEDS_REVIEW`, `VERIFIED`, `APPROVED`, `REJECTED`).
- `extracted_line_items`: Tabular line items linked to extracted document.
- `document_audit_logs`: Audit trail tracking all lifecycle transitions and edits.

---

## 📡 REST API Reference

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/invoice/upload` | Upload PDF or image document (multipart/form-data) |
| `POST` | `/api/invoice/process` | Trigger OCR & structured field extraction |
| `GET` | `/api/invoice/history` | List all processed documents with status filter & metrics |
| `GET` | `/api/invoice/{id}` | Get document metadata, raw OCR text, structured fields, line items, and audit logs |
| `POST` | `/api/invoice/{id}/review` | Save manual corrections, line item edits, and approval status |
| `GET` | `/api/invoice/{id}/export` | Export structured data (`format=json` or `format=csv`) |
| `GET` | `/api/invoice/{id}/file` | Stream document file for side-by-side preview |
| `GET` | `/api/sample-documents` | List 6 preloaded sample invoice categories |
| `POST` | `/api/sample-documents/load/{id}` | 1-Click test loader executing end-to-end pipeline |

---

## 🚀 Quickstart Guide

### 1. Prerequisites
- Python 3.10+
- Tesseract OCR (installed at `C:\Program Files\Tesseract-OCR\tesseract.exe` or in system PATH)

### 2. Setup Virtual Environment & Install Dependencies
```bash
# Using uv (recommended)
uv venv .venv
uv pip install -r requirements.txt

# Or using standard pip
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Run Automated Pytest Test Suite
```bash
$env:PYTHONPATH="."; .venv\Scripts\pytest -v
```

### 4. Launch the Web Application
```bash
$env:PYTHONPATH="."; .venv\Scripts\python.exe run.py
```
Open your browser and navigate to:
👉 **`http://127.0.0.1:8000`**

### 5. Default Evaluation Credentials
- **Admin (Full Control)**: `admin` / `Admin@MicroAI2026`
- **Reviewer**: Can be provisioned via Admin panel or preset evaluation button
- **Viewer (Read-Only)**: Available via 1-click self-registration or preset button

---

## 🔒 Security, Data Privacy & RBAC Architecture

| Role | Ingest & Process | Review & Edit | Approve / Reject | Export | Document Scope | Admin & Audit |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Viewer** | Restricted | Read-Only | Restricted | Restricted | Own Docs | Restricted |
| **Reviewer** | Allowed | Allowed | Allowed | Allowed | Own Docs | Restricted |
| **Manager** | Allowed | Allowed | Allowed | Allowed | All Invoices | Audit Logs |
| **Admin** | Allowed | Allowed | Allowed | Allowed | All Invoices | Full Control |

- **Cryptographic Security**: Passwords salted and hashed with `bcrypt`. HS256 JWT access tokens paired with rotating refresh tokens and multi-session revocation.
- **Tenant & Privacy Scoping**: Document retrieval strictly verifies ownership; non-managerial accounts cannot query or access other users' invoices (`HTTP 403`).
- **File Signature & Storage Hardening**: Real binary magic byte verification (`%PDF`, PNG, JPEG) and regex path-traversal sanitation.
- **Formula Injection Guard**: Sanitizes CSV export strings to prevent spreadsheet formula execution (`=`, `+`, `-`, `@`).

---

## 📂 Project Directory Structure

```
microai-invoice-ocr/
├── app/
│   ├── auth.py                    # JWT token management, bcrypt, and RBAC matrix
│   ├── auth_routes.py             # Auth REST endpoints (login, register, users, audit)
│   ├── config.py                  # System configuration, paths, Tesseract binary
│   ├── database.py                # SQLite schema, user auth, and CRUD persistence
│   ├── models.py                  # Pydantic schemas for API validation
│   ├── main.py                    # FastAPI application & REST endpoints
│   ├── services/
│   │   ├── ocr_service.py         # Tesseract OCR & PyPDF extraction pipeline
│   │   ├── parsing_service.py     # Rule-based field & table line-item parser
│   │   ├── validation_service.py  # Math consistency & confidence scoring
│   │   └── export_service.py      # JSON and CSV structured exporters
│   ├── samples/
│   │   └── generate_samples.py    # Generates 6 realistic sample invoices
│   └── static/
│       ├── index.html             # Review workspace & Admin control dashboard UI
│       ├── css/styles.css         # Dark theme & responsive styling (No icons)
│       └── js/app.js              # Auth token management, RBAC UI & workspace logic
├── storage/
│   ├── uploads/                   # Uploaded document files
│   ├── ocr_debug/                 # Raw OCR text dumps for inspection
│   └── invoices.db                # SQLite database with user and audit tables
├── tests/
│   ├── test_auth_rbac.py          # Security, RBAC, and data privacy tests
│   └── test_ocr_pipeline.py       # OCR pipeline, extraction, and export tests
├── requirements.txt               # Pinned dependencies
├── run.py                         # Single-command server launcher
└── README.md                      # Comprehensive documentation
```
