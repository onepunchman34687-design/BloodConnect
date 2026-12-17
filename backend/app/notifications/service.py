"""Notifications: durable delivery records and the three channels.

Delivery is at-least-once. A crash after a provider accepts a message but before
PostgreSQL records SENT can produce a duplicate. Idempotency keys are sent where
a provider supports them, and in-app notifications are keyed by delivery, so a
repeat makes no second row. Exactly-once external delivery is not claimed.
"""

import json
import smtplib
from datetime import timedelta
from email.message import EmailMessage

import sqlalchemy as sa
from flask import current_app

from ..common.clock import now as clock_now
from ..extensions import db
from ..models import (
    BloodRequest,
    DonorProfile,
    DonorResponse,
    Hospital,
    Notification,
    NotificationDelivery,
    NotificationSubscription,
)
from ..models.enums import (
    Channel,
    DeliveryPurpose,
    DeliveryStatus,
    ResponseState,
)


class DeliveryError(Exception):
    """A channel could not deliver the message this time.

    ``retryable`` is False for permanent failures such as missing credentials
    or an invalid push subscription. ``code`` is a short safe value stored in
    the delivery row instead of raw provider errors.
    """

    def __init__(self, code: str, *, retryable: bool = True) -> None:
        super().__init__(code)
        self.code = code
        self.retryable = retryable


def notify_user(user_id, title: str, body: str, *, request_id=None) -> Notification:
    """An in-app notification for any signed-in user (used for hospitals)."""
    row = Notification(user_id=user_id, request_id=request_id, title=title, body=body)
    db.session.add(row)
    return row


def notify_donor(donor_id, title: str, body: str, *, request_id=None) -> Notification:
    donor = db.session.get(DonorProfile, donor_id)
    if donor is None:
        raise ValueError("Unknown donor")
    return notify_user(donor.user_id, title, body, request_id=request_id)


def _channels_for(donor: DonorProfile) -> list[Channel]:
    channels = [Channel.IN_APP]
    if donor.email:
        channels.append(Channel.EMAIL)
    has_push = db.session.scalar(
        sa.select(sa.func.count())
        .select_from(NotificationSubscription)
        .where(
            NotificationSubscription.donor_id == donor.id,
            NotificationSubscription.active.is_(True),
        )
    )
    if has_push:
        channels.append(Channel.PUSH)
    return channels


def mobilisation_message(request: BloodRequest) -> tuple[str, str]:
    hospital = db.session.get(Hospital, request.hospital_id)
    hospital_name = hospital.name if hospital and hospital.name else "A verified hospital"
    title = "Blood donors needed nearby"
    body = (
        f"{hospital_name} needs {request.blood_group.value} donors nearby. "
        "Open BloodConnect to see the request and respond. Responding is voluntary."
    )
    return title, body


def create_mobilisation_deliveries(
    request: BloodRequest, round_row, donors, *, now=None
) -> list[NotificationDelivery]:
    """Create one delivery row per donor and channel. Safe to repeat."""
    moment = now or clock_now()
    title, body = mobilisation_message(request)
    created: list[NotificationDelivery] = []

    for donor, distance in donors:
        # The donor response row is the durable "alerted" record.
        existing = db.session.scalar(
            sa.select(DonorResponse).where(
                DonorResponse.request_id == request.id,
                DonorResponse.donor_id == donor.id,
            )
        )
        if existing is None:
            db.session.add(
                DonorResponse(
                    request_id=request.id,
                    donor_id=donor.id,
                    round_id=round_row.id if round_row else None,
                    state=ResponseState.ALERTED,
                    notified_at=moment,
                )
            )
        from ..models import DonorMatch

        db.session.add(
            DonorMatch(
                request_id=request.id,
                round_id=round_row.id if round_row else None,
                donor_id=donor.id,
                distance_km=distance,
            )
        )

        for channel in _channels_for(donor):
            key = f"{DeliveryPurpose.MOBILISATION.value}:{request.id}:{donor.id}:{channel.value}"
            exists = db.session.scalar(
                sa.select(sa.func.count())
                .select_from(NotificationDelivery)
                .where(NotificationDelivery.idempotency_key == key)
            )
            if exists:
                continue
            delivery = NotificationDelivery(
                request_id=request.id,
                round_id=round_row.id if round_row else None,
                donor_id=donor.id,
                channel=channel,
                purpose=DeliveryPurpose.MOBILISATION,
                status=DeliveryStatus.PENDING,
                idempotency_key=key,
            )
            db.session.add(delivery)
            created.append(delivery)

    return created


# --- Channel senders ---------------------------------------------------------
def _send_in_app(delivery: NotificationDelivery, donor: DonorProfile, title: str, body: str) -> None:
    existing = db.session.scalar(
        sa.select(Notification).where(Notification.delivery_id == delivery.id)
    )
    if existing is not None:
        return
    db.session.add(
        Notification(
            user_id=donor.user_id,
            request_id=delivery.request_id,
            delivery_id=delivery.id,
            title=title,
            body=body,
        )
    )
    db.session.flush()


def _send_email(donor: DonorProfile, title: str, body: str, idempotency_key: str) -> None:
    cfg = current_app.config
    if not cfg.get("SMTP_HOST"):
        raise DeliveryError("email_not_configured", retryable=False)
    if not donor.email:
        raise DeliveryError("email_missing_recipient", retryable=False)

    message = EmailMessage()
    message["Subject"] = title
    message["From"] = cfg["SMTP_FROM"]
    message["To"] = donor.email
    message["Message-ID"] = f"<{idempotency_key}@bloodconnect>"
    message.set_content(body)

    try:
        with smtplib.SMTP(cfg["SMTP_HOST"], int(cfg["SMTP_PORT"]), timeout=10) as server:
            if cfg.get("SMTP_USE_TLS"):
                server.starttls()
            if cfg.get("SMTP_USER"):
                server.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"])
            server.send_message(message)
    except smtplib.SMTPAuthenticationError as err:
        raise DeliveryError("email_auth_failed", retryable=False) from err
    except smtplib.SMTPRecipientsRefused as err:
        raise DeliveryError("email_recipient_refused", retryable=False) from err
    except smtplib.SMTPResponseException as err:
        # 5xx replies are permanent; 4xx replies are temporary.
        smtp_code = int(getattr(err, "smtp_code", 0) or 0)
        if 400 <= smtp_code < 500:
            raise DeliveryError("email_server_unavailable", retryable=True) from err
        raise DeliveryError("email_rejected", retryable=False) from err
    except TimeoutError as err:
        raise DeliveryError("email_timeout", retryable=True) from err
    except (OSError, smtplib.SMTPException) as err:
        raise DeliveryError("email_network_error", retryable=True) from err


def _send_push(donor: DonorProfile, title: str, body: str) -> None:
    cfg = current_app.config
    if not cfg.get("VAPID_PRIVATE_KEY") or not cfg.get("VAPID_PUBLIC_KEY"):
        raise DeliveryError("push_not_configured", retryable=False)

    try:
        from pywebpush import WebPushException, webpush  # type: ignore
    except ImportError as err:  # pragma: no cover - optional dependency
        raise DeliveryError("push_library_missing", retryable=False) from err

    subscriptions = db.session.scalars(
        sa.select(NotificationSubscription).where(
            NotificationSubscription.donor_id == donor.id,
            NotificationSubscription.active.is_(True),
        )
    ).all()
    if not subscriptions:
        raise DeliveryError("no_push_subscription", retryable=False)

    payload = json.dumps({"title": title, "body": body})
    sent = 0
    had_retryable = False
    had_permanent = False
    for subscription in subscriptions:
        try:
            webpush(
                subscription_info={
                    "endpoint": subscription.endpoint,
                    "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
                },
                data=payload,
                vapid_private_key=cfg["VAPID_PRIVATE_KEY"],
                vapid_claims={"sub": cfg["VAPID_SUBJECT"]},
                timeout=10,
            )
            sent += 1
        except WebPushException as err:
            response = getattr(err, "response", None)
            status = getattr(response, "status_code", None)
            if status in {404, 410}:
                subscription.active = False
                had_permanent = True
            elif status == 429 or (isinstance(status, int) and status >= 500):
                had_retryable = True
            elif isinstance(status, int) and 400 <= status < 500:
                had_permanent = True
            else:
                # Some providers only expose the status in the message.
                text = str(err)
                if "410" in text or "404" in text:
                    subscription.active = False
                    had_permanent = True
                else:
                    had_retryable = True
        except (TimeoutError, OSError):
            had_retryable = True

    if sent:
        return
    if had_retryable:
        raise DeliveryError("push_unavailable", retryable=True)
    if had_permanent:
        raise DeliveryError("push_subscription_invalid", retryable=False)
    raise DeliveryError("push_failed", retryable=True)


# --- Dispatch ----------------------------------------------------------------
def _claim_deliveries(limit: int, moment) -> list:
    rows = db.session.execute(
        sa.text(
            """
            SELECT id FROM notification_deliveries
            WHERE status = 'PENDING'
              AND (next_retry_at IS NULL OR next_retry_at <= :now)
            ORDER BY created_at
            LIMIT :limit
            FOR UPDATE SKIP LOCKED
            """
        ),
        {"now": moment, "limit": limit},
    ).scalars().all()

    if not rows:
        return []

    db.session.execute(
        sa.update(NotificationDelivery)
        .where(NotificationDelivery.id.in_(rows))
        .values(status=DeliveryStatus.PROCESSING, processing_at=moment)
    )
    db.session.commit()
    return rows


def recover_stuck(now=None) -> int:
    """Return abandoned PROCESSING rows to PENDING so they are retried."""
    moment = now or clock_now()
    timeout = int(current_app.config["DELIVERY_PROCESSING_TIMEOUT_SECONDS"])
    cutoff = moment - timedelta(seconds=timeout)
    result = db.session.execute(
        sa.update(NotificationDelivery)
        .where(
            NotificationDelivery.status == DeliveryStatus.PROCESSING,
            NotificationDelivery.processing_at < cutoff,
        )
        .values(status=DeliveryStatus.PENDING, processing_at=None)
    )
    db.session.commit()
    return result.rowcount or 0


def dispatch_pending(limit: int = 50, now=None) -> dict:
    """Send claimed deliveries. No database lock is held during a send."""
    moment = now or clock_now()
    claimed = _claim_deliveries(limit, moment)
    stats = {"claimed": len(claimed), "sent": 0, "failed": 0, "retrying": 0}

    for delivery_id in claimed:
        delivery = db.session.get(NotificationDelivery, delivery_id)
        if delivery is None:
            continue
        donor = db.session.get(DonorProfile, delivery.donor_id)
        request = db.session.get(BloodRequest, delivery.request_id)
        if donor is None or request is None:
            delivery.status = DeliveryStatus.FAILED
            delivery.last_error = "missing_reference"
            db.session.commit()
            stats["failed"] += 1
            continue

        title, body = mobilisation_message(request)
        delivery.attempts = (delivery.attempts or 0) + 1

        try:
            if delivery.channel == Channel.IN_APP:
                _send_in_app(delivery, donor, title, body)
            elif delivery.channel == Channel.EMAIL:
                _send_email(donor, title, body, delivery.idempotency_key)
            else:
                _send_push(donor, title, body)

            delivery.status = DeliveryStatus.SENT
            delivery.sent_at = moment
            delivery.last_error = None
            delivery.next_retry_at = None
            stats["sent"] += 1
        except DeliveryError as err:
            max_attempts = max(1, min(int(current_app.config["DELIVERY_MAX_ATTEMPTS"]), 10))
            delivery.last_error = err.code[:500]
            if not err.retryable or delivery.attempts >= max_attempts:
                delivery.status = DeliveryStatus.FAILED
                stats["failed"] += 1
            else:
                delivery.status = DeliveryStatus.PENDING
                delivery.processing_at = None
                delay_minutes = min(2 * delivery.attempts, 30)
                delivery.next_retry_at = moment + timedelta(minutes=delay_minutes)
                stats["retrying"] += 1
        except Exception:  # pragma: no cover - unexpected provider error
            # Never store raw provider output; it can contain recipient data or
            # credentials. The short code is enough for operations.
            delivery.status = DeliveryStatus.FAILED
            delivery.last_error = "unexpected_error"
            stats["failed"] += 1

        db.session.commit()

    return stats


def expire_pending_for_request(request_id) -> int:
    result = db.session.execute(
        sa.update(NotificationDelivery)
        .where(
            NotificationDelivery.request_id == request_id,
            NotificationDelivery.status
            .in_([DeliveryStatus.PENDING, DeliveryStatus.PROCESSING]),
        )
        .values(status=DeliveryStatus.EXPIRED)
    )
    return result.rowcount or 0


def unread_count(user_id) -> int:
    return int(
        db.session.scalar(
            sa.select(sa.func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        )
        or 0
    )
