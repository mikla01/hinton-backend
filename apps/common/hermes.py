"""Client for the shared Hermes AI Hub (Telegram alerts + centralized LLM)."""
from __future__ import annotations

import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


def _headers() -> dict[str, str]:
    return {
        "X-Hermes-Secret": settings.HERMES_WEBHOOK_SECRET or "",
        "Content-Type": "application/json",
    }


def is_configured() -> bool:
    return bool(settings.HERMES_BASE_URL and settings.HERMES_WEBHOOK_SECRET)


def send_alert(
    user_id: int,
    title: str,
    message: str,
    *,
    buttons: list[list[dict]] | None = None,
) -> bool:
    """Push a HINTON alert to the user's linked Telegram chat via Hermes."""
    if not is_configured():
        return False
    payload = {
        "source": "hinton",
        "user_id": user_id,
        "title": title,
        "message": message,
        "buttons": buttons or [],
    }
    try:
        resp = requests.post(
            f"{settings.HERMES_BASE_URL}/alert",
            json=payload,
            headers=_headers(),
            timeout=12,
        )
        if resp.status_code >= 400:
            logger.warning("Hermes alert HTTP %s: %s", resp.status_code, resp.text[:200])
            return False
        return True
    except Exception as exc:
        logger.warning("Hermes alert failed: %s", exc)
        return False


def call_llm_json(
    system_prompt: str,
    user_content: str,
    *,
    max_tokens: int = 2500,
    temperature: float = 0.2,
) -> dict | None:
    """Call the centralized LLM through Hermes ``POST /llm/json``."""
    if not is_configured():
        logger.info("Hermes not configured; skipping LLM analysis.")
        return None
    try:
        resp = requests.post(
            f"{settings.HERMES_BASE_URL}/llm/json",
            json={
                "system": system_prompt,
                "user": user_content,
                "max_tokens": max_tokens,
                "temperature": temperature,
            },
            headers=_headers(),
            timeout=45,
        )
        if resp.status_code >= 400:
            logger.warning("Hermes LLM HTTP %s: %s", resp.status_code, resp.text[:200])
            return None
        body = resp.json()
        if body.get("ok"):
            return body.get("data") or {}
        return None
    except Exception as exc:
        logger.warning("Hermes LLM call failed: %s", exc)
        return None
