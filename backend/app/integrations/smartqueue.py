"""Best-effort link to SmartQueue (clinic queue tokens).

When a hospital sets the time for a donation visit, BloodConnect asks
SmartQueue for a queue token. When the visit is completed or cancelled,
BloodConnect closes that token. Every call is best effort: if SmartQueue is
off (no URL) or down, the BloodConnect action still succeeds.
"""

import json
import logging
from urllib.request import Request, urlopen

from flask import current_app

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 3


def _post(path: str, payload: dict) -> dict | None:
    base = (current_app.config.get("SMARTQUEUE_URL") or "").strip().rstrip("/")
    if not base:
        return None
    request = Request(
        base + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-API-Key": current_app.config.get("SMARTQUEUE_API_KEY") or "",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.loads(response.read() or b"{}")
    except Exception as exc:  # noqa: BLE001 - a queue outage must not break visits
        log.warning("SmartQueue request %s failed: %s", path, exc)
        return None


def create_visit_token(visit, hospital) -> str | None:
    """Ask SmartQueue for a token for a scheduled visit.

    Returns the token number, or None when SmartQueue is off or does not
    answer. The visit id is the external reference, so a retry reuses the
    same token in SmartQueue.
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
    token = (response or {}).get("token") or {}
    return token.get("token_number")


def close_visit_token(visit, status: str) -> None:
    """Tell SmartQueue that the visit ended: status is completed or skipped."""
    if not visit.queue_token:
        return
    _post(f"/api/integration/tokens/{visit.id}/status", {"status": status})
