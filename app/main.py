import os
import re
import shutil
import time
import uuid
from pathlib import Path
from typing import Optional, List
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query, Response, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.middleware.cors import CORSMiddleware

from app.config import (
    UPLOADS_DIR, SAMPLES_DIR, OCR_DEBUG_DIR, STORAGE_DIR,
    SUPPORTED_EXTENSIONS, MAX_FILE_SIZE_BYTES,
    APP_NAME, APP_VERSION, ENVIRONMENT, CORS_ORIGINS, TESSERACT_CMD
)
from app.database import (
    init_db, ensure_admin_exists, get_connection, rebuild_vendors_from_extracted,
    create_document, update_document_status, get_document_by_id,
    get_ocr_text_by_document, save_or_update_extracted_document,
    get_extracted_document, log_audit_event, get_audit_logs, get_all_documents,
    delete_document, log_system_audit
)
from app.models import (
    ProcessRequest, ReviewSaveRequest, ExtractedDocumentSchema,
    DocumentDetailResponse, HistoryResponse, DocumentListItem
)
from app.services.ocr_service import run_ocr_pipeline
from app.services.parsing_service import parse_document_text
from app.services.validation_service import validate_extracted_data
from app.services.export_service import export_as_json, export_as_csv
from app.services.vendor_service import sync_vendor_from_invoice
from app.services.webhook_service import dispatch_webhook_event
from app.auth_routes import router as auth_router, get_current_user, require_permission
from app.enterprise_routes import router as enterprise_router
from app.auth import has_permission, ROLE_HIERARCHY
from app.middleware import ProductionEnterpriseMiddleware
from app.logger import logger

START_TIME = time.time()

# Initialize database, seed initial admin if empty, and reconcile vendor directory
init_db()
ensure_admin_exists()
rebuild_vendors_from_extracted()

app = FastAPI(
    title=APP_NAME,
    description="MSME360 Enterprise Document AI, Invoice OCR, Vendor Intelligence & ERP Integration Platform",
    version=APP_VERSION
)

# Include Auth & Enterprise routers
app.include_router(auth_router)
app.include_router(enterprise_router)

# Enterprise Production Middleware (Request Tracing, Rate Limiting, Security Headers, Latency Logging)
app.add_middleware(ProductionEnterpriseMiddleware)

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return Response(status_code=204)

@app.get("/api/health")
@app.get("/api/ready")
async def health_check():
    """Production liveness and readiness probe checking SQLite, storage, and OCR engine."""
    db_ok = False
    try:
        conn = get_connection()
        conn.execute("SELECT 1").fetchone()
        conn.close()
        db_ok = True
    except Exception as exc:
        logger.error(f"Health check DB failure: {exc}")

    storage_ok = STORAGE_DIR.exists() and os.access(STORAGE_DIR, os.W_OK)
    ocr_engine = "tesseract" if TESSERACT_CMD else "pdf-text-fallback"
    overall_ok = db_ok and storage_ok

    return {
        "status": "healthy" if overall_ok else "degraded",
        "service": APP_NAME,
        "version": APP_VERSION,
        "environment": ENVIRONMENT,
        "uptime_seconds": round(time.time() - START_TIME, 1),
        "checks": {
            "database": "connected" if db_ok else "error",
            "storage": "writable" if storage_ok else "error",
            "ocr_engine": ocr_engine,
            "tesseract_configured": bool(TESSERACT_CMD),
        },
    }

def verify_file_signature(content: bytes, ext: str) -> bool:
    """Validate true binary file header signatures to reject disguised files."""
    if len(content) < 3:
        return False
    if ext == ".pdf":
        return content.startswith(b"%PDF")
    elif ext == ".png":
        return content.startswith(b"\x89PNG")
    elif ext in (".jpg", ".jpeg"):
        return content.startswith(b"\xff\xd8")
    return False


async def read_upload_bounded(file: UploadFile, max_bytes: int) -> bytes:
    """Read UploadFile in chunks, rejecting payloads larger than max_bytes before exhausting memory."""
    chunks = []
    total = 0
    chunk_size = 1024 * 1024  # 1 MB
    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=400,
                detail=f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)}MB"
            )
        chunks.append(chunk)
    return b"".join(chunks)

# ----------------- Helper Functions -----------------
def execute_extraction(doc_id: str):
    doc = get_document_by_id(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    update_document_status(doc_id, "PROCESSING")
    try:
        # Run OCR
        pages_output = run_ocr_pipeline(doc_id, doc["file_path"], doc["mime_type"])
        full_text = "\n\n".join(p["raw_text"] for p in pages_output)

        # Parse text into structured fields
        parsed = parse_document_text(full_text)

        # Validate extracted fields
        validation = validate_extracted_data(parsed)

        parsed["document_id"] = doc_id
        parsed["review_status"] = validation["recommended_status"]
        parsed["validation_notes"] = validation["validation_notes"]

        # Persist extracted document and line items
        save_or_update_extracted_document(parsed, parsed["line_items"])
        update_document_status(doc_id, "PROCESSED")

        # Sync Vendor Master Directory & emit webhook event
        sync_vendor_from_invoice(parsed)
        dispatch_webhook_event("invoice.processed", {
            "document_id": doc_id,
            "vendor_name": parsed.get("vendor_name"),
            "invoice_number": parsed.get("invoice_number"),
            "total_amount": parsed.get("total_amount"),
            "review_status": parsed.get("review_status"),
        })

        log_audit_event(doc_id, "OCR_PROCESSED", {
            "vendor_name": parsed["vendor_name"],
            "invoice_number": parsed["invoice_number"],
            "confidence_score": parsed["confidence_score"],
            "line_items_count": len(parsed["line_items"]),
            "flags_count": len(validation["flags"])
        })
        return parsed
    except Exception as e:
        update_document_status(doc_id, "FAILED")
        log_audit_event(doc_id, "PROCESSING_FAILED", {"error": str(e)})
        raise HTTPException(status_code=500, detail=f"Processing failed: {str(e)}")

# ----------------- API Endpoints -----------------

@app.post("/api/invoice/upload")
async def upload_invoice(
    file: UploadFile = File(...),
    auto_process: bool = Form(True),
    current_user: dict = Depends(require_permission("document:upload"))
):
    """
    Upload invoice documents in PDF or image format.
    Validates file extension and size, stores file, creates document record.
    Optionally triggers auto-processing immediately.
    """
    raw_name = file.filename or "document"
    ext = Path(raw_name).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{ext}'. Supported formats: {', '.join(SUPPORTED_EXTENSIONS)}"
        )

    # Sanitize filename against path traversal
    base_name = Path(raw_name).name
    clean_filename = re.sub(r"[^\w\s.-]", "_", base_name).strip() or "document"
    
    doc_id = f"doc_{uuid.uuid4().hex[:12]}"
    saved_filename = f"{doc_id}_{clean_filename}"
    uploads_root = UPLOADS_DIR.resolve()
    file_path = (uploads_root / saved_filename).resolve()

    # Verify destination is strictly within UPLOADS_DIR (prevents sibling-prefix bypass)
    if not file_path.is_relative_to(uploads_root):
        raise HTTPException(status_code=400, detail="Invalid file destination path")

    # Read bounded size and validate signature
    content = await read_upload_bounded(file, MAX_FILE_SIZE_BYTES)

    # Verify true binary file signature
    if not verify_file_signature(content, ext):
        raise HTTPException(
            status_code=400,
            detail=f"Security alert: file contents do not match genuine format for '{ext}'."
        )

    with open(file_path, "wb") as f:
        f.write(content)

    mime_type = file.content_type or ("application/pdf" if ext == ".pdf" else f"image/{ext[1:]}")
    doc = create_document(doc_id, current_user["id"], clean_filename, str(file_path), mime_type, "UPLOADED")

    if auto_process:
        execute_extraction(doc_id)

    return {
        "status": "success",
        "document_id": doc_id,
        "file_name": clean_filename,
        "mime_type": mime_type,
        "upload_status": get_document_by_id(doc_id)["upload_status"],
        "created_at": doc["created_at"]
    }

@app.post("/api/invoice/process")
async def process_invoice(
    req: ProcessRequest,
    current_user: dict = Depends(require_permission("document:process"))
):
    """
    Process OCR and field extraction on an existing uploaded document.
    """
    doc = get_document_by_id(req.document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    # Viewers cannot process other users' documents
    if not has_permission(current_user["role"], "document:view_all") and doc["user_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="Access denied to this document.")
    result = execute_extraction(req.document_id)
    return {"status": "success", "data": result}

@app.get("/api/invoice/history")
async def get_invoice_history(
    status: Optional[str] = None,
    current_user: dict = Depends(require_permission("document:view_own"))
):
    """
    Get run history or processed document log with status filtering and metrics.
    VIEWER: only their own documents. MANAGER+: all documents.
    """
    # Scope based on role
    if has_permission(current_user["role"], "document:view_all"):
        docs = get_all_documents(status)
        all_docs = get_all_documents()
    else:
        # Filter to only this user's documents
        all_docs_unfiltered = get_all_documents()
        all_docs = [d for d in all_docs_unfiltered if d.get("user_id") == current_user["id"]]
        docs = [d for d in all_docs if not status or d.get("review_status") == status.upper() or d.get("upload_status") == status.upper()]

    stats = {
        "total": len(all_docs),
        "needs_review": sum(1 for d in all_docs if d.get("review_status") == "NEEDS_REVIEW"),
        "verified": sum(1 for d in all_docs if d.get("review_status") == "VERIFIED"),
        "approved": sum(1 for d in all_docs if d.get("review_status") == "APPROVED"),
        "rejected": sum(1 for d in all_docs if d.get("review_status") == "REJECTED")
    }

    return {
        "total_count": len(docs),
        "documents": docs,
        "stats": stats
    }

@app.get("/api/invoice/{doc_id}")
async def get_invoice_details(
    doc_id: str,
    current_user: dict = Depends(require_permission("document:view_own"))
):
    """
    Fetch comprehensive document state. VIEWER: own docs only. MANAGER+: all.
    """
    doc = get_document_by_id(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Ownership check
    if not has_permission(current_user["role"], "document:view_all") and doc["user_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="Access denied to this document.")

    ocr_pages = get_ocr_text_by_document(doc_id)
    ext = get_extracted_document(doc_id)
    audit_logs = get_audit_logs(doc_id)

    if ext:
        val = validate_extracted_data(ext)
        ext["validation_flags"] = val["flags"]

    return {
        "document": doc,
        "ocr_pages": ocr_pages,
        "extracted_data": ext,
        "audit_logs": audit_logs
    }

@app.post("/api/invoice/{doc_id}/review")
async def save_invoice_review(
    doc_id: str,
    req: ReviewSaveRequest,
    current_user: dict = Depends(require_permission("document:review"))
):
    """
    Save manual corrections and approval status from the review dashboard.
    """
    doc = get_document_by_id(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    if not has_permission(current_user["role"], "document:view_all") and doc["user_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="Access denied to this document.")

    ext_data = {
        "document_id": doc_id,
        "vendor_name": req.vendor_name,
        "invoice_number": req.invoice_number,
        "invoice_date": req.invoice_date,
        "due_date": req.due_date,
        "gst_number": req.gst_number,
        "subtotal": req.subtotal,
        "tax_amount": req.tax_amount,
        "discount": req.discount,
        "total_amount": req.total_amount,
        "currency": req.currency,
        "confidence_score": 100.0 if req.review_status == "APPROVED" else 90.0,
        "review_status": req.review_status,
        "validation_notes": req.notes or ""
    }

    line_items_dict = [item.model_dump() for item in req.line_items]
    save_or_update_extracted_document(ext_data, line_items_dict)

    if req.vendor_name:
        sync_vendor_from_invoice(ext_data)

    if req.review_status in ("APPROVED", "REJECTED"):
        event_name = f"invoice.{req.review_status.lower()}"
        dispatch_webhook_event(event_name, {
            "document_id": doc_id,
            "vendor_name": req.vendor_name,
            "invoice_number": req.invoice_number,
            "total_amount": req.total_amount,
            "reviewed_by": current_user["username"],
        })

    log_audit_event(doc_id, req.review_status, {
        "vendor_name": req.vendor_name,
        "invoice_number": req.invoice_number,
        "total_amount": req.total_amount,
        "notes": req.notes,
        "reviewed_by": current_user["username"]
    })

    return {"status": "success", "message": f"Document updated with status: {req.review_status}"}

@app.get("/api/invoice/{doc_id}/export")
async def export_invoice(
    doc_id: str,
    format: str = Query("json", pattern="^(json|csv)$"),
    current_user: dict = Depends(require_permission("document:export"))
):
    """
    Export structured invoice data as JSON or CSV format.
    """
    doc = get_document_by_id(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    if not has_permission(current_user["role"], "document:view_all") and doc["user_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="Access denied to this document.")

    ext = get_extracted_document(doc_id)
    if not ext:
        raise HTTPException(status_code=400, detail="Document has not been processed yet")

    log_audit_event(doc_id, "EXPORTED", {"format": format, "exported_by": current_user["username"]})

    raw_inv_num = ext.get("invoice_number") or doc_id
    inv_num_clean = re.sub(r"[^\w.-]", "_", raw_inv_num).strip() or "invoice"

    if format.lower() == "csv":
        csv_data = export_as_csv(doc, ext)
        return Response(
            content=csv_data,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="invoice_{inv_num_clean}.csv"'}
        )
    else:
        json_data = export_as_json(doc, ext)
        return Response(
            content=json_data,
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="invoice_{inv_num_clean}.json"'}
        )

@app.get("/api/invoice/{doc_id}/file")
async def get_invoice_file(
    doc_id: str,
    current_user: dict = Depends(require_permission("document:view_own"))
):
    """
    Stream the uploaded document file for preview.
    Enforces directory boundary check and ownership check.
    """
    doc = get_document_by_id(doc_id)
    if not doc or not doc.get("file_path"):
        raise HTTPException(status_code=404, detail="File record not found")

    if not has_permission(current_user["role"], "document:view_all") and doc["user_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="Access denied to this document.")

    resolved_path = Path(doc["file_path"]).resolve()
    uploads_root = UPLOADS_DIR.resolve()
    samples_root = SAMPLES_DIR.resolve()

    is_safe = resolved_path.is_relative_to(uploads_root) or resolved_path.is_relative_to(samples_root)
    if not is_safe:
        raise HTTPException(status_code=403, detail="Access denied: unauthorized file path")

    if not resolved_path.exists():
        raise HTTPException(status_code=404, detail="File not found on storage")

    return FileResponse(str(resolved_path), media_type=doc.get("mime_type", "application/octet-stream"))

@app.delete("/api/invoice/{doc_id}")
async def delete_invoice(
    doc_id: str,
    current_user: dict = Depends(require_permission("document:delete"))
):
    """
    Delete an invoice and purge all associated records.
    Requires MANAGER role or above.
    """
    doc = get_document_by_id(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    deleted = delete_document(doc_id)
    if not deleted:
        raise HTTPException(status_code=500, detail="Failed to delete document")

    log_system_audit(
        current_user["id"], current_user["username"], "DOCUMENT_DELETED",
        f"doc_id={doc_id} filename={doc.get('file_name', '')}"
    )
    dispatch_webhook_event("invoice.deleted", {
        "document_id": doc_id,
        "file_name": doc.get("file_name", ""),
        "deleted_by": current_user["username"],
    })
    return {"status": "success", "message": f"Document {doc_id} successfully deleted"}

# ----------------- Sample Documents Endpoints -----------------

@app.get("/api/sample-documents")
async def list_sample_documents():
    """
    Returns the 6 curated sample documents ready for instant 1-click testing.
    """
    samples = [
        {
            "id": "sample_1",
            "name": "Clean Digital Invoice (PDF)",
            "file_name": "sample_1_digital_techcorp.pdf",
            "category": "Clean digital invoice PDF",
            "description": "TechCorp Cloud Solutions - Standard digital PDF with multi-item cloud services, 18% tax, and discount."
        },
        {
            "id": "sample_2",
            "name": "Scanned Logistics Invoice (Image)",
            "file_name": "sample_2_scanned_apollo.png",
            "category": "Scanned invoice image",
            "description": "Apollo Freight Services - Realistic scanned invoice PNG with freight breakdown and customs fees."
        },
        {
            "id": "sample_3",
            "name": "Mobile Photo Receipt (Image)",
            "file_name": "sample_3_mobile_corner_mart.jpg",
            "category": "Cropped mobile photo of invoice",
            "description": "Corner Mart - Cropped mobile photo format of cash receipt with retail stationery items."
        },
        {
            "id": "sample_4",
            "name": "Detailed Line-Items Invoice (PDF)",
            "file_name": "sample_4_table_apex_hardware.pdf",
            "category": "Invoice with table line items",
            "description": "Apex Hardware Supplies - Commercial invoice featuring 5-column table, HSN/Tax breakdown, and Indian GSTIN."
        },
        {
            "id": "sample_5",
            "name": "Tax-Exempt Service Invoice (PDF)",
            "file_name": "sample_5_missing_tax_freelance.pdf",
            "category": "Invoice with missing tax fields",
            "description": "Creative Design Studio - Freelance contractor invoice with zero tax and flat hourly billing."
        },
        {
            "id": "sample_6",
            "name": "Multi-Page Consignment Note (PDF)",
            "file_name": "sample_6_multipage_bharat_logistics.pdf",
            "category": "Invoice with multiple pages",
            "description": "Bharat Logistics - 2-page delivery note and invoice with cross-page items and GRN details."
        }
    ]
    return samples

@app.post("/api/sample-documents/load/{sample_id}")
async def load_sample_document(
    sample_id: str,
    current_user: dict = Depends(require_permission("samples:load"))
):
    """
    1-Click test loader: Copies sample document to uploads, processes it,
    and returns document ID for immediate dashboard review.
    """
    sample_map = {
        "sample_1": "sample_1_digital_techcorp.pdf",
        "sample_2": "sample_2_scanned_apollo.png",
        "sample_3": "sample_3_mobile_corner_mart.jpg",
        "sample_4": "sample_4_table_apex_hardware.pdf",
        "sample_5": "sample_5_missing_tax_freelance.pdf",
        "sample_6": "sample_6_multipage_bharat_logistics.pdf"
    }

    if sample_id not in sample_map:
        raise HTTPException(status_code=404, detail="Sample invoice not found")

    filename = sample_map[sample_id]
    src_path = SAMPLES_DIR / filename
    if not src_path.exists():
        raise HTTPException(status_code=404, detail="Sample invoice file missing on disk")

    doc_id = f"doc_{uuid.uuid4().hex[:12]}"
    dest_path = UPLOADS_DIR / f"{doc_id}_{filename}"
    shutil.copyfile(src_path, dest_path)

    ext = Path(filename).suffix.lower()
    mime_type = "application/pdf" if ext == ".pdf" else f"image/{ext[1:]}"

    doc = create_document(doc_id, current_user["id"], filename, str(dest_path), mime_type, "UPLOADED")
    parsed_data = execute_extraction(doc_id)

    return {
        "status": "success",
        "document_id": doc_id,
        "file_name": filename,
        "extracted_data": parsed_data
    }

# ----------------- Static Frontend Mounting -----------------
STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

@app.get("/", response_class=HTMLResponse)
async def serve_index():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        return HTMLResponse("<h1>MicroAI Hub - Invoice OCR Service Running</h1>")
    with open(index_file, "r", encoding="utf-8") as f:
        return HTMLResponse(f.read())
