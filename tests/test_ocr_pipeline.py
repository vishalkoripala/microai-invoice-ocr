import io
import uuid
import pytest
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app
from app.database import init_db, ensure_admin_exists, create_document

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_database():
    init_db()
    ensure_admin_exists()

@pytest.fixture(scope="session")
def auth_headers():
    init_db()
    ensure_admin_exists()
    res = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@MicroAI2026"})
    assert res.status_code == 200, f"Login failed: {res.text}"
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

def test_health_and_sample_list():
    response = client.get("/api/sample-documents")
    assert response.status_code == 200
    samples = response.json()
    assert len(samples) == 6
    assert any(s["id"] == "sample_1" for s in samples)

def test_unauthorized_access_blocked():
    """Verify unauthenticated requests to protected endpoints return 401."""
    res = client.get("/api/invoice/history")
    assert res.status_code == 401
    assert "detail" in res.json()

def test_load_and_process_digital_pdf_sample(auth_headers):
    response = client.post("/api/sample-documents/load/sample_1", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "document_id" in data
    doc_id = data["document_id"]
    
    # Verify invoice detail retrieval
    detail_res = client.get(f"/api/invoice/{doc_id}", headers=auth_headers)
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["document"]["upload_status"] == "PROCESSED"
    
    extracted = detail["extracted_data"]
    assert extracted is not None
    assert "TECHCORP" in extracted["vendor_name"].upper()
    assert "9041" in extracted["invoice_number"]
    assert extracted["total_amount"] > 0
    assert len(extracted["line_items"]) >= 1

def test_load_and_process_scanned_image_sample(auth_headers):
    response = client.post("/api/sample-documents/load/sample_2", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    doc_id = data["document_id"]
    
    detail_res = client.get(f"/api/invoice/{doc_id}", headers=auth_headers)
    assert detail_res.status_code == 200
    extracted = detail_res.json()["extracted_data"]
    assert extracted is not None
    assert extracted["total_amount"] > 0

def test_all_six_sample_categories(auth_headers):
    """Verify all 6 test categories from Page 12 parse reliably."""
    for i in range(1, 7):
        sample_id = f"sample_{i}"
        res = client.post(f"/api/sample-documents/load/{sample_id}", headers=auth_headers)
        assert res.status_code == 200, f"Sample {sample_id} failed to load"
        doc_id = res.json()["document_id"]
        
        detail_res = client.get(f"/api/invoice/{doc_id}", headers=auth_headers)
        assert detail_res.status_code == 200
        ext = detail_res.json()["extracted_data"]
        assert ext is not None
        assert ext["total_amount"] >= 0

def test_review_and_inline_edit(auth_headers):
    init_res = client.post("/api/sample-documents/load/sample_1", headers=auth_headers)
    doc_id = init_res.json()["document_id"]

    review_payload = {
        "vendor_name": "TechCorp Cloud Solutions Ltd (Verified)",
        "invoice_number": "INV-2026-9041",
        "invoice_date": "2026-10-14",
        "due_date": "2026-10-28",
        "gst_number": "36AABCT1332M1ZQ",
        "subtotal": 1000.00,
        "tax_amount": 180.00,
        "discount": 30.00,
        "total_amount": 1150.00,
        "currency": "USD",
        "review_status": "APPROVED",
        "notes": "Verified against purchase order PO-8891.",
        "line_items": [
            {
                "item_name": "Cloud Server Hosting - Platinum Tier",
                "quantity": 1.0,
                "unit_price": 450.0,
                "tax_percent": 18.0,
                "line_total": 450.0
            },
            {
                "item_name": "Managed Kubernetes Cluster Maintenance",
                "quantity": 2.0,
                "unit_price": 200.0,
                "tax_percent": 18.0,
                "line_total": 400.0
            }
        ]
    }

    rev_res = client.post(f"/api/invoice/{doc_id}/review", json=review_payload, headers=auth_headers)
    assert rev_res.status_code == 200

    detail_res = client.get(f"/api/invoice/{doc_id}", headers=auth_headers)
    ext = detail_res.json()["extracted_data"]
    assert ext["review_status"] == "APPROVED"
    assert ext["vendor_name"] == "TechCorp Cloud Solutions Ltd (Verified)"

def test_export_json_and_csv(auth_headers):
    init_res = client.post("/api/sample-documents/load/sample_1", headers=auth_headers)
    doc_id = init_res.json()["document_id"]

    # Test JSON export
    json_export = client.get(f"/api/invoice/{doc_id}/export?format=json", headers=auth_headers)
    assert json_export.status_code == 200
    assert "invoice_metadata" in json_export.json()

    # Test CSV export
    csv_export = client.get(f"/api/invoice/{doc_id}/export?format=csv", headers=auth_headers)
    assert csv_export.status_code == 200
    assert "Invoice Number,Invoice Date" in csv_export.text

def test_history_list(auth_headers):
    history_res = client.get("/api/invoice/history", headers=auth_headers)
    assert history_res.status_code == 200
    data = history_res.json()
    assert "total_count" in data
    assert "stats" in data
    assert data["total_count"] >= 1

# ----------------- Security Tests -----------------

def test_security_path_traversal_on_upload(auth_headers):
    """Verify that filenames containing directory traversal characters are sanitized."""
    malicious_filename = "../../../etc/passwd.pdf"
    file_bytes = b"%PDF-1.4 test dummy content"
    files = {"file": (malicious_filename, file_bytes, "application/pdf")}
    data = {"auto_process": "false"}

    response = client.post("/api/invoice/upload", files=files, data=data, headers=auth_headers)
    assert response.status_code == 200
    res_data = response.json()
    assert "/" not in res_data["file_name"]
    assert ".." not in res_data["file_name"]

def test_security_csv_injection_neutralization(auth_headers):
    """Verify that formula injection in CSV exports is safely escaped with a single quote."""
    init_res = client.post("/api/sample-documents/load/sample_1", headers=auth_headers)
    doc_id = init_res.json()["document_id"]

    # Injected dangerous formula
    malicious_review = {
        "vendor_name": "=cmd|' /C calc'!A0",
        "invoice_number": "+12345678",
        "invoice_date": "2026-10-18",
        "due_date": "2026-10-25",
        "gst_number": "36AAAAA0000A1Z5",
        "subtotal": 100.0,
        "tax_amount": 0.0,
        "discount": 0.0,
        "total_amount": 100.0,
        "currency": "USD",
        "review_status": "APPROVED",
        "notes": "Testing formula sanitization",
        "line_items": [
            {
                "item_name": "@SUM(1+1)*cmd",
                "quantity": 1.0,
                "unit_price": 100.0,
                "tax_percent": 0.0,
                "line_total": 100.0
            }
        ]
    }

    client.post(f"/api/invoice/{doc_id}/review", json=malicious_review, headers=auth_headers)
    csv_res = client.get(f"/api/invoice/{doc_id}/export?format=csv", headers=auth_headers)
    assert csv_res.status_code == 200
    csv_text = csv_res.text
    # Ensure leading formula triggers are escaped with single quote
    assert "'=cmd|' /C calc'!A0" in csv_text or "'=cmd" in csv_text
    assert "'+12345678" in csv_text
    assert "'@SUM" in csv_text

def test_security_unauthorized_file_path_blocked(auth_headers):
    """Verify that attempts to retrieve arbitrary files outside authorized storage return 403 or 404."""
    # Insert dummy document pointing to windows system file
    bad_doc_id = f"doc_malicious_{uuid.uuid4().hex[:8]}"
    create_document(
        bad_doc_id, "usr_test", "win.ini",
        r"C:\Windows\win.ini", "text/plain", "UPLOADED"
    )
    res = client.get(f"/api/invoice/{bad_doc_id}/file", headers=auth_headers)
    assert res.status_code in (403, 404)
