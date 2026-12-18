"""Best-effort link to SmartQueue (clinic queue tokens).

When a hospital sets the time for a donation visit, BloodConnect asks
SmartQueue for a queue token. When the visit is completed or cancelled,
BloodConnect closes that token. Every call is best effort: if SmartQueue is
off (no URL or key) or down, the BloodConnect action still succeeds.

Calls use bounded retries only for temporary failures (timeouts, network
errors, HTTP 429/5xx and invalid responses). Requests are idempotent because
the visit id is the external reference. Logs never include payload data or
credentials.
"""

import json
import logging
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from flask import current_app

log = logging.getLogger(__name__)

DEFAULT_TIMEOUT_SECONDS = 3
DEFAULT_MAX_ATTEMPTS = 2
MAX_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 0.2
_RETRYABLE_HTTP = {429, 500, 502, 503, 504}
_MAX_RESPONSE_BYTES = 65536


def _post(path: str, payload: dict) -> dict | None:
    cfg = current_app.config
    base = (cfg.get("SMARTQUEUE_URL") or "").strip().rstrip("/")
    if not base:
        return None

    api_key = (cfg.get("SMARTQUEUE_API_KEY") or "").strip()
    if not api_key:
        log.warning("SmartQueue skipped: SMARTQUEUE_API_KEY is not configured")
        return None

    try:
        attempts = int(cfg.get("SMARTQUEUE_MAX_ATTEMPTS", DEFAULT_MAX_ATTEMPTS))
    except (TypeError, ValueError):
        attempts = DEFAULT_MAX_ATTEMPTS
    attempts = max(1, min(attempts, MAX_ATTEMPTS))

    try:
        timeout = int(cfg.get("SMARTQUEUE_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS))
    except (TypeError, ValueError):
        timeout = DEFAULT_TIMEOUT_SECONDS
    timeout = max(1, min(timeout, 10))

    for attempt in range(1, attempts + 1):
        request = Request(
            base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "X-API-Key": api_key,
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                raw = response.read(_MAX_RESPONSE_BYTES)
            try:
                data = json.loads(raw or b"{}")
            except (ValueError, UnicodeDecodeError) as exc:
                log.warning(
                    "SmartQueue request %s returned invalid JSON (%s)",
                    path,
                    type(exc).__name__,
                )
                if attempt < attempts:
                    time.sleep(RETRY_DELAY_SECONDS * attempt)
                    continue
                return None
            if not isinstance(data, dict):
                log.warning("SmartQueue request %s returned an invalid response", path)
                if attempt < attempts:
                    time.sleep(RETRY_DELAY_SECONDS * attempt)
                    continue
                return None
            return data
        except HTTPError as exc:
            status = exc.code
            log.warning("SmartQueue request %s failed (HTTP %s)", path, status)
            if status in _RETRYABLE_HTTP and attempt < attempts:
                time.sleep(RETRY_DELAY_SECONDS * attempt)
                continue
            return None
        except (URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", None)
            log.warning(
                "SmartQueue request %s failed (%s)",
                path,
                type(reason or exc).__name__,
            )
            if attempt < attempts:
                time.sleep(RETRY_DELAY_SECONDS * attempt)
                continue
            return None
        except Exception as exc:  # noqa: BLE001 - keep the caller workflow safe
            log.warning(
                "SmartQueue request %s failed (%s)", path, type(exc).__name__
            )
            return None
    return None


def _get(path: str) -> dict | None:
    """Best-effort GET with one short attempt. Logs never include payloads."""
    cfg = current_app.config
    base = (cfg.get("SMARTQUEUE_URL") or "").strip().rstrip("/")
    if not base:
        return None
    api_key = (cfg.get("SMARTQUEUE_API_KEY") or "").strip()
    if not api_key:
        log.warning("SmartQueue skipped: SMARTQUEUE_API_KEY is not configured")
        return None
    try:
        timeout = int(cfg.get("SMARTQUEUE_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS))
    except (TypeError, ValueError):
        timeout = DEFAULT_TIMEOUT_SECONDS
    timeout = max(1, min(timeout, 10))
    request = Request(
        base + path,
        headers={"Accept": "application/json", "X-API-Key": api_key},
        method="GET",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(_MAX_RESPONSE_BYTES)
        data = json.loads(raw or b"{}")
        if not isinstance(data, dict):
            log.warning("SmartQueue request %s returned an invalid response", path)
            return None
        return data
    except Exception as exc:  # noqa: BLE001 - queue status must never block the page
        reason = getattr(exc, "reason", None)
        log.warning("SmartQueue request %s failed (%s)", path, type(reason or exc).__name__)
        return None


def get_visit_token(visit) -> dict | None:
    """Read live token status and queue position for a visit (best effort)."""
    if not visit.queue_token:
        return None
    response = _get(f"/api/integration/tokens/{visit.id}")
    if not isinstance(response, dict):
        return None
    token = response.get("token")
    if not isinstance(token, dict):
        return None
    status = token.get("status")
    position = token.get("queue_position")
    return {
        "token_number": visit.queue_token,
        "status": status if isinstance(status, str) else None,
        "queue_position": position if isinstance(position, int) else None,
    }


def create_visit_token(visit, hospital) -> str | None:
    """Ask SmartQueue for a token for a scheduled visit.

    Returns the token number, or None when SmartQueue is off, unavailable or
    returns an invalid response. The visit id is the external reference, so a
    retry reuses the same token in SmartQueue.
    """
    donor = visit.donor
    if donor is None:
        return None
    response = _post(
        "/api/integration/tokens",
        {
            "external_ref": str(visit.id),
            "full_name": donor.full_name,
            "phone": donor.phone or "",
            "purpose": f"Blood donation visit - {hospital.name or 'hospital'}",
        },
    )
    if not isinstance(response, dict):
        return None
    token = response.get("token")
    if not isinstance(token, dict):
        return None
    number = token.get("token_number")
    if not isinstance(number, str):
        return None
    number = number.strip()
    if not number or len(number) > 20:
        return None
    return number


def close_visit_token(visit, status: str) -> None:
    """Tell SmartQueue that the visit ended: status is completed or skipped."""
    if not visit.queue_token:
        return
    _post(f"/api/integration/tokens/{visit.id}/status", {"status": status})
