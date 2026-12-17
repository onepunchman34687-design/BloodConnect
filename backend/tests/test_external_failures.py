"""Notification failure handling with mocked providers (no real network)."""

import smtplib
import sys
import types
from types import SimpleNamespace

import sqlalchemy as sa

from app.extensions import db
from app.models import NotificationDelivery, NotificationSubscription


def _delivery(app, request_id, channel):
    with app.app_context():
        return db.session.scalar(
            sa.select(NotificationDelivery).where(
                NotificationDelivery.request_id == request_id,
                NotificationDelivery.channel == channel,
            )
        )


class _SMTPBase:
    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def starttls(self):
        pass

    def login(self, *args):
        pass

    def send_message(self, message):
        pass


def test_email_auth_failure_is_permanent_and_not_retried(
    hospital, donor, make_request, poll, app, monkeypatch
):
    class FailingSMTP(_SMTPBase):
        def login(self, *args):
            raise smtplib.SMTPAuthenticationError(535, b"bad credentials")

    monkeypatch.setitem(app.config, "SMTP_HOST", "smtp.test")
    monkeypatch.setitem(app.config, "SMTP_USER", "mailer")
    monkeypatch.setitem(app.config, "SMTP_PASSWORD", "password")
    monkeypatch.setattr(smtplib, "SMTP", FailingSMTP)

    hospital_row = hospital()
    donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)
    poll()

    delivery = _delivery(app, request_id, "EMAIL")
    assert delivery.status.value == "FAILED"
    assert delivery.attempts == 1
    assert delivery.last_error == "email_auth_failed"
    assert "bad credentials" not in (delivery.last_error or "")


def test_email_timeout_is_retried_only_up_to_the_limit(
    hospital, donor, make_request, poll, tick, app, monkeypatch
):
    class TimeoutSMTP(_SMTPBase):
        def send_message(self, message):
            raise TimeoutError("provider timed out")

    monkeypatch.setitem(app.config, "SMTP_HOST", "smtp.test")
    monkeypatch.setitem(app.config, "SMTP_USE_TLS", False)
    monkeypatch.setitem(app.config, "DELIVERY_MAX_ATTEMPTS", 2)
    monkeypatch.setattr(smtplib, "SMTP", TimeoutSMTP)

    hospital_row = hospital()
    donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)
    poll()

    delivery = _delivery(app, request_id, "EMAIL")
    assert delivery.status.value == "PENDING"
    assert delivery.attempts == 1
    assert delivery.last_error == "email_timeout"
    assert delivery.next_retry_at is not None

    tick(minutes=10)
    poll()
    delivery = _delivery(app, request_id, "EMAIL")
    assert delivery.status.value == "FAILED"
    assert delivery.attempts == 2

    tick(minutes=60)
    poll()
    delivery = _delivery(app, request_id, "EMAIL")
    assert delivery.status.value == "FAILED"
    assert delivery.attempts == 2


def test_push_gone_deactivates_subscription_without_retrying(
    hospital, donor, make_request, poll, app, monkeypatch
):
    donor_obj = donor(last_donation="2025-01-01")
    subscribed = donor_obj.call(
        "post",
        "/api/notifications/push-subscribe",
        json={
            "endpoint": "https://push.example/gone",
            "keys": {"p256dh": "x" * 20, "auth": "y" * 10},
        },
    )
    assert subscribed.status_code == 200

    fake_module = types.ModuleType("pywebpush")

    class WebPushException(Exception):
        def __init__(self, message, response=None):
            super().__init__(message)
            self.response = response

    def fake_webpush(**kwargs):
        raise WebPushException("gone", response=SimpleNamespace(status_code=410))

    fake_module.WebPushException = WebPushException
    fake_module.webpush = fake_webpush
    monkeypatch.setitem(sys.modules, "pywebpush", fake_module)
    monkeypatch.setitem(app.config, "VAPID_PUBLIC_KEY", "public")
    monkeypatch.setitem(app.config, "VAPID_PRIVATE_KEY", "private")

    request_id = make_request(hospital())
    poll()

    delivery = _delivery(app, request_id, "PUSH")
    assert delivery.status.value == "FAILED"
    assert delivery.attempts == 1
    assert delivery.last_error == "push_subscription_invalid"

    with app.app_context():
        subscription = db.session.scalar(
            sa.select(NotificationSubscription).where(
                NotificationSubscription.donor_id == donor_obj.profile_id
            )
        )
        assert subscription is not None
        assert subscription.active is False
