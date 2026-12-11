import hmac
import hashlib
import json
import asyncio
from typing import Dict, Any
import httpx
from app.database import get_active_webhooks_for_event, log_webhook_delivery
from app.config import WEBHOOK_TIMEOUT_SECONDS
from app.logger import logger

def compute_signature(secret: str, payload_bytes: bytes) -> str:
    """Compute HMAC-SHA256 signature for webhook payload."""
    return hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()

async def _deliver_single_webhook(webhook: Dict[str, Any], event: str, payload: Dict[str, Any]):
    url = webhook["url"]
    secret = webhook["secret"]
    payload_json = json.dumps(payload, default=str)
    payload_bytes = payload_json.encode("utf-8")
    sig = compute_signature(secret, payload_bytes)

    headers = {
        "Content-Type": "application/json",
        "User-Agent": "MicroAI-Webhooks/2.0",
        "X-MicroAI-Event": event,
        "X-MicroAI-Signature": f"sha256={sig}"
    }

    status_code = None
    response_body = ""
    try:
        async with httpx.AsyncClient(timeout=WEBHOOK_TIMEOUT_SECONDS) as client:
            resp = await client.post(url, content=payload_bytes, headers=headers)
            status_code = resp.status_code
            response_body = resp.text[:400]
            logger.info(f"Webhook [{webhook['id']}] dispatched to {url} - Status: {status_code}")
    except Exception as exc:
        status_code = 0
        response_body = f"Delivery Error: {str(exc)[:400]}"
        logger.warning(f"Webhook [{webhook['id']}] delivery failed to {url}: {exc}")
    finally:
        log_webhook_delivery(webhook["id"], event, status_code or 0, payload_json, response_body)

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
        # If running in synchronous thread, run via asyncio.run or background thread
        asyncio.run(_runner())
