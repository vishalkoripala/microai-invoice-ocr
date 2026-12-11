"""
MicroAI Hub - Authentication & Authorization Core
JWT (access + refresh tokens), bcrypt password hashing, RBAC permission matrix.
"""
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, List

from jose import JWTError, jwt
from passlib.context import CryptContext
from app.config import SECRET_KEY, REFRESH_SECRET_KEY

# --- Security Constants -------------------------------------------------------
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 480   # 8 hours
REFRESH_TOKEN_EXPIRE_DAYS = 7

# --- Password Context ---------------------------------------------------------
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# --- Role Definitions ---------------------------------------------------------
class Role:
    ADMIN    = "ADMIN"
    MANAGER  = "MANAGER"
    REVIEWER = "REVIEWER"
    VIEWER   = "VIEWER"

ROLE_HIERARCHY: Dict[str, int] = {
    Role.VIEWER:   1,
    Role.REVIEWER: 2,
    Role.MANAGER:  3,
    Role.ADMIN:    4,
}

PERMISSIONS: Dict[str, int] = {
    "document:upload":          ROLE_HIERARCHY[Role.REVIEWER],
    "document:process":         ROLE_HIERARCHY[Role.REVIEWER],
    "document:view_own":        ROLE_HIERARCHY[Role.VIEWER],
    "document:view_all":        ROLE_HIERARCHY[Role.MANAGER],
    "document:review":          ROLE_HIERARCHY[Role.REVIEWER],
    "document:approve":         ROLE_HIERARCHY[Role.REVIEWER],
    "document:reject":          ROLE_HIERARCHY[Role.REVIEWER],
    "document:export":          ROLE_HIERARCHY[Role.REVIEWER],
    "document:delete":          ROLE_HIERARCHY[Role.MANAGER],
    "samples:load":             ROLE_HIERARCHY[Role.REVIEWER],
    "users:view":               ROLE_HIERARCHY[Role.MANAGER],
    "users:create":             ROLE_HIERARCHY[Role.ADMIN],
    "users:update_role":        ROLE_HIERARCHY[Role.ADMIN],
    "users:deactivate":         ROLE_HIERARCHY[Role.ADMIN],
    "users:view_audit":         ROLE_HIERARCHY[Role.MANAGER],
    "system:admin_dashboard":   ROLE_HIERARCHY[Role.ADMIN],
    "system:analytics":         ROLE_HIERARCHY[Role.MANAGER],
    "api_keys:manage":          ROLE_HIERARCHY[Role.MANAGER],
    "webhooks:manage":          ROLE_HIERARCHY[Role.MANAGER],
    "vendors:view":             ROLE_HIERARCHY[Role.REVIEWER],
    "vendors:manage":           ROLE_HIERARCHY[Role.MANAGER],
    "batch:upload":             ROLE_HIERARCHY[Role.REVIEWER],
    "bulk:approve":             ROLE_HIERARCHY[Role.REVIEWER],
}

def has_permission(role: str, permission: str) -> bool:
    return ROLE_HIERARCHY.get(role, 0) >= PERMISSIONS.get(permission, 999)

def get_role_permissions(role: str) -> List[str]:
    user_level = ROLE_HIERARCHY.get(role, 0)
    return [p for p, req in PERMISSIONS.items() if user_level >= req]

def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)

def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)

def create_access_token(data: Dict[str, Any]) -> str:
    payload = data.copy()
    payload.update({
        "exp": datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
        "type": "access",
        "jti": secrets.token_hex(16)
    })
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def create_refresh_token(data: Dict[str, Any]) -> str:
    payload = data.copy()
    payload.update({
        "exp": datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
        "type": "refresh",
        "jti": secrets.token_hex(16)
    })
    return jwt.encode(payload, REFRESH_SECRET_KEY, algorithm=ALGORITHM)

def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload if payload.get("type") == "access" else None
    except JWTError:
        return None

def decode_refresh_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        payload = jwt.decode(token, REFRESH_SECRET_KEY, algorithms=[ALGORITHM])
        return payload if payload.get("type") == "refresh" else None
    except JWTError:
        return None
