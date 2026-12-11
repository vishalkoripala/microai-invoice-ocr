import time
import uuid
from collections import defaultdict
from fastapi import Request, Response, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from app.config import RATE_LIMIT_LOGIN_PER_MINUTE, RATE_LIMIT_API_PER_MINUTE
from app.logger import logger

class RateLimiter:
    """Sliding window in-memory rate limiter per IP address."""
    def __init__(self):
        self.requests = defaultdict(list)

    def is_allowed(self, client_ip: str, limit: int, window_seconds: int = 60) -> bool:
        now = time.time()
        window_start = now - window_seconds
        # Evict old entries
        self.requests[client_ip] = [t for t in self.requests[client_ip] if t > window_start]
        if len(self.requests[client_ip]) >= limit:
            return False
        self.requests[client_ip].append(now)
        return True

rate_limiter = RateLimiter()

class ProductionEnterpriseMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # 1. Assign unique Request ID
        request_id = request.headers.get("X-Request-ID", f"req_{uuid.uuid4().hex[:12]}")
        client_ip = request.client.host if request.client else "unknown"

        # 2. Rate limiting checks
        path = request.url.path
        if path.startswith("/api/auth/login"):
            if not rate_limiter.is_allowed(f"login_{client_ip}", RATE_LIMIT_LOGIN_PER_MINUTE):
                logger.warning(f"Rate limit exceeded on login for IP {client_ip}")
                return Response(
                    content='{"detail": "Too many login attempts. Please slow down."}',
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    media_type="application/json"
                )
        elif path.startswith("/api/"):
            if not rate_limiter.is_allowed(f"api_{client_ip}", RATE_LIMIT_API_PER_MINUTE):
                logger.warning(f"Rate limit exceeded on API for IP {client_ip}")
                return Response(
                    content='{"detail": "API rate limit exceeded. Please try again shortly."}',
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    media_type="application/json"
                )

        # 3. Track request latency
        start_time = time.time()
        response = await call_next(request)
        duration_ms = round((time.time() - start_time) * 1000, 2)

        # 4. Attach Security & Tracing Headers
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-Response-Time-MS"] = str(duration_ms)

        if not path.startswith("/static"):
            logger.info(f"{request.method} {path} [{response.status_code}] - {duration_ms}ms (IP: {client_ip})")

        return response
