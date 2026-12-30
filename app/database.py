import os
import sqlite3
import json
import uuid
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from app.config import DB_PATH

def utc_now_iso() -> str:
    """Return standard timezone-aware UTC ISO-8601 string without deprecation warnings."""
    return datetime.now(timezone.utc).isoformat()

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn

def init_db():
    conn = get_connection()
    try:
        cursor = conn.cursor()

        # 1. documents table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            file_name TEXT NOT NULL,
            file_path TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            upload_status TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """)

        # 2. document_ocr_text table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS document_ocr_text (
            id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL,
            page_number INTEGER NOT NULL,
            raw_text TEXT NOT NULL,
            FOREIGN KEY (document_id) REFERENCES documents (id) ON DELETE CASCADE
        )
        """)

        # 3. extracted_documents table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS extracted_documents (
            id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL UNIQUE,
            vendor_name TEXT,
            invoice_number TEXT,
            invoice_date TEXT,
            due_date TEXT,
            gst_number TEXT,
            subtotal REAL DEFAULT 0.0,
            tax_amount REAL DEFAULT 0.0,
            discount REAL DEFAULT 0.0,
            total_amount REAL DEFAULT 0.0,
            currency TEXT DEFAULT 'USD',
            confidence_score REAL DEFAULT 0.0,
            review_status TEXT NOT NULL DEFAULT 'NEEDS_REVIEW',
            validation_notes TEXT,
            updated_at TEXT,
            FOREIGN KEY (document_id) REFERENCES documents (id) ON DELETE CASCADE
        )
        """)

        # 4. extracted_line_items table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS extracted_line_items (
            id TEXT PRIMARY KEY,
            extracted_document_id TEXT NOT NULL,
            item_name TEXT NOT NULL,
            quantity REAL DEFAULT 1.0,
            unit_price REAL DEFAULT 0.0,
            tax_percent REAL DEFAULT 0.0,
            line_total REAL DEFAULT 0.0,
            FOREIGN KEY (extracted_document_id) REFERENCES extracted_documents (id) ON DELETE CASCADE
        )
        """)

        # 5. document_audit_logs table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS document_audit_logs (
            id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            event_payload TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (document_id) REFERENCES documents (id) ON DELETE CASCADE
        )
        """)

        # 6. users table (Authentication & RBAC)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL,
            hashed_password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'VIEWER',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            last_login TEXT
        )
        """)

        # 7. refresh_tokens table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS refresh_tokens (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            token_hash TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            revoked INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        )
        """)

        # 8. system_audit_logs table (user-level actions)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS system_audit_logs (
            id TEXT PRIMARY KEY,
            user_id TEXT,
            username TEXT,
            action TEXT NOT NULL,
            target TEXT,
            details TEXT,
            ip_address TEXT,
            created_at TEXT NOT NULL
        )
        """)

        # 9. Enterprise Vendors master table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS vendors (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            gstin TEXT,
            email TEXT,
            phone TEXT,
            address TEXT,
            total_invoices INTEGER NOT NULL DEFAULT 0,
            total_spend REAL NOT NULL DEFAULT 0.0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """)

        # 10. Enterprise API Keys table (headless ERP / automated ingestion)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS api_keys (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            name TEXT NOT NULL,
            key_hash TEXT NOT NULL UNIQUE,
            prefix TEXT NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT,
            revoked INTEGER NOT NULL DEFAULT 0,
            last_used_at TEXT,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        )
        """)

        # 11. Enterprise Webhooks table (ERP event dispatches)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS webhooks (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            url TEXT NOT NULL,
            secret TEXT NOT NULL,
            events TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        )
        """)

        # 12. Webhook Deliveries audit trail
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS webhook_deliveries (
            id TEXT PRIMARY KEY,
            webhook_id TEXT NOT NULL,
            event TEXT NOT NULL,
            status_code INTEGER,
            payload TEXT NOT NULL,
            response_body TEXT,
            delivered_at TEXT NOT NULL,
            FOREIGN KEY (webhook_id) REFERENCES webhooks (id) ON DELETE CASCADE
        )
        """)

        # 13. Batch Ingestion Jobs table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS batch_jobs (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            total_docs INTEGER NOT NULL DEFAULT 0,
            processed_docs INTEGER NOT NULL DEFAULT 0,
            failed_docs INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'PENDING',
            created_at TEXT NOT NULL,
            completed_at TEXT,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        )
        """)

        # Safe schema column additions (migrations)
        try:
            cursor.execute("ALTER TABLE documents ADD COLUMN batch_id TEXT")
        except sqlite3.OperationalError:
            pass

        # Performance & Query Optimization Indexes
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_documents_created_at ON documents(created_at)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_documents_batch ON documents(batch_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ocr_text_doc_id ON document_ocr_text(document_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_extracted_docs_doc_id ON extracted_documents(document_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_line_items_ext_id ON extracted_line_items(extracted_document_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_logs_doc_id ON document_audit_logs(document_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_username ON users(username)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user_id ON refresh_tokens(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_system_audit_user_id ON system_audit_logs(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_api_keys_hash ON api_keys(key_hash)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_vendors_name ON vendors(name)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_webhooks_user ON webhooks(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_batch_user ON batch_jobs(user_id)")

        conn.commit()
    finally:
        conn.close()

# Helper queries
def create_document(doc_id: str, user_id: str, file_name: str, file_path: str, mime_type: str, upload_status: str = "UPLOADED") -> Dict[str, Any]:
    now = utc_now_iso()
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO documents (id, user_id, file_name, file_path, mime_type, upload_status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (doc_id, user_id, file_name, file_path, mime_type, upload_status, now)
        )
        conn.commit()
    finally:
        conn.close()
    log_audit_event(doc_id, "UPLOAD", {"file_name": file_name, "mime_type": mime_type})
    return get_document_by_id(doc_id)

def update_document_status(doc_id: str, status: str):
    conn = get_connection()
    try:
        conn.execute("UPDATE documents SET upload_status = ? WHERE id = ?", (status, doc_id))
        conn.commit()
    finally:
        conn.close()

def get_document_by_id(doc_id: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()

def delete_document(doc_id: str) -> bool:
    """Deletes document and associated records from disk and database."""
    conn = get_connection()
    try:
        doc = conn.execute("SELECT file_path FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if not doc:
            return False

        file_path = doc["file_path"]
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except OSError:
                pass

        ext = conn.execute("SELECT id FROM extracted_documents WHERE document_id = ?", (doc_id,)).fetchone()
        if ext:
            conn.execute("DELETE FROM extracted_line_items WHERE extracted_document_id = ?", (ext["id"],))

        conn.execute("DELETE FROM document_ocr_text WHERE document_id = ?", (doc_id,))
        conn.execute("DELETE FROM extracted_documents WHERE document_id = ?", (doc_id,))
        conn.execute("DELETE FROM document_audit_logs WHERE document_id = ?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        conn.commit()
        return True
    finally:
        conn.close()

def save_ocr_text(document_id: str, page_number: int, raw_text: str):
    conn = get_connection()
    ocr_id = f"ocr_{uuid.uuid4().hex[:12]}"
    try:
        conn.execute(
            "INSERT INTO document_ocr_text (id, document_id, page_number, raw_text) VALUES (?, ?, ?, ?)",
            (ocr_id, document_id, page_number, raw_text)
        )
        conn.commit()
    finally:
        conn.close()

def get_ocr_text_by_document(document_id: str) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM document_ocr_text WHERE document_id = ? ORDER BY page_number ASC", (document_id,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()

def save_or_update_extracted_document(doc_data: Dict[str, Any], line_items: List[Dict[str, Any]]) -> str:
    conn = get_connection()
    doc_id = doc_data["document_id"]
    now = utc_now_iso()
    try:
        existing = conn.execute("SELECT id FROM extracted_documents WHERE document_id = ?", (doc_id,)).fetchone()

        if existing:
            ext_id = existing["id"]
            conn.execute("""
                UPDATE extracted_documents SET
                    vendor_name = ?, invoice_number = ?, invoice_date = ?, due_date = ?,
                    gst_number = ?, subtotal = ?, tax_amount = ?, discount = ?,
                    total_amount = ?, currency = ?, confidence_score = ?, review_status = ?,
                    validation_notes = ?, updated_at = ?
                WHERE id = ?
            """, (
                doc_data.get("vendor_name"), doc_data.get("invoice_number"), doc_data.get("invoice_date"),
                doc_data.get("due_date"), doc_data.get("gst_number"), doc_data.get("subtotal", 0.0),
                doc_data.get("tax_amount", 0.0), doc_data.get("discount", 0.0), doc_data.get("total_amount", 0.0),
                doc_data.get("currency", "USD"), doc_data.get("confidence_score", 0.0),
                doc_data.get("review_status", "NEEDS_REVIEW"), doc_data.get("validation_notes", ""),
                now, ext_id
            ))
            # Clear existing line items to replace with updated ones
            conn.execute("DELETE FROM extracted_line_items WHERE extracted_document_id = ?", (ext_id,))
        else:
            ext_id = f"ext_{uuid.uuid4().hex[:12]}"
            conn.execute("""
                INSERT INTO extracted_documents (
                    id, document_id, vendor_name, invoice_number, invoice_date, due_date,
                    gst_number, subtotal, tax_amount, discount, total_amount, currency,
                    confidence_score, review_status, validation_notes, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                ext_id, doc_id, doc_data.get("vendor_name"), doc_data.get("invoice_number"),
                doc_data.get("invoice_date"), doc_data.get("due_date"), doc_data.get("gst_number"),
                doc_data.get("subtotal", 0.0), doc_data.get("tax_amount", 0.0), doc_data.get("discount", 0.0),
                doc_data.get("total_amount", 0.0), doc_data.get("currency", "USD"),
                doc_data.get("confidence_score", 0.0), doc_data.get("review_status", "NEEDS_REVIEW"),
                doc_data.get("validation_notes", ""), now
            ))

        for item in line_items:
            item_id = f"item_{uuid.uuid4().hex[:12]}"
            conn.execute("""
                INSERT INTO extracted_line_items (
                    id, extracted_document_id, item_name, quantity, unit_price, tax_percent, line_total
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                item_id, ext_id, item.get("item_name", "Item"),
                float(item.get("quantity", 1.0)), float(item.get("unit_price", 0.0)),
                float(item.get("tax_percent", 0.0)), float(item.get("line_total", 0.0))
            ))

        conn.commit()
        return ext_id
    finally:
        conn.close()

def get_extracted_document(document_id: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM extracted_documents WHERE document_id = ?", (document_id,)).fetchone()
        if not row:
            return None
        ext_doc = dict(row)
        items = conn.execute("SELECT * FROM extracted_line_items WHERE extracted_document_id = ?", (ext_doc["id"],)).fetchall()
        ext_doc["line_items"] = [dict(i) for i in items]
        return ext_doc
    finally:
        conn.close()

def log_audit_event(document_id: str, event_type: str, event_payload: Dict[str, Any]):
    conn = get_connection()
    audit_id = f"aud_{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()
    try:
        conn.execute(
            "INSERT INTO document_audit_logs (id, document_id, event_type, event_payload, created_at) VALUES (?, ?, ?, ?, ?)",
            (audit_id, document_id, event_type, json.dumps(event_payload), now)
        )
        conn.commit()
    finally:
        conn.close()

def get_audit_logs(document_id: str) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM document_audit_logs WHERE document_id = ? ORDER BY created_at DESC", (document_id,)).fetchall()
        result = []
        for r in rows:
            item = dict(r)
            try:
                item["event_payload"] = json.loads(item["event_payload"])
            except Exception:
                pass
            result.append(item)
        return result
    finally:
        conn.close()

def get_all_documents(status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        query = """
            SELECT d.*, e.vendor_name, e.invoice_number, e.invoice_date, e.total_amount,
                   e.currency, e.confidence_score, e.review_status
            FROM documents d
            LEFT JOIN extracted_documents e ON d.id = e.document_id
        """
        params = []
        if status_filter and status_filter.upper() != "ALL":
            query += " WHERE e.review_status = ? OR (e.review_status IS NULL AND d.upload_status = ?)"
            params.extend([status_filter.upper(), status_filter.upper()])
        query += " ORDER BY d.created_at DESC"
        
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ─── User Management Functions ─────────────────────────────────────────────────

def create_user(
    username: str, email: str, full_name: str,
    hashed_password: str, role: str = "VIEWER"
) -> Dict[str, Any]:
    user_id = f"usr_{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO users (id, username, email, full_name, hashed_password, role, is_active, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
            (user_id, username.lower().strip(), email.lower().strip(), full_name.strip(), hashed_password, role, now)
        )
        conn.commit()
    finally:
        conn.close()
    log_system_audit(user_id, username, "USER_CREATED", f"role={role}")
    return get_user_by_id(user_id)


def get_user_by_username(username: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username.lower().strip(),)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email.lower().strip(),)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_user_by_id(user_id: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_user_last_login(user_id: str):
    conn = get_connection()
    try:
        conn.execute("UPDATE users SET last_login = ? WHERE id = ?", (utc_now_iso(), user_id))
        conn.commit()
    finally:
        conn.close()


def update_user_profile(
    user_id: str, full_name: str, email: str
) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE users SET full_name = ?, email = ? WHERE id = ?",
            (full_name.strip(), email.lower().strip(), user_id)
        )
        conn.commit()
    finally:
        conn.close()
    return get_user_by_id(user_id)


def update_user_password(user_id: str, hashed_password: str):
    conn = get_connection()
    try:
        conn.execute("UPDATE users SET hashed_password = ? WHERE id = ?", (hashed_password, user_id))
        conn.commit()
    finally:
        conn.close()


def update_user_role(user_id: str, role: str, changed_by: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
        conn.commit()
    finally:
        conn.close()
    log_system_audit(changed_by, changed_by, "ROLE_CHANGED", f"user={user_id} new_role={role}")
    return get_user_by_id(user_id)


def set_user_active(user_id: str, is_active: bool, changed_by: str):
    conn = get_connection()
    try:
        conn.execute("UPDATE users SET is_active = ? WHERE id = ?", (1 if is_active else 0, user_id))
        conn.commit()
    finally:
        conn.close()
    action = "USER_ACTIVATED" if is_active else "USER_DEACTIVATED"
    log_system_audit(changed_by, changed_by, action, f"target={user_id}")


def get_all_users() -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, username, email, full_name, role, is_active, created_at, last_login FROM users ORDER BY created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ─── Refresh Token Management ──────────────────────────────────────────────────

def _hash_token(token: str) -> str:
    """SHA-256 hash the token before storing (never store raw JWTs in DB)."""
    import hashlib
    return hashlib.sha256(token.encode()).hexdigest()


def store_refresh_token(user_id: str, token: str, expires_at: str):
    conn = get_connection()
    token_id = f"rtk_{uuid.uuid4().hex[:12]}"
    try:
        conn.execute(
            "INSERT INTO refresh_tokens (id, user_id, token_hash, created_at, expires_at, revoked) VALUES (?, ?, ?, ?, ?, 0)",
            (token_id, user_id, _hash_token(token), utc_now_iso(), expires_at)
        )
        conn.commit()
    finally:
        conn.close()


def validate_refresh_token(user_id: str, token: str) -> bool:
    """Returns True if token exists, matches, is not revoked, and not expired."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM refresh_tokens WHERE user_id = ? AND token_hash = ? AND revoked = 0",
            (user_id, _hash_token(token))
        ).fetchone()
        if not row:
            return False
        expires = datetime.fromisoformat(row["expires_at"])
        return datetime.now(timezone.utc) < expires
    finally:
        conn.close()


def revoke_refresh_token(user_id: str, token: str):
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE refresh_tokens SET revoked = 1 WHERE user_id = ? AND token_hash = ?",
            (user_id, _hash_token(token))
        )
        conn.commit()
    finally:
        conn.close()


def revoke_all_refresh_tokens(user_id: str):
    """Logout from all sessions."""
    conn = get_connection()
    try:
        conn.execute("UPDATE refresh_tokens SET revoked = 1 WHERE user_id = ?", (user_id,))
        conn.commit()
    finally:
        conn.close()


# ─── System Audit Log ─────────────────────────────────────────────────────────

def log_system_audit(
    user_id: Optional[str], username: Optional[str],
    action: str, details: str = "", target: str = "", ip_address: str = ""
):
    conn = get_connection()
    log_id = f"sal_{uuid.uuid4().hex[:12]}"
    try:
        conn.execute(
            "INSERT INTO system_audit_logs (id, user_id, username, action, target, details, ip_address, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (log_id, user_id, username, action, target, details, ip_address, utc_now_iso())
        )
        conn.commit()
    finally:
        conn.close()


def get_system_audit_logs(limit: int = 100) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM system_audit_logs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_user_document_count(user_id: str) -> int:
    conn = get_connection()
    try:
        row = conn.execute("SELECT COUNT(*) as cnt FROM documents WHERE user_id = ?", (user_id,)).fetchone()
        return row["cnt"] if row else 0
    finally:
        conn.close()


# ─── Bootstrap Admin ──────────────────────────────────────────────────────────

def ensure_admin_exists():
    """
    Creates the initial system administrator account if no users exist in the database.
    Uses MICROAI_ADMIN_USER / MICROAI_ADMIN_EMAIL / MICROAI_ADMIN_PASSWORD when provided.
    """
    from app.config import ADMIN_BOOTSTRAP_USER, ADMIN_BOOTSTRAP_EMAIL, ADMIN_BOOTSTRAP_PASSWORD
    from app.logger import logger

    conn = get_connection()
    try:
        count = conn.execute("SELECT COUNT(*) as cnt FROM users").fetchone()["cnt"]
    finally:
        conn.close()

    if count == 0:
        from app.auth import hash_password
        hashed = hash_password(ADMIN_BOOTSTRAP_PASSWORD)
        conn = get_connection()
        user_id = f"usr_{uuid.uuid4().hex[:12]}"
        now = utc_now_iso()
        try:
            conn.execute(
                "INSERT INTO users (id, username, email, full_name, hashed_password, role, is_active, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
                (
                    user_id,
                    ADMIN_BOOTSTRAP_USER.lower().strip(),
                    ADMIN_BOOTSTRAP_EMAIL.lower().strip(),
                    "System Administrator",
                    hashed,
                    "ADMIN",
                    now,
                ),
            )
            conn.commit()
        finally:
            conn.close()
        logger.info(f"Bootstrap administrator account initialized: username='{ADMIN_BOOTSTRAP_USER}'")


# ─── Enterprise Vendors Master ────────────────────────────────────────────────

def upsert_vendor_from_invoice(vendor_name: str, gstin: Optional[str], amount: float) -> Optional[Dict[str, Any]]:
    if not vendor_name or len(vendor_name.strip()) < 2:
        return None
    name_clean = vendor_name.strip()
    now = utc_now_iso()
    conn = get_connection()
    try:
        existing = conn.execute("SELECT * FROM vendors WHERE LOWER(name) = LOWER(?)", (name_clean,)).fetchone()
        if existing:
            v_id = existing["id"]
            new_invoices = existing["total_invoices"] + 1
            new_spend = round(existing["total_spend"] + (amount or 0.0), 2)
            new_gstin = gstin or existing["gstin"]
            conn.execute(
                "UPDATE vendors SET total_invoices = ?, total_spend = ?, gstin = ?, updated_at = ? WHERE id = ?",
                (new_invoices, new_spend, new_gstin, now, v_id)
            )
            conn.commit()
            return dict(conn.execute("SELECT * FROM vendors WHERE id = ?", (v_id,)).fetchone())
        else:
            v_id = f"vnd_{uuid.uuid4().hex[:12]}"
            conn.execute(
                "INSERT INTO vendors (id, name, gstin, total_invoices, total_spend, created_at, updated_at) "
                "VALUES (?, ?, ?, 1, ?, ?, ?)",
                (v_id, name_clean, gstin or "", round(amount or 0.0, 2), now, now)
            )
            conn.commit()
            return dict(conn.execute("SELECT * FROM vendors WHERE id = ?", (v_id,)).fetchone())
    finally:
        conn.close()


def get_all_vendors() -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM vendors ORDER BY total_spend DESC, total_invoices DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_vendor_by_id(vendor_id: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM vendors WHERE id = ?", (vendor_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_vendor_details(vendor_id: str, email: str, phone: str, address: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE vendors SET email = ?, phone = ?, address = ?, updated_at = ? WHERE id = ?",
            (email.strip(), phone.strip(), address.strip(), utc_now_iso(), vendor_id)
        )
        conn.commit()
        return get_vendor_by_id(vendor_id)
    finally:
        conn.close()


# ─── Enterprise API Keys ──────────────────────────────────────────────────────

def create_api_key(user_id: str, name: str, raw_key: str, expires_at: Optional[str] = None) -> Dict[str, Any]:
    key_id = f"key_{uuid.uuid4().hex[:12]}"
    prefix = raw_key[:10]
    hashed = _hash_token(raw_key)
    now = utc_now_iso()
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO api_keys (id, user_id, name, key_hash, prefix, created_at, expires_at, revoked) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
            (key_id, user_id, name.strip(), hashed, prefix, now, expires_at)
        )
        conn.commit()
        log_system_audit(user_id, None, "API_KEY_CREATED", f"key_name={name} prefix={prefix}")
        return {"id": key_id, "name": name, "prefix": prefix, "created_at": now, "expires_at": expires_at}
    finally:
        conn.close()


def get_api_key_by_hash(raw_key: str) -> Optional[Dict[str, Any]]:
    hashed = _hash_token(raw_key)
    conn = get_connection()
    try:
        row = conn.execute("""
            SELECT k.*, u.username, u.role, u.is_active as user_active
            FROM api_keys k
            JOIN users u ON k.user_id = u.id
            WHERE k.key_hash = ? AND k.revoked = 0
        """, (hashed,)).fetchone()
        if not row or not row["user_active"]:
            return None
        if row["expires_at"]:
            exp = datetime.fromisoformat(row["expires_at"])
            if datetime.now(timezone.utc) > exp:
                return None
        return dict(row)
    finally:
        conn.close()


def touch_api_key(key_id: str):
    conn = get_connection()
    try:
        conn.execute("UPDATE api_keys SET last_used_at = ? WHERE id = ?", (utc_now_iso(), key_id))
        conn.commit()
    finally:
        conn.close()


def get_user_api_keys(user_id: str) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, name, prefix, created_at, expires_at, revoked, last_used_at FROM api_keys WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def revoke_api_key(user_id: str, key_id: str) -> bool:
    conn = get_connection()
    try:
        cursor = conn.execute("UPDATE api_keys SET revoked = 1 WHERE id = ? AND user_id = ?", (key_id, user_id))
        conn.commit()
        log_system_audit(user_id, None, "API_KEY_REVOKED", f"key_id={key_id}")
        return cursor.rowcount > 0
    finally:
        conn.close()


# ─── Enterprise Webhooks ──────────────────────────────────────────────────────

def create_webhook(user_id: str, url: str, secret: str, events: List[str]) -> Dict[str, Any]:
    wh_id = f"whk_{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()
    events_str = ",".join(events)
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO webhooks (id, user_id, url, secret, events, is_active, created_at) "
            "VALUES (?, ?, ?, ?, ?, 1, ?)",
            (wh_id, user_id, url.strip(), secret, events_str, now)
        )
        conn.commit()
        log_system_audit(user_id, None, "WEBHOOK_CREATED", f"url={url}")
        return {"id": wh_id, "url": url, "events": events, "is_active": True, "created_at": now}
    finally:
        conn.close()


def get_user_webhooks(user_id: str) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT id, url, events, is_active, created_at FROM webhooks WHERE user_id = ?", (user_id,)).fetchall()
        return [{"id": r["id"], "url": r["url"], "events": r["events"].split(","), "is_active": bool(r["is_active"]), "created_at": r["created_at"]} for r in rows]
    finally:
        conn.close()


def delete_webhook(user_id: str, webhook_id: str) -> bool:
    conn = get_connection()
    try:
        cursor = conn.execute("DELETE FROM webhooks WHERE id = ? AND user_id = ?", (webhook_id, user_id))
        conn.commit()
        log_system_audit(user_id, None, "WEBHOOK_DELETED", f"webhook_id={webhook_id}")
        return cursor.rowcount > 0
    finally:
        conn.close()


def get_active_webhooks_for_event(event_name: str) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM webhooks WHERE is_active = 1").fetchall()
        matched = []
        for r in rows:
            events_list = [e.strip() for e in r["events"].split(",")]
            if event_name in events_list or "*" in events_list:
                matched.append(dict(r))
        return matched
    finally:
        conn.close()


def log_webhook_delivery(webhook_id: str, event: str, status_code: int, payload: str, response_body: str):
    del_id = f"wdel_{uuid.uuid4().hex[:12]}"
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO webhook_deliveries (id, webhook_id, event, status_code, payload, response_body, delivered_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (del_id, webhook_id, event, status_code, payload, response_body[:500], utc_now_iso())
        )
        conn.commit()
    finally:
        conn.close()


# ─── Enterprise Batch Jobs ────────────────────────────────────────────────────

def create_batch_job(user_id: str, total_docs: int) -> Dict[str, Any]:
    batch_id = f"batch_{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO batch_jobs (id, user_id, total_docs, processed_docs, failed_docs, status, created_at) "
            "VALUES (?, ?, ?, 0, 0, 'PROCESSING', ?)",
            (batch_id, user_id, total_docs, now)
        )
        conn.commit()
        return {"id": batch_id, "user_id": user_id, "total_docs": total_docs, "status": "PROCESSING", "created_at": now}
    finally:
        conn.close()


def update_batch_job_progress(batch_id: str, processed_delta: int = 0, failed_delta: int = 0):
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM batch_jobs WHERE id = ?", (batch_id,)).fetchone()
        if not row:
            return
        new_processed = row["processed_docs"] + processed_delta
        new_failed = row["failed_docs"] + failed_delta
        is_done = (new_processed + new_failed) >= row["total_docs"]
        new_status = "COMPLETED" if is_done else "PROCESSING"
        completed_at = utc_now_iso() if is_done else None

        conn.execute(
            "UPDATE batch_jobs SET processed_docs = ?, failed_docs = ?, status = ?, completed_at = ? WHERE id = ?",
            (new_processed, new_failed, new_status, completed_at, batch_id)
        )
        conn.commit()
    finally:
        conn.close()


def get_batch_job(batch_id: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM batch_jobs WHERE id = ?", (batch_id,)).fetchone()
        if not row:
            return None
        docs = conn.execute("SELECT id, file_name, upload_status FROM documents WHERE batch_id = ?", (batch_id,)).fetchall()
        res = dict(row)
        res["documents"] = [dict(d) for d in docs]
        return res
    finally:
        conn.close()


def get_user_batch_jobs(user_id: str) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM batch_jobs WHERE user_id = ? ORDER BY created_at DESC LIMIT 50", (user_id,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ─── Financial Analytics Engine ───────────────────────────────────────────────

def get_enterprise_financial_analytics() -> Dict[str, Any]:
    conn = get_connection()
    try:
        # Total Spend & Count
        total_row = conn.execute("""
            SELECT 
                COUNT(*) as total_count,
                COALESCE(SUM(total_amount), 0.0) as total_spend,
                COALESCE(SUM(tax_amount), 0.0) as total_tax,
                COALESCE(SUM(discount), 0.0) as total_discount,
                COALESCE(AVG(confidence_score), 0.0) as avg_confidence
            FROM extracted_documents
        """).fetchone()

        # Status counts
        status_rows = conn.execute("""
            SELECT review_status, COUNT(*) as cnt
            FROM extracted_documents
            GROUP BY review_status
        """).fetchall()
        status_map = {r["review_status"]: r["cnt"] for r in status_rows}

        # Monthly spend (grouped by invoice_date prefix YYYY-MM)
        monthly_rows = conn.execute("""
            SELECT SUBSTR(invoice_date, 1, 7) as month, SUM(total_amount) as spend, COUNT(*) as cnt
            FROM extracted_documents
            WHERE invoice_date IS NOT NULL AND LENGTH(invoice_date) >= 7
            GROUP BY SUBSTR(invoice_date, 1, 7)
            ORDER BY month ASC
            LIMIT 12
        """).fetchall()

        # Top 5 vendors by spend
        top_vendors = conn.execute("""
            SELECT name, total_spend, total_invoices, gstin
            FROM vendors
            ORDER BY total_spend DESC
            LIMIT 5
        """).fetchall()

        # Currency breakdown
        currencies = conn.execute("""
            SELECT currency, COUNT(*) as count, SUM(total_amount) as total
            FROM extracted_documents
            GROUP BY currency
        """).fetchall()

        return {
            "summary": {
                "total_invoices": total_row["total_count"],
                "total_spend": round(total_row["total_spend"], 2),
                "total_tax": round(total_row["total_tax"], 2),
                "total_discount": round(total_row["total_discount"], 2),
                "avg_confidence": round(total_row["avg_confidence"], 1)
            },
            "status_distribution": status_map,
            "monthly_trends": [dict(r) for r in monthly_rows],
            "top_vendors": [dict(v) for v in top_vendors],
            "currencies": [dict(c) for c in currencies]
        }
    finally:
        conn.close()


def bulk_approve_invoices(doc_ids: List[str], user_id: str, username: str) -> int:
    conn = get_connection()
    approved_count = 0
    now = utc_now_iso()
    try:
        for doc_id in doc_ids:
            cursor = conn.execute(
                "UPDATE extracted_documents SET review_status = 'APPROVED', updated_at = ? WHERE document_id = ?",
                (now, doc_id)
            )
            if cursor.rowcount > 0:
                conn.execute(
                    "UPDATE documents SET upload_status = 'PROCESSED' WHERE id = ?",
                    (doc_id,)
                )
                audit_id = f"aud_{uuid.uuid4().hex[:12]}"
                conn.execute(
                    "INSERT INTO document_audit_logs (id, document_id, event_type, event_payload, created_at) VALUES (?, ?, ?, ?, ?)",
                    (audit_id, doc_id, "APPROVED", json.dumps({"action": "BULK_APPROVED", "by": username}), now)
                )
                approved_count += 1
        sys_audit_id = f"saud_{uuid.uuid4().hex[:12]}"
        conn.execute(
            "INSERT INTO system_audit_logs (id, user_id, username, action, details, ip_address, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (sys_audit_id, user_id, username, "BULK_INVOICES_APPROVED", f"count={approved_count}", "", now)
        )
        conn.commit()
        return approved_count
    finally:
        conn.close()


def get_documents_by_ids(doc_ids: List[str]) -> List[Dict[str, Any]]:
    if not doc_ids:
        return []
    conn = get_connection()
    try:
        placeholders = ",".join("?" for _ in doc_ids)
        rows = conn.execute(f"""
            SELECT d.id, d.user_id, d.file_name, d.mime_type, d.upload_status, d.created_at,
                   e.vendor_name, e.invoice_number, e.invoice_date, e.due_date,
                   e.gst_number, e.subtotal, e.tax_amount, e.discount, e.total_amount,
                   e.currency, e.confidence_score, e.review_status
            FROM documents d
            LEFT JOIN extracted_documents e ON d.id = e.document_id
            WHERE d.id IN ({placeholders})
        """, doc_ids).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_webhook_deliveries(user_id: str, webhook_id: str, limit: int = 25) -> Optional[List[Dict[str, Any]]]:
    conn = get_connection()
    try:
        wh = conn.execute("SELECT id FROM webhooks WHERE id = ? AND user_id = ?", (webhook_id, user_id)).fetchone()
        if not wh:
            return None
        rows = conn.execute(
            "SELECT id, webhook_id, event, status_code, payload, response_body, delivered_at "
            "FROM webhook_deliveries WHERE webhook_id = ? ORDER BY delivered_at DESC LIMIT ?",
            (webhook_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def rebuild_vendors_from_extracted() -> int:
    """Backfill vendors table from existing extracted_documents if not already present."""
    conn = get_connection()
    synced = 0
    try:
        rows = conn.execute("""
            SELECT vendor_name, MAX(gst_number) as gstin, COUNT(*) as cnt, COALESCE(SUM(total_amount), 0.0) as spend
            FROM extracted_documents
            WHERE vendor_name IS NOT NULL AND TRIM(vendor_name) != ''
            GROUP BY LOWER(TRIM(vendor_name))
        """).fetchall()
        now = utc_now_iso()
        for r in rows:
            name_clean = r["vendor_name"].strip()
            existing = conn.execute("SELECT id FROM vendors WHERE LOWER(name) = LOWER(?)", (name_clean,)).fetchone()
            if existing:
                conn.execute(
                    "UPDATE vendors SET total_invoices = ?, total_spend = ?, gstin = COALESCE(NULLIF(gstin, ''), ?), updated_at = ? WHERE id = ?",
                    (r["cnt"], round(r["spend"], 2), r["gstin"] or "", now, existing["id"])
                )
            else:
                v_id = f"vnd_{uuid.uuid4().hex[:12]}"
                conn.execute(
                    "INSERT INTO vendors (id, name, gstin, total_invoices, total_spend, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (v_id, name_clean, r["gstin"] or "", r["cnt"], round(r["spend"], 2), now, now)
                )
            synced += 1
        conn.commit()
        return synced
    finally:
        conn.close()
