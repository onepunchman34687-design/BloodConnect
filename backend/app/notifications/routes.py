"""Notification endpoints: in-app inbox and web push subscriptions."""

import sqlalchemy as sa
from flask import current_app, g, jsonify

from ..common.clock import now as clock_now
from ..common.errors import ApiError
from ..common.validation import require_json_body, require_string
from ..extensions import db
from ..models import DonorProfile, Notification, NotificationSubscription
from . import service


def _donor_profile() -> DonorProfile | None:
    return db.session.scalar(
        sa.select(DonorProfile).where(DonorProfile.user_id == g.user.id)
    )


def register_routes(bp) -> None:
    @bp.get("")
    def list_notifications():
        limit = 50
        rows = db.session.scalars(
            sa.select(Notification)
            .where(Notification.user_id == g.user.id)
            .order_by(Notification.created_at.desc())
            .limit(limit)
        ).all()
        return jsonify(
            notifications=[row.to_dict() for row in rows],
            unread=service.unread_count(g.user.id),
        )

    @bp.post("/<uuid:notification_id>/read")
    def mark_read(notification_id):
        row = db.session.get(Notification, notification_id)
        if row is None or row.user_id != g.user.id:
            raise ApiError("Notification not found.", 404, "not_found")
        row.read_at = row.read_at or clock_now()
        db.session.commit()
        return jsonify(message="Marked as read.", unread=service.unread_count(g.user.id))

    @bp.post("/read-all")
    def mark_all_read():
        db.session.execute(
            sa.update(Notification)
            .where(Notification.user_id == g.user.id, Notification.read_at.is_(None))
            .values(read_at=clock_now())
        )
        db.session.commit()
        return jsonify(message="All notifications marked as read.", unread=0)

    @bp.get("/push-key")
    def push_key():
        return jsonify(
            public_key=current_app.config.get("VAPID_PUBLIC_KEY", ""),
            supported=bool(current_app.config.get("VAPID_PUBLIC_KEY")),
        )

    @bp.post("/push-subscribe")
    def push_subscribe():
        profile = _donor_profile()
        if profile is None:
            raise ApiError("Only donors can receive push alerts.", 403, "forbidden")
        body = require_json_body()
        endpoint = require_string(body, "endpoint", "Endpoint")
        keys = body.get("keys") or {}
        p256dh = str(keys.get("p256dh") or "").strip()
        auth = str(keys.get("auth") or "").strip()
        if not endpoint.startswith("https://") or len(p256dh) < 10 or len(auth) < 6:
            raise ApiError("Invalid push subscription.", 400, "invalid_input")

        existing = db.session.scalar(
            sa.select(NotificationSubscription).where(
                NotificationSubscription.endpoint == endpoint
            )
        )
        if existing is None:
            existing = NotificationSubscription(
                donor_id=profile.id,
                endpoint=endpoint,
                p256dh=p256dh,
                auth=auth,
                user_agent=str(body.get("user_agent") or "")[:200] or None,
            )
            db.session.add(existing)
        else:
            existing.donor_id = profile.id
            existing.p256dh = p256dh
            existing.auth = auth
            existing.active = True
        db.session.commit()
        return jsonify(message="Push alerts enabled for this browser.")

    @bp.post("/push-unsubscribe")
    def push_unsubscribe():
        profile = _donor_profile()
        if profile is None:
            raise ApiError("Only donors can have push subscriptions.", 403, "forbidden")
        body = require_json_body()
        endpoint = str(body.get("endpoint") or "").strip()
        db.session.execute(
            sa.update(NotificationSubscription)
            .where(
                NotificationSubscription.donor_id == profile.id,
                NotificationSubscription.endpoint == endpoint,
            )
            .values(active=False)
        )
        db.session.commit()
        return jsonify(message="Push alerts turned off for this browser.")
