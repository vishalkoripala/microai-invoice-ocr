import time
import uuid
from collections import defaultdict
from fastapi import Request, Response, status
from starlette.middleware.base import BaseHTTPMiddleware
from app.config import RATE_LIMIT_LOGIN_PER_MINUTE, RATE_LIMIT_API_PER_MINUTE, ENVIRONMENT
from app.logger import logger


class RateLimiter:
    """Sliding window in-memory rate limiter per IP address with periodic stale-bucket pruning."""
    def __init__(self):
        self.requests = defaultdict(list)
        self._ops = 0

    def _prune_stale(self, now: float, window_seconds: int = 60):
        cutoff = now - window_seconds
        stale_keys = [k for k, ts_list in self.requests.items() if not ts_list or ts_list[-1] <= cutoff]
        for k in stale_keys:
            del self.requests[k]

    def is_allowed(self, client_key: str, limit: int, window_seconds: int = 60) -> bool:
        now = time.time()
        window_start = now - window_seconds

        self._ops += 1
        if self._ops % 200 == 0:
            self._prune_stale(now, window_seconds)

        recent = [t for t in self.requests[client_key] if t > window_start]
        if not recent:
            self.requests.pop(client_key, None)
        else:
            self.requests[client_key] = recent

        if len(recent) >= limit:
            return False

        self.requests[client_key].append(now)
        return True


rate_limiter = RateLimiter()


class ProductionEnterpriseMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID", f"req_{uuid.uuid4().hex[:12]}")
        client_ip = request.client.host if request.client else "unknown"
        path = request.url.path

        # Rate limiting checks
        if path.startswith("/api/auth/login"):
            if not rate_limiter.is_allowed(f"login_{client_ip}", RATE_LIMIT_LOGIN_PER_MINUTE):
                logger.warning(f"[{request_id}] Rate limit exceeded on login for IP {client_ip}")
                return Response(
                    content='{"detail": "Too many login attempts. Please slow down."}',
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    media_type="application/json",
                    headers={"X-Request-ID": request_id},
                )
        elif path.startswith("/api/"):
            if not rate_limiter.is_allowed(f"api_{client_ip}", RATE_LIMIT_API_PER_MINUTE):
                logger.warning(f"[{request_id}] Rate limit exceeded on API for IP {client_ip}")
                return Response(
                    content='{"detail": "API rate limit exceeded. Please try again shortly."}',
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    media_type="application/json",
                    headers={"X-Request-ID": request_id},
                )

        start_time = time.time()
        try:
            response = await call_next(request)
        except Exception as exc:
            duration_ms = round((time.time() - start_time) * 1000, 2)
            logger.exception(f"[{request_id}] Unhandled exception on {request.method} {path} ({duration_ms}ms): {exc}")
            detail = str(exc) if ENVIRONMENT != "production" else "Internal server error"
            return Response(
                content=f'{{"detail": "{detail}", "request_id": "{request_id}"}}',
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                media_type="application/json",
                headers={"X-Request-ID": request_id},
            )

        duration_ms = round((time.time() - start_time) * 1000, 2)

        # Security & Tracing Headers
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["X-Response-Time-MS"] = str(duration_ms)
        if path.startswith("/api/") and not path.endswith("/file"):
            response.headers["Cache-Control"] = "no-store"

        if not path.startswith("/static"):
            logger.info(f"[{request_id}] {request.method} {path} [{response.status_code}] - {duration_ms}ms (IP: {client_ip})")

        return response
