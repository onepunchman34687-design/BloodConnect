"""Audit helpers.

Every sensitive administrator action and every request status change writes a
row here. Audit rows hold identifiers, not copies of personal data.
"""

from flask import g

from ..extensions import db
from ..models import AuditLog, RequestEvent


def record_audit(
    action: str,
    *,
    target_type: str | None = None,
    target_id=None,
    detail: dict | None = None,
    actor_user_id=None,
) -> AuditLog:
    actor = actor_user_id or getattr(g, "user", None)
    row = AuditLog(
        actor_user_id=actor.id if getattr(actor, "id", None) else actor,
        action=action,
        target_type=target_type,
        target_id=target_id,
        detail=detail or {},
    )
    db.session.add(row)
    return row


def record_request_event(
    request_id,
    event_type: str,
    *,
    old_status: str | None = None,
    new_status: str | None = None,
    detail: dict | None = None,
    actor_user_id=None,
) -> RequestEvent:
    actor = actor_user_id or getattr(g, "user", None)
    row = RequestEvent(
        request_id=request_id,
        event_type=event_type,
        old_status=old_status,
        new_status=new_status,
        actor_user_id=actor.id if getattr(actor, "id", None) else actor,
        detail=detail or {},
    )
    db.session.add(row)
    return row
