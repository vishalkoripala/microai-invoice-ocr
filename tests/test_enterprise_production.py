import uuid
import pytest
from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app
from app.database import init_db, ensure_admin_exists
from app.services.webhook_service import compute_signature

client = TestClient(app)
SAMPLE_PDF = Path(__file__).resolve().parent.parent / "app" / "samples" / "sample_1_digital_techcorp.pdf"


@pytest.fixture(autouse=True)
def setup_database():
    init_db()
    ensure_admin_exists()


def _login(username: str, password: str) -> dict:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_health_readiness_and_security_headers():
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["checks"]["database"] == "connected"
    assert data["checks"]["storage"] == "writable"
    assert "X-Request-ID" in res.headers
    assert "X-Response-Time-MS" in res.headers
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "SAMEORIGIN"


def test_enterprise_analytics_and_rbac():
    admin_headers = _login("admin", "Admin@MicroAI2026")

    # Viewer should be forbidden from executive analytics
    uid = uuid.uuid4().hex[:6]
    reg = client.post("/api/auth/register", json={
        "full_name": "Viewer Analytics",
        "username": f"va_{uid}",
        "email": f"va_{uid}@example.com",
        "password": "Password123!"
    })
    assert reg.status_code == 200
    viewer_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    forbidden = client.get("/api/enterprise/analytics", headers=viewer_headers)
    assert forbidden.status_code == 403

    # Admin gets full analytics
    res = client.get("/api/enterprise/analytics", headers=admin_headers)
    assert res.status_code == 200
    analytics = res.json()["analytics"]
    assert "summary" in analytics
    assert "status_distribution" in analytics
    assert "top_vendors" in analytics


def test_vendor_auto_sync_and_profile_update():
    admin_headers = _login("admin", "Admin@MicroAI2026")

    # Load a sample invoice to trigger vendor sync
    load_res = client.post("/api/sample-documents/load/sample_1", headers=admin_headers)
    assert load_res.status_code == 200

    vendors_res = client.get("/api/enterprise/vendors", headers=admin_headers)
    assert vendors_res.status_code == 200
    vendors = vendors_res.json()["vendors"]
    assert len(vendors) >= 1

    vendor_id = vendors[0]["id"]
    upd = client.put(
        f"/api/enterprise/vendors/{vendor_id}",
        json={"email": "ap@techcorp.example.com", "phone": "+1-555-0100", "address": "100 Cloud Ave"},
        headers=admin_headers
    )
    assert upd.status_code == 200
    assert upd.json()["vendor"]["email"] == "ap@techcorp.example.com"


def test_api_key_lifecycle_and_headless_erp_ingest():
    admin_headers = _login("admin", "Admin@MicroAI2026")

    # Generate API Key
    create_res = client.post(
        "/api/enterprise/api-keys",
        json={"name": "Zoho-ERP-Test", "expires_in_days": 30},
        headers=admin_headers
    )
    assert create_res.status_code == 200
    raw_key = create_res.json()["api_key"]
    key_id = create_res.json()["key_details"]["id"]
    assert raw_key.startswith("mki_")

    # Missing API Key -> 401
    no_key = client.post(
        "/api/enterprise/v1/ingest",
        files={"file": ("inv.pdf", SAMPLE_PDF.read_bytes(), "application/pdf")}
    )
    assert no_key.status_code == 401

    # Valid API Key -> 200 & extracted_data returned
    ingest = client.post(
        "/api/enterprise/v1/ingest",
        headers={"X-API-Key": raw_key},
        files={"file": ("sample_erp.pdf", SAMPLE_PDF.read_bytes(), "application/pdf")},
        data={"auto_approve": "true"}
    )
    assert ingest.status_code == 200
    body = ingest.json()
    assert body["status"] == "success"
    assert body["extracted_data"]["review_status"] == "APPROVED"

    # Revoke key and verify subsequent call returns 401
    rev = client.post(f"/api/enterprise/api-keys/{key_id}/revoke", headers=admin_headers)
    assert rev.status_code == 200

    after_rev = client.post(
        "/api/enterprise/v1/ingest",
        headers={"X-API-Key": raw_key},
        files={"file": ("sample_erp2.pdf", SAMPLE_PDF.read_bytes(), "application/pdf")}
    )
    assert after_rev.status_code == 401


def test_webhook_registration_validation_and_hmac():
    admin_headers = _login("admin", "Admin@MicroAI2026")

    # Reject non-HTTP URLs (SSRF/scheme hardening)
    bad = client.post(
        "/api/enterprise/webhooks",
        json={"url": "file:///etc/passwd", "events": ["invoice.approved"]},
        headers=admin_headers
    )
    assert bad.status_code == 400

    good = client.post(
        "/api/enterprise/webhooks",
        json={"url": "https://erp.example.com/hook", "events": ["invoice.processed", "invoice.approved"]},
        headers=admin_headers
    )
    assert good.status_code == 200
    wh = good.json()["webhook"]
    assert len(wh["secret"]) >= 32

    sig = compute_signature(wh["secret"], b'{"event":"test"}')
    assert len(sig) == 64

    deliveries = client.get(f"/api/enterprise/webhooks/{wh['id']}/deliveries", headers=admin_headers)
    assert deliveries.status_code == 200

    rem = client.delete(f"/api/enterprise/webhooks/{wh['id']}", headers=admin_headers)
    assert rem.status_code == 200


def test_batch_upload_and_bulk_approve_export_scoping():
    admin_headers = _login("admin", "Admin@MicroAI2026")
    pdf_bytes = SAMPLE_PDF.read_bytes()

    batch_res = client.post(
        "/api/enterprise/batch/upload",
        headers=admin_headers,
        files=[
            ("files", ("batch_1.pdf", pdf_bytes, "application/pdf")),
            ("files", ("batch_2.pdf", pdf_bytes, "application/pdf")),
            ("files", ("bad_file.txt", b"not a pdf", "text/plain")),
        ]
    )
    assert batch_res.status_code == 200
    bdata = batch_res.json()
    assert bdata["total_documents"] == 3
    assert bdata["successfully_processed"] == 2
    assert bdata["failed_documents"] == 1
    doc_ids = bdata["document_ids"]

    # Bulk approve
    app_res = client.post(
        "/api/enterprise/invoices/bulk-approve",
        json={"document_ids": doc_ids},
        headers=admin_headers
    )
    assert app_res.status_code == 200
    assert app_res.json()["approved_count"] == 2

    # Bulk CSV export
    csv_res = client.post(
        "/api/enterprise/invoices/bulk-export",
        json={"document_ids": doc_ids, "format": "csv"},
        headers=admin_headers
    )
    assert csv_res.status_code == 200
    assert "Document ID,Vendor,Invoice #" in csv_res.text

    # Verify a Reviewer cannot bulk-export Admin's documents (403 scoping)
    uid = uuid.uuid4().hex[:6]
    client.post(
        "/api/auth/admin/users",
        json={
            "full_name": "Scoped Reviewer",
            "username": f"srev_{uid}",
            "email": f"srev_{uid}@example.com",
            "password": "Password123!",
            "role": "REVIEWER",
        },
        headers=admin_headers
    )
    rev_headers = _login(f"srev_{uid}", "Password123!")
    scoped_deny = client.post(
        "/api/enterprise/invoices/bulk-export",
        json={"document_ids": doc_ids, "format": "json"},
        headers=rev_headers
    )
    assert scoped_deny.status_code == 403


def test_webhook_ssrf_blocks_loopback_and_metadata():
    admin_headers = _login("admin", "Admin@MicroAI2026")
    for blocked_url in [
        "http://127.0.0.1:8000/api/health",
        "http://localhost:8000/internal",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/hook",
    ]:
        res = client.post(
            "/api/enterprise/webhooks",
            json={"url": blocked_url, "events": ["invoice.approved"]},
            headers=admin_headers
        )
        assert res.status_code == 400, f"Expected SSRF block for {blocked_url}, got {res.status_code}"


def test_login_with_email_and_cache_control_headers():
    res = client.post("/api/auth/login", json={"username": "admin@microai.hub", "password": "Admin@MicroAI2026"})
    assert res.status_code == 200
    assert res.headers.get("Cache-Control") == "no-store"
    assert "Permissions-Policy" in res.headers


def test_review_status_validation_rejects_invalid_and_allows_draft():
    admin_headers = _login("admin", "Admin@MicroAI2026")
    load_res = client.post("/api/sample-documents/load/sample_1", headers=admin_headers)
    doc_id = load_res.json()["document_id"]

    bad_payload = {
        "vendor_name": "TechCorp",
        "total_amount": 100.0,
        "review_status": "BOGUS_STATUS",
        "line_items": []
    }
    bad_res = client.post(f"/api/invoice/{doc_id}/review", json=bad_payload, headers=admin_headers)
    assert bad_res.status_code == 422

    draft_payload = {
        "vendor_name": "TechCorp",
        "total_amount": 100.0,
        "review_status": "DRAFT",
        "line_items": []
    }
    draft_res = client.post(f"/api/invoice/{doc_id}/review", json=draft_payload, headers=admin_headers)
    assert draft_res.status_code == 200

