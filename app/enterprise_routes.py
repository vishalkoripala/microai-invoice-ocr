import csv
import io
import json
import re
import secrets
import uuid
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Response, Request
from pydantic import BaseModel, Field

from app.config import (
    UPLOADS_DIR, SUPPORTED_EXTENSIONS, MAX_FILE_SIZE_BYTES,
    MAX_BATCH_FILES, API_KEY_PREFIX
)
from app.auth_routes import require_permission
from app.auth import has_permission
from app.database import (
    get_enterprise_financial_analytics, get_all_vendors, get_vendor_by_id,
    update_vendor_details, create_api_key, get_user_api_keys, revoke_api_key,
    get_api_key_by_hash, touch_api_key, create_webhook, get_user_webhooks,
    delete_webhook, get_webhook_deliveries, create_batch_job,
    update_batch_job_progress, get_batch_job, get_user_batch_jobs,
    create_document, bulk_approve_invoices, get_documents_by_ids,
    rebuild_vendors_from_extracted, get_connection
)
from app.services.vendor_service import sync_vendor_from_invoice
from app.services.webhook_service import dispatch_webhook_event, validate_webhook_url
from app.services.export_service import sanitize_csv_cell
from app.logger import logger

router = APIRouter(prefix="/api/enterprise", tags=["enterprise"])


# ─── Pydantic Schemas ─────────────────────────────────────────────────────────

class VendorUpdateRequest(BaseModel):
    email: str = ""
    phone: str = ""
    address: str = ""


class CreateApiKeyRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=50)
    expires_in_days: Optional[int] = Field(default=365, ge=1, le=3650)


class CreateWebhookRequest(BaseModel):
    url: str
    events: List[str] = ["invoice.processed", "invoice.approved"]
    secret: Optional[str] = None


class BulkApproveRequest(BaseModel):
    document_ids: List[str]


class BulkExportRequest(BaseModel):
    document_ids: List[str]
    format: str = "csv"


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _scope_document_ids(doc_ids: List[str], current_user: dict) -> List[dict]:
    """Return documents visible to the caller, raising 403 if a scoped user targets unowned docs."""
    docs = get_documents_by_ids(doc_ids)
    if has_permission(current_user["role"], "document:view_all"):
        return docs
    unauthorized = [d["id"] for d in docs if d.get("user_id") != current_user["id"]]
    if unauthorized:
        raise HTTPException(status_code=403, detail="Access denied to one or more documents.")
    return docs


# ─── Enterprise Financial Analytics ──────────────────────────────────────────

@router.get("/analytics")
async def get_analytics(
    current_user: dict = Depends(require_permission("system:analytics"))
):
    """Executive KPI and Financial Analytics Engine."""
    analytics = get_enterprise_financial_analytics()
    return {"status": "success", "analytics": analytics}


# ─── Vendor Master Intelligence Directory ─────────────────────────────────────

@router.get("/vendors")
async def list_vendors(
    current_user: dict = Depends(require_permission("vendors:view"))
):
    """Retrieve full vendor directory with spend aggregation."""
    vendors = get_all_vendors()
    return {"status": "success", "count": len(vendors), "vendors": vendors}


@router.post("/vendors/sync")
async def sync_vendors_catalog(
    current_user: dict = Depends(require_permission("vendors:manage"))
):
    """Reconcile vendor master directory from all processed invoices."""
    synced = rebuild_vendors_from_extracted()
    vendors = get_all_vendors()
    return {"status": "success", "synced_vendors": synced, "vendors": vendors}


@router.get("/vendors/{vendor_id}")
async def get_vendor(
    vendor_id: str,
    current_user: dict = Depends(require_permission("vendors:view"))
):
    vendor = get_vendor_by_id(vendor_id)
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    return {"status": "success", "vendor": vendor}


@router.put("/vendors/{vendor_id}")
async def update_vendor(
    vendor_id: str,
    req: VendorUpdateRequest,
    current_user: dict = Depends(require_permission("vendors:manage"))
):
    vendor = get_vendor_by_id(vendor_id)
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    updated = update_vendor_details(vendor_id, req.email, req.phone, req.address)
    return {"status": "success", "vendor": updated}


# ─── Enterprise API Keys (ERP / Server-to-Server Ingestion) ───────────────────

@router.get("/api-keys")
async def list_api_keys(
    current_user: dict = Depends(require_permission("api_keys:manage"))
):
    """List API Keys for the current user/organization."""
    keys = get_user_api_keys(current_user["id"])
    return {"status": "success", "keys": keys}


@router.post("/api-keys")
async def generate_api_key(
    req: CreateApiKeyRequest,
    current_user: dict = Depends(require_permission("api_keys:manage"))
):
    """Generate a high-entropy API key for ERP or external automation."""
    raw_secret = f"{API_KEY_PREFIX}{secrets.token_urlsafe(32)}"
    expires_at = None
    if req.expires_in_days:
        from datetime import datetime, timezone, timedelta
        expires_at = (datetime.now(timezone.utc) + timedelta(days=req.expires_in_days)).isoformat()

    key_record = create_api_key(current_user["id"], req.name, raw_secret, expires_at)
    return {
        "status": "success",
        "api_key": raw_secret,  # Only shown once
        "key_details": key_record,
        "note": "Save this API key securely. It will not be shown again."
    }


@router.post("/api-keys/{key_id}/revoke")
async def revoke_key(
    key_id: str,
    current_user: dict = Depends(require_permission("api_keys:manage"))
):
    success = revoke_api_key(current_user["id"], key_id)
    if not success:
        raise HTTPException(status_code=404, detail="API key not found or already revoked")
    return {"status": "success", "message": "API key revoked"}


# ─── Enterprise Webhooks (ERP Event Dispatches) ───────────────────────────────

@router.get("/webhooks")
async def list_webhooks(
    current_user: dict = Depends(require_permission("webhooks:manage"))
):
    webhooks = get_user_webhooks(current_user["id"])
    return {"status": "success", "webhooks": webhooks}


@router.post("/webhooks")
async def register_webhook(
    req: CreateWebhookRequest,
    current_user: dict = Depends(require_permission("webhooks:manage"))
):
    ok, err_msg = validate_webhook_url(req.url, resolve_dns=False)
    if not ok:
        raise HTTPException(status_code=400, detail=err_msg)
    if not req.events:
        raise HTTPException(status_code=400, detail="At least one subscription event must be provided.")

    secret = req.secret or secrets.token_hex(24)
    wh = create_webhook(current_user["id"], req.url, secret, req.events)
    wh["secret"] = secret
    return {"status": "success", "webhook": wh}


@router.get("/webhooks/{webhook_id}/deliveries")
async def list_webhook_deliveries(
    webhook_id: str,
    current_user: dict = Depends(require_permission("webhooks:manage"))
):
    deliveries = get_webhook_deliveries(current_user["id"], webhook_id)
    if deliveries is None:
        raise HTTPException(status_code=404, detail="Webhook not found")
    return {"status": "success", "deliveries": deliveries}


@router.delete("/webhooks/{webhook_id}")
async def remove_webhook(
    webhook_id: str,
    current_user: dict = Depends(require_permission("webhooks:manage"))
):
    deleted = delete_webhook(current_user["id"], webhook_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Webhook not found")
    return {"status": "success", "message": "Webhook unregistered"}


# ─── Batch Ingestion Queue ────────────────────────────────────────────────────

@router.get("/batch")
async def list_batch_jobs(
    current_user: dict = Depends(require_permission("batch:upload"))
):
    jobs = get_user_batch_jobs(current_user["id"])
    return {"status": "success", "batches": jobs}


@router.post("/batch/upload")
async def upload_batch(
    files: List[UploadFile] = File(...),
    current_user: dict = Depends(require_permission("batch:upload"))
):
    """
    Enterprise Multi-Document Batch Ingestion.
    Accepts up to MAX_BATCH_FILES invoices simultaneously and executes OCR + extraction.
    """
    from app.main import execute_extraction, verify_file_signature, read_upload_bounded

    if not files:
        raise HTTPException(status_code=400, detail="At least one file is required.")

    if len(files) > MAX_BATCH_FILES:
        raise HTTPException(
            status_code=400,
            detail=f"Batch size exceeds maximum limit of {MAX_BATCH_FILES} documents per job."
        )

    batch_job = create_batch_job(current_user["id"], len(files))
    batch_id = batch_job["id"]

    processed_ids = []
    failed_files = []

    for file in files:
        fname = file.filename or "document"
        ext = Path(fname).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            failed_files.append({"file": fname, "reason": f"Unsupported format '{ext}'"})
            update_batch_job_progress(batch_id, 0, 1)
            continue

        base_name = Path(fname).name
        clean_name = re.sub(r"[^\w\s.-]", "_", base_name).strip() or "document"
        doc_id = f"doc_{uuid.uuid4().hex[:12]}"
        saved_filename = f"{doc_id}_{clean_name}"
        uploads_root = UPLOADS_DIR.resolve()
        file_path = (uploads_root / saved_filename).resolve()

        if not file_path.is_relative_to(uploads_root):
            failed_files.append({"file": fname, "reason": "Invalid destination path"})
            update_batch_job_progress(batch_id, 0, 1)
            continue

        try:
            content = await read_upload_bounded(file, MAX_FILE_SIZE_BYTES)
        except HTTPException as exc:
            failed_files.append({"file": fname, "reason": exc.detail})
            update_batch_job_progress(batch_id, 0, 1)
            continue

        if not verify_file_signature(content, ext):
            failed_files.append({"file": fname, "reason": "Invalid signature or size limit exceeded"})
            update_batch_job_progress(batch_id, 0, 1)
            continue

        with open(file_path, "wb") as f:
            f.write(content)

        mime_type = file.content_type or ("application/pdf" if ext == ".pdf" else f"image/{ext[1:]}")
        create_document(doc_id, current_user["id"], clean_name, str(file_path), mime_type, "UPLOADED")

        conn = get_connection()
        try:
            conn.execute("UPDATE documents SET batch_id = ? WHERE id = ?", (batch_id, doc_id))
            conn.commit()
        finally:
            conn.close()

        try:
            execute_extraction(doc_id)
            update_batch_job_progress(batch_id, 1, 0)
            processed_ids.append(doc_id)
        except Exception as exc:
            logger.error(f"Batch item failed {doc_id}: {exc}")
            failed_files.append({"file": fname, "reason": str(exc)})
            update_batch_job_progress(batch_id, 0, 1)

    return {
        "status": "success",
        "batch_id": batch_id,
        "total_documents": len(files),
        "successfully_processed": len(processed_ids),
        "failed_documents": len(failed_files),
        "document_ids": processed_ids,
        "failures": failed_files,
    }


@router.get("/batch/{batch_id}")
async def get_batch_status(
    batch_id: str,
    current_user: dict = Depends(require_permission("batch:upload"))
):
    batch = get_batch_job(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Batch job not found")
    if not has_permission(current_user["role"], "document:view_all") and batch["user_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="Access denied to this batch job")
    return {"status": "success", "batch": batch}


# ─── Bulk Operations ──────────────────────────────────────────────────────────

@router.post("/invoices/bulk-approve")
async def bulk_approve(
    req: BulkApproveRequest,
    current_user: dict = Depends(require_permission("bulk:approve"))
):
    if not req.document_ids:
        raise HTTPException(status_code=400, detail="No document IDs specified")
    docs = _scope_document_ids(req.document_ids, current_user)
    valid_ids = [d["id"] for d in docs]
    count = bulk_approve_invoices(valid_ids, current_user["id"], current_user["username"])
    for doc_id in valid_ids:
        dispatch_webhook_event("invoice.approved", {"document_id": doc_id, "approved_by": current_user["username"]})
    return {"status": "success", "approved_count": count}


@router.post("/invoices/bulk-export")
async def bulk_export(
    req: BulkExportRequest,
    current_user: dict = Depends(require_permission("document:export"))
):
    if not req.document_ids:
        raise HTTPException(status_code=400, detail="No document IDs specified")

    docs = _scope_document_ids(req.document_ids, current_user)
    if req.format.lower() == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Document ID", "Vendor", "Invoice #", "Date", "Due Date", "GSTIN", "Total Amount", "Currency", "Status"])
        for d in docs:
            row = [
                d["id"], d.get("vendor_name", ""), d.get("invoice_number", ""),
                d.get("invoice_date", ""), d.get("due_date", ""), d.get("gst_number", ""),
                d.get("total_amount", 0.0), d.get("currency", "USD"), d.get("review_status", "")
            ]
            writer.writerow([sanitize_csv_cell(c) for c in row])
        csv_content = output.getvalue().encode("utf-8")
        return Response(
            content=csv_content,
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="bulk_invoices.csv"'}
        )
    else:
        json_content = json.dumps(docs, indent=2, default=str)
        return Response(
            content=json_content,
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="bulk_invoices.json"'}
        )


# ─── Headless ERP Server-to-Server API Endpoint ───────────────────────────────

@router.post("/v1/ingest")
async def headless_erp_ingest(
    request: Request,
    file: UploadFile = File(...),
    auto_approve: bool = Form(False)
):
    """
    Headless ERP Ingestion Endpoint.
    Authenticates via 'X-API-Key' header. Used for SAP, Zoho, Tally, QuickBooks automation.
    """
    from app.main import execute_extraction, verify_file_signature, read_upload_bounded

    api_key = request.headers.get("X-API-Key")
    if not api_key:
        raise HTTPException(status_code=401, detail="Missing X-API-Key header")

    key_record = get_api_key_by_hash(api_key)
    if not key_record:
        raise HTTPException(status_code=401, detail="Invalid or revoked API key")

    touch_api_key(key_record["id"])
    user_id = key_record["user_id"]

    fname = file.filename or "invoice"
    ext = Path(fname).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported format '{ext}'")

    content = await read_upload_bounded(file, MAX_FILE_SIZE_BYTES)
    if not verify_file_signature(content, ext):
        raise HTTPException(status_code=400, detail="Invalid file signature")

    doc_id = f"doc_{uuid.uuid4().hex[:12]}"
    clean_name = re.sub(r"[^\w\s.-]", "_", Path(fname).name).strip() or "invoice"
    saved_filename = f"{doc_id}_{clean_name}"
    uploads_root = UPLOADS_DIR.resolve()
    file_path = (uploads_root / saved_filename).resolve()

    if not file_path.is_relative_to(uploads_root):
        raise HTTPException(status_code=400, detail="Invalid destination path")

    with open(file_path, "wb") as f:
        f.write(content)

    mime_type = file.content_type or ("application/pdf" if ext == ".pdf" else f"image/{ext[1:]}")
    create_document(doc_id, user_id, clean_name, str(file_path), mime_type, "UPLOADED")

    extracted = execute_extraction(doc_id)

    if auto_approve:
        bulk_approve_invoices([doc_id], user_id, f"api:{key_record['name']}")
        extracted["review_status"] = "APPROVED"
        dispatch_webhook_event("invoice.approved", {
            "document_id": doc_id,
            "approved_by": f"api:{key_record['name']}",
            "source": "erp_headless"
        })

    return {
        "status": "success",
        "document_id": doc_id,
        "extracted_data": extracted
    }
