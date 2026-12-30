import hmac
import hashlib
import ipaddress
import json
import asyncio
import os
import socket
from typing import Dict, Any, Tuple
from urllib.parse import urlparse
import httpx
from app.database import get_active_webhooks_for_event, log_webhook_delivery
from app.config import WEBHOOK_TIMEOUT_SECONDS
from app.logger import logger

BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain", "metadata.google.internal", "169.254.169.254"}


def _is_disallowed_ip(ip_str: str) -> bool:
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_webhook_url(url: str, resolve_dns: bool = False) -> Tuple[bool, str]:
    """Validate webhook URL scheme and defend against SSRF targeting loopback/private/metadata networks."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        return False, "Webhook URL must be a valid http:// or https:// endpoint."

    if os.environ.get("MICROAI_ALLOW_PRIVATE_WEBHOOKS", "").lower() == "true":
        return True, ""

    host = parsed.hostname.lower().strip("[]")
    if host in BLOCKED_HOSTNAMES or host.endswith(".local") or host.endswith(".internal"):
        return False, "Webhook target hostname is restricted."

    # Check literal IP addresses immediately
    try:
        ipaddress.ip_address(host)
        if _is_disallowed_ip(host):
            return False, "Webhook URL cannot target private, loopback, or link-local IP addresses."
        return True, ""
    except ValueError:
        pass

    # Check DNS resolution (always on delivery; best-effort on registration)
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        for info in infos:
            addr = info[4][0]
            if _is_disallowed_ip(addr):
                return False, "Webhook URL resolves to a restricted private or loopback IP address."
    except socket.gaierror:
        if resolve_dns:
            return False, f"Webhook host '{host}' could not be resolved."

    return True, ""


def compute_signature(secret: str, payload_bytes: bytes) -> str:
    """Compute HMAC-SHA256 signature for webhook payload."""
    return hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()


async def _deliver_single_webhook(webhook: Dict[str, Any], event: str, payload: Dict[str, Any]):
    url = webhook["url"]
    secret = webhook["secret"]
    payload_json = json.dumps(payload, default=str)
    payload_bytes = payload_json.encode("utf-8")
    sig = compute_signature(secret, payload_bytes)

    allowed, reason = validate_webhook_url(url, resolve_dns=True)
    if not allowed:
        logger.warning(f"Webhook [{webhook['id']}] blocked by SSRF guard ({url}): {reason}")
        log_webhook_delivery(webhook["id"], event, 0, payload_json, f"SSRF Guard Blocked: {reason}")
        return

    headers = {
        "Content-Type": "application/json",
        "User-Agent": "MicroAI-Webhooks/2.0",
        "X-MicroAI-Event": event,
        "X-MicroAI-Signature": f"sha256={sig}"
    }

    status_code = 0
    response_body = ""
    try:
        async with httpx.AsyncClient(timeout=WEBHOOK_TIMEOUT_SECONDS, follow_redirects=False) as client:
            resp = await client.post(url, content=payload_bytes, headers=headers)
            status_code = resp.status_code
            response_body = resp.text[:400]
            logger.info(f"Webhook [{webhook['id']}] dispatched to {url} - Status: {status_code}")
    except Exception as exc:
        status_code = 0
        response_body = f"Delivery Error: {str(exc)[:400]}"
        logger.warning(f"Webhook [{webhook['id']}] delivery failed to {url}: {exc}")
    finally:
        log_webhook_delivery(webhook["id"], event, status_code, payload_json, response_body)


def dispatch_webhook_event(event: str, payload: Dict[str, Any]):
    """Fire and forget webhook notification asynchronously."""
    active_webhooks = get_active_webhooks_for_event(event)
    if not active_webhooks:
        return

    async def _runner():
        tasks = [_deliver_single_webhook(wh, event, payload) for wh in active_webhooks]
        await asyncio.gather(*tasks, return_exceptions=True)

    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_runner())
    except RuntimeError:
        asyncio.run(_runner())
