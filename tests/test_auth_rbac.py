import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.database import init_db, ensure_admin_exists, create_document

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_database():
    init_db()
    ensure_admin_exists()

def test_admin_login_success():
    """Test login with default admin credentials."""
    res = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@MicroAI2026"})
    assert res.status_code == 200
    data = res.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["user"]["role"] == "ADMIN"
    assert data["user"]["username"] == "admin"

def test_login_invalid_password():
    """Test login fails with incorrect password."""
    res = client.post("/api/auth/login", json={"username": "admin", "password": "WrongPassword!"})
    assert res.status_code == 401
    assert "invalid" in res.json()["detail"].lower()

def test_token_refresh_flow():
    """Test using refresh token to obtain a new access token."""
    login_res = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@MicroAI2026"})
    ref_token = login_res.json()["refresh_token"]

    refresh_res = client.post("/api/auth/refresh", json={"refresh_token": ref_token})
    assert refresh_res.status_code == 200
    new_data = refresh_res.json()
    assert "access_token" in new_data
    assert "refresh_token" in new_data

def test_user_registration_and_rbac_restrictions():
    """
    Test self-registration generates a VIEWER role by default,
    and verify that a VIEWER is forbidden from uploading documents (HTTP 403).
    """
    import uuid
    uid = uuid.uuid4().hex[:6]
    reg_payload = {
        "full_name": "Test Viewer User",
        "username": f"viewer_{uid}",
        "email": f"viewer_{uid}@example.com",
        "password": "Password123!"
    }
    reg_res = client.post("/api/auth/register", json=reg_payload)
    assert reg_res.status_code == 200
    user_data = reg_res.json()
    assert user_data["user"]["role"] == "VIEWER"
    viewer_token = user_data["access_token"]
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}

    # Verify VIEWER cannot upload documents
    upload_res = client.post(
        "/api/invoice/upload",
        files={"file": ("test.pdf", b"%PDF-1.4 sample", "application/pdf")},
        headers=viewer_headers
    )
    assert upload_res.status_code == 403
    assert "Access denied" in upload_res.json()["detail"]

    # Verify VIEWER cannot trigger sample load
    sample_res = client.post("/api/sample-documents/load/sample_1", headers=viewer_headers)
    assert sample_res.status_code == 403

def test_admin_user_management_and_audit():
    """Test ADMIN provisioning new user, changing role, deactivating, and viewing audit logs."""
    admin_login = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@MicroAI2026"})
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    # 1. Admin creates a Reviewer
    import uuid
    uid = uuid.uuid4().hex[:6]
    create_res = client.post(
        "/api/auth/admin/users",
        json={
            "full_name": "Senior Reviewer",
            "username": f"rev_{uid}",
            "email": f"rev_{uid}@example.com",
            "password": "SecurePassword123!",
            "role": "REVIEWER"
        },
        headers=admin_headers
    )
    assert create_res.status_code == 200
    new_user = create_res.json()["user"]
    new_user_id = new_user["id"]
    assert new_user["role"] == "REVIEWER"

    # 2. Admin upgrades Reviewer to Manager
    role_res = client.put(
        f"/api/auth/admin/users/{new_user_id}/role",
        json={"role": "MANAGER"},
        headers=admin_headers
    )
    assert role_res.status_code == 200

    # 3. Admin deactivates user
    deact_res = client.post(f"/api/auth/admin/users/{new_user_id}/deactivate", headers=admin_headers)
    assert deact_res.status_code == 200

    # 4. Verify deactivated user cannot login
    deact_login = client.post("/api/auth/login", json={"username": f"rev_{uid}", "password": "SecurePassword123!"})
    assert deact_login.status_code == 403
    assert "deactivated" in deact_login.json()["detail"].lower()

    # 5. Admin reactivates user
    act_res = client.post(f"/api/auth/admin/users/{new_user_id}/activate", headers=admin_headers)
    assert act_res.status_code == 200

    # 6. Check admin dashboard and audit logs
    dash_res = client.get("/api/auth/admin/dashboard", headers=admin_headers)
    assert dash_res.status_code == 200
    dash_data = dash_res.json()
    assert "user_stats" in dash_data
    assert dash_data["user_stats"]["total"] >= 1
    assert "recent_audit" in dash_data
    assert len(dash_data["recent_audit"]) > 0

def test_data_privacy_scoping():
    """Verify that VIEWERs cannot access documents belonging to other users."""
    import uuid
    # Create two users: user A and user B
    user_a_res = client.post("/api/auth/register", json={
        "full_name": "User Alpha", "username": f"alpha_{uuid.uuid4().hex[:5]}",
        "email": f"alpha_{uuid.uuid4().hex[:5]}@test.com", "password": "Password123!"
    })
    token_a = user_a_res.json()["access_token"]
    user_a_id = user_a_res.json()["user"]["id"]

    user_b_res = client.post("/api/auth/register", json={
        "full_name": "User Beta", "username": f"beta_{uuid.uuid4().hex[:5]}",
        "email": f"beta_{uuid.uuid4().hex[:5]}@test.com", "password": "Password123!"
    })
    token_b = user_b_res.json()["access_token"]

    # Insert document owned by User A
    doc_id = f"doc_private_{uuid.uuid4().hex[:6]}"
    create_document(doc_id, user_a_id, "alpha_secret.pdf", "path/to/alpha.pdf", "application/pdf", "UPLOADED")

    # User B attempts to access User A's document -> must be blocked with 403 Forbidden
    res = client.get(f"/api/invoice/{doc_id}", headers={"Authorization": f"Bearer {token_b}"})
    assert res.status_code == 403
    assert "Access denied" in res.json()["detail"]

def test_document_deletion_rbac_enforcement():
    """Verify that only MANAGER or ADMIN can delete documents, while VIEWER/REVIEWER are blocked (403)."""
    import uuid
    admin_login = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@MicroAI2026"})
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    # Create a Reviewer
    uid = uuid.uuid4().hex[:6]
    rev_res = client.post(
        "/api/auth/admin/users",
        json={"full_name": "Test Rev", "username": f"rev_{uid}", "email": f"rev_{uid}@test.com", "password": "Password123!", "role": "REVIEWER"},
        headers=admin_headers
    )
    rev_login = client.post("/api/auth/login", json={"username": f"rev_{uid}", "password": "Password123!"})
    rev_headers = {"Authorization": f"Bearer {rev_login.json()['access_token']}"}

    # Upload or create test document
    doc_id = f"doc_del_{uuid.uuid4().hex[:6]}"
    create_document(doc_id, "usr_test", "to_delete.pdf", "path/to/to_delete.pdf", "application/pdf", "UPLOADED")

    # Reviewer tries to delete -> 403 Forbidden
    del_rev_res = client.delete(f"/api/invoice/{doc_id}", headers=rev_headers)
    assert del_rev_res.status_code == 403

    # Admin deletes document -> 200 OK
    del_admin_res = client.delete(f"/api/invoice/{doc_id}", headers=admin_headers)
    assert del_admin_res.status_code == 200
    assert "successfully deleted" in del_admin_res.json()["message"]

    # Verify document no longer exists
    get_res = client.get(f"/api/invoice/{doc_id}", headers=admin_headers)
    assert get_res.status_code == 404

def test_file_streaming_with_query_token():
    """Verify that file preview streaming works with ?token= query parameter."""
    admin_login = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@MicroAI2026"})
    admin_token = admin_login.json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    res = client.post("/api/sample-documents/load/sample_1", headers=admin_headers)
    doc_id = res.json()["document_id"]

    # Without token -> 401
    unauth = client.get(f"/api/invoice/{doc_id}/file")
    assert unauth.status_code == 401

    # With ?token= query parameter -> 200
    auth_query = client.get(f"/api/invoice/{doc_id}/file?token={admin_token}")
    assert auth_query.status_code == 200
    assert len(auth_query.content) > 0
