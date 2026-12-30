"""
MicroAI Hub - Auth API Routes
Login, register, refresh, logout, profile, user management, admin dashboard.
All protected routes use JWT Bearer token dependency injection.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Depends, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, field_validator
import re

from app.auth import (
    verify_password, hash_password,
    create_access_token, create_refresh_token,
    decode_access_token, decode_refresh_token,
    has_permission, get_role_permissions,
    REFRESH_TOKEN_EXPIRE_DAYS, Role, ROLE_HIERARCHY
)
from app.database import (
    get_user_by_username, get_user_by_email, get_user_by_id, create_user,
    update_user_last_login, update_user_profile, update_user_password,
    update_user_role, set_user_active, get_all_users,
    store_refresh_token, validate_refresh_token, revoke_refresh_token,
    revoke_all_refresh_tokens, log_system_audit, get_system_audit_logs,
    get_user_document_count, get_all_documents
)

router = APIRouter(prefix="/api/auth", tags=["auth"])
security = HTTPBearer(auto_error=False)

# ---------------------------------------------------------------------------- #
#  Pydantic Schemas                                                              #
# ---------------------------------------------------------------------------- #

PASSWORD_PATTERN = re.compile(
    r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[@$!%*?&#_\-]).{8,72}$"
)

class LoginRequest(BaseModel):
    username: str
    password: str

class RegisterRequest(BaseModel):
    username: str
    email: str
    full_name: str
    password: str

    @field_validator("username")
    @classmethod
    def username_valid(cls, v):
        v = v.strip()
        if not re.match(r"^[a-zA-Z0-9_]{3,30}$", v):
            raise ValueError("Username must be 3-30 chars, alphanumeric/underscore only.")
        return v.lower()

    @field_validator("email")
    @classmethod
    def email_valid(cls, v):
        v = v.strip().lower()
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Invalid email address.")
        return v

    @field_validator("password")
    @classmethod
    def password_strong(cls, v):
        if not PASSWORD_PATTERN.match(v):
            raise ValueError(
                "Password must be 8+ chars with uppercase, lowercase, digit, and special character."
            )
        return v

class RefreshRequest(BaseModel):
    refresh_token: str

class UpdateProfileRequest(BaseModel):
    full_name: str
    email: str

    @field_validator("full_name")
    @classmethod
    def full_name_valid(cls, v):
        v = v.strip()
        if len(v) < 2 or len(v) > 80:
            raise ValueError("Full name must be 2-80 characters.")
        return v

    @field_validator("email")
    @classmethod
    def email_valid(cls, v):
        v = v.strip().lower()
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Invalid email address.")
        return v

class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def password_strong(cls, v):
        if not PASSWORD_PATTERN.match(v):
            raise ValueError("Password must be 8+ chars with uppercase, lowercase, digit, and special character.")
        return v

class AdminUpdateRoleRequest(BaseModel):
    role: str

    @field_validator("role")
    @classmethod
    def role_valid(cls, v):
        if v not in ROLE_HIERARCHY:
            raise ValueError(f"Invalid role. Must be one of: {list(ROLE_HIERARCHY.keys())}")
        return v

class AdminCreateUserRequest(BaseModel):
    username: str
    email: str
    full_name: str
    password: str
    role: str = "VIEWER"

    @field_validator("username")
    @classmethod
    def username_valid(cls, v):
        v = v.strip()
        if not re.match(r"^[a-zA-Z0-9_]{3,30}$", v):
            raise ValueError("Username must be 3-30 chars, alphanumeric/underscore only.")
        return v.lower()

    @field_validator("email")
    @classmethod
    def email_valid(cls, v):
        v = v.strip().lower()
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Invalid email address.")
        return v

    @field_validator("password")
    @classmethod
    def password_strong(cls, v):
        if not PASSWORD_PATTERN.match(v):
            raise ValueError("Password must be 8+ chars with uppercase, lowercase, digit, and special character.")
        return v

    @field_validator("role")
    @classmethod
    def role_valid(cls, v):
        if v not in ROLE_HIERARCHY:
            raise ValueError(f"Invalid role.")
        return v


# ---------------------------------------------------------------------------- #
#  Auth Dependency                                                               #
# ---------------------------------------------------------------------------- #

def _safe_user(user: dict) -> dict:
    """Strip password hash before returning user data to client."""
    return {k: v for k, v in user.items() if k != "hashed_password"}


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> dict:
    """FastAPI dependency: validates Bearer JWT (or ?token= query param for media streams), returns user dict."""
    raw_token = credentials.credentials if credentials else request.query_params.get("token")
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(raw_token)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = get_user_by_id(payload["sub"])
    if not user or not user.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or deactivated.",
        )
    return user


def require_permission(permission: str):
    """Factory that creates a dependency checking for a specific permission."""
    async def check(current_user: dict = Depends(get_current_user)) -> dict:
        if not has_permission(current_user["role"], permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Your role ({current_user['role']}) does not have '{permission}' permission.",
            )
        return current_user
    return check


# ---------------------------------------------------------------------------- #
#  Auth Endpoints                                                                #
# ---------------------------------------------------------------------------- #

@router.post("/login")
async def login(req: LoginRequest, request: Request):
    """Authenticate user (by username or email) and issue access + refresh token pair."""
    ident = req.username.strip().lower()
    user = get_user_by_username(ident) or get_user_by_email(ident)
    if not user or not verify_password(req.password, user["hashed_password"]):
        log_system_audit(None, req.username, "LOGIN_FAILED", "Invalid credentials",
                         ip_address=request.client.host if request.client else "")
        raise HTTPException(status_code=401, detail="Invalid username or password.")

    if not user.get("is_active"):
        raise HTTPException(status_code=403, detail="Account is deactivated. Contact administrator.")

    token_data = {"sub": user["id"], "username": user["username"], "role": user["role"]}
    access_token = create_access_token(token_data)
    refresh_token = create_refresh_token(token_data)

    expires_at = (datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)).isoformat()
    store_refresh_token(user["id"], refresh_token, expires_at)
    update_user_last_login(user["id"])
    log_system_audit(user["id"], user["username"], "LOGIN_SUCCESS",
                     ip_address=request.client.host if request.client else "")

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": 480 * 60,
        "user": _safe_user(user),
        "permissions": get_role_permissions(user["role"])
    }


@router.post("/register")
async def register(req: RegisterRequest, request: Request):
    """Self-registration: creates a new VIEWER account."""
    if get_user_by_username(req.username):
        raise HTTPException(status_code=409, detail="Username already taken.")
    if get_user_by_email(req.email):
        raise HTTPException(status_code=409, detail="Email already registered.")

    hashed = hash_password(req.password)
    user = create_user(req.username, req.email, req.full_name, hashed, role="VIEWER")
    log_system_audit(user["id"], user["username"], "SELF_REGISTERED",
                     ip_address=request.client.host if request.client else "")

    token_data = {"sub": user["id"], "username": user["username"], "role": user["role"]}
    access_token = create_access_token(token_data)
    refresh_token = create_refresh_token(token_data)
    expires_at = (datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)).isoformat()
    store_refresh_token(user["id"], refresh_token, expires_at)
    update_user_last_login(user["id"])

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": 480 * 60,
        "user": _safe_user(user),
        "permissions": get_role_permissions(user["role"])
    }


@router.post("/refresh")
async def refresh_token(req: RefreshRequest):
    """Exchange a valid refresh token for a new access + refresh token pair (rotation)."""
    payload = decode_refresh_token(req.refresh_token)
    if not payload or "sub" not in payload:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token.")

    user_id = payload["sub"]
    if not validate_refresh_token(user_id, req.refresh_token):
        raise HTTPException(status_code=401, detail="Refresh token has been revoked or expired.")

    user = get_user_by_id(user_id)
    if not user or not user.get("is_active"):
        raise HTTPException(status_code=401, detail="User not found or deactivated.")

    # Rotate: revoke old, issue new
    revoke_refresh_token(user_id, req.refresh_token)
    token_data = {"sub": user["id"], "username": user["username"], "role": user["role"]}
    new_access = create_access_token(token_data)
    new_refresh = create_refresh_token(token_data)
    expires_at = (datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)).isoformat()
    store_refresh_token(user_id, new_refresh, expires_at)

    return {
        "access_token": new_access,
        "refresh_token": new_refresh,
        "token_type": "bearer",
        "expires_in": 480 * 60,
    }


@router.post("/logout")
async def logout(req: RefreshRequest, current_user: dict = Depends(get_current_user)):
    """Revoke the provided refresh token (single-device logout)."""
    revoke_refresh_token(current_user["id"], req.refresh_token)
    log_system_audit(current_user["id"], current_user["username"], "LOGOUT")
    return {"status": "success", "message": "Logged out successfully."}


@router.post("/logout-all")
async def logout_all(current_user: dict = Depends(get_current_user)):
    """Revoke all refresh tokens for this user (all-device logout)."""
    revoke_all_refresh_tokens(current_user["id"])
    log_system_audit(current_user["id"], current_user["username"], "LOGOUT_ALL_DEVICES")
    return {"status": "success", "message": "Logged out from all devices."}


# ---------------------------------------------------------------------------- #
#  Profile Endpoints                                                             #
# ---------------------------------------------------------------------------- #

@router.get("/me")
async def get_my_profile(current_user: dict = Depends(get_current_user)):
    """Return current user profile and permissions."""
    doc_count = get_user_document_count(current_user["id"])
    return {
        "user": _safe_user(current_user),
        "permissions": get_role_permissions(current_user["role"]),
        "stats": {"documents_processed": doc_count}
    }


@router.put("/me/profile")
async def update_my_profile(
    req: UpdateProfileRequest,
    current_user: dict = Depends(get_current_user)
):
    """Update own full name and email."""
    if req.email != current_user["email"]:
        existing = get_user_by_email(req.email)
        if existing and existing["id"] != current_user["id"]:
            raise HTTPException(status_code=409, detail="Email already in use by another account.")

    updated = update_user_profile(current_user["id"], req.full_name, req.email)
    log_system_audit(current_user["id"], current_user["username"], "PROFILE_UPDATED")
    return {"status": "success", "user": _safe_user(updated)}


@router.put("/me/password")
async def change_my_password(
    req: ChangePasswordRequest,
    current_user: dict = Depends(get_current_user)
):
    """Change own password. Requires current password verification."""
    if not verify_password(req.current_password, current_user["hashed_password"]):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if req.current_password == req.new_password:
        raise HTTPException(status_code=400, detail="New password must differ from current password.")

    update_user_password(current_user["id"], hash_password(req.new_password))
    revoke_all_refresh_tokens(current_user["id"])
    log_system_audit(current_user["id"], current_user["username"], "PASSWORD_CHANGED")
    return {"status": "success", "message": "Password changed. Please log in again."}


# ---------------------------------------------------------------------------- #
#  Admin Endpoints                                                               #
# ---------------------------------------------------------------------------- #

@router.get("/admin/users")
async def list_all_users(
    current_user: dict = Depends(require_permission("users:view"))
):
    """List all registered users (Manager+ only)."""
    users = get_all_users()
    result = []
    for u in users:
        u_safe = {k: v for k, v in u.items() if k != "hashed_password"}
        u_safe["document_count"] = get_user_document_count(u["id"])
        result.append(u_safe)
    return {"users": result, "total": len(result)}


@router.post("/admin/users")
async def admin_create_user(
    req: AdminCreateUserRequest,
    current_user: dict = Depends(require_permission("users:create"))
):
    """Admin creates a new user with specified role (Admin only)."""
    if get_user_by_username(req.username):
        raise HTTPException(status_code=409, detail="Username already taken.")
    if get_user_by_email(req.email):
        raise HTTPException(status_code=409, detail="Email already registered.")

    hashed = hash_password(req.password)
    user = create_user(req.username, req.email, req.full_name, hashed, req.role)
    log_system_audit(current_user["id"], current_user["username"], "ADMIN_USER_CREATED",
                     f"new_user={req.username} role={req.role}")
    return {"status": "success", "user": _safe_user(user)}


@router.put("/admin/users/{user_id}/role")
async def admin_change_role(
    user_id: str,
    req: AdminUpdateRoleRequest,
    current_user: dict = Depends(require_permission("users:update_role"))
):
    """Change a user role (Admin only)."""
    if user_id == current_user["id"]:
        raise HTTPException(status_code=400, detail="Cannot change your own role.")
    target = get_user_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    updated = update_user_role(user_id, req.role, current_user["id"])
    return {"status": "success", "user": _safe_user(updated)}


@router.put("/admin/users/{user_id}/deactivate")
@router.post("/admin/users/{user_id}/deactivate")
async def admin_deactivate_user(
    user_id: str,
    current_user: dict = Depends(require_permission("users:deactivate"))
):
    """Deactivate a user account (Admin only)."""
    if user_id == current_user["id"]:
        raise HTTPException(status_code=400, detail="Cannot deactivate your own account.")
    target = get_user_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    set_user_active(user_id, False, current_user["id"])
    revoke_all_refresh_tokens(user_id)
    return {"status": "success", "message": f"User {target['username']} deactivated."}


@router.put("/admin/users/{user_id}/activate")
@router.post("/admin/users/{user_id}/activate")
async def admin_activate_user(
    user_id: str,
    current_user: dict = Depends(require_permission("users:deactivate"))
):
    """Re-activate a deactivated user account (Admin only)."""
    target = get_user_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    set_user_active(user_id, True, current_user["id"])
    return {"status": "success", "message": f"User {target['username']} activated."}


@router.get("/admin/audit-logs")
async def get_admin_audit_logs(
    current_user: dict = Depends(require_permission("users:view_audit"))
):
    """Get system-level audit log (Manager+ only)."""
    logs = get_system_audit_logs(limit=200)
    return {"logs": logs, "total": len(logs)}


@router.get("/admin/dashboard")
async def get_admin_dashboard(
    current_user: dict = Depends(require_permission("system:admin_dashboard"))
):
    """Admin analytics dashboard data (Admin only)."""
    users = get_all_users()
    all_docs = get_all_documents()
    audit_logs = get_system_audit_logs(limit=20)

    role_breakdown = {}
    for u in users:
        role_breakdown[u["role"]] = role_breakdown.get(u["role"], 0) + 1

    doc_status_breakdown = {}
    for d in all_docs:
        s = d.get("review_status") or d.get("upload_status", "UNKNOWN")
        doc_status_breakdown[s] = doc_status_breakdown.get(s, 0) + 1

    return {
        "user_stats": {
            "total": len(users),
            "active": sum(1 for u in users if u.get("is_active")),
            "by_role": role_breakdown
        },
        "document_stats": {
            "total": len(all_docs),
            "by_status": doc_status_breakdown
        },
        "recent_audit": audit_logs
    }
