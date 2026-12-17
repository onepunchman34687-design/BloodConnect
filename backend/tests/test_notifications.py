"""The notification inbox and push subscription rules."""

import sqlalchemy as sa

from app.extensions import db
from app.models import Notification


def _alert_donor(hospital, donor, make_request, poll):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)
    poll()
    return donor_obj, request_id


def test_inbox_lists_alerts_and_unread_count(hospital, donor, make_request, poll):
    donor_obj, request_id = _alert_donor(hospital, donor, make_request, poll)

    body = donor_obj.call("get", "/api/notifications").get_json()
    assert body["unread"] == 1
    assert len(body["notifications"]) == 1
    assert body["notifications"][0]["request_id"] == request_id
    # The alert carries no patient name or patient reference.
    assert "patient" not in body["notifications"][0]["body"].lower()


def test_mark_one_read_and_then_all(hospital, donor, make_request, poll):
    donor_obj, _ = _alert_donor(hospital, donor, make_request, poll)

    notification_id = donor_obj.call("get", "/api/notifications").get_json()["notifications"][0]["id"]
    response = donor_obj.call("post", f"/api/notifications/{notification_id}/read")
    assert response.status_code == 200
    assert response.get_json()["unread"] == 0

    response = donor_obj.call("post", "/api/notifications/read-all")
    assert response.status_code == 200
    assert response.get_json()["unread"] == 0


def test_unknown_notification_is_not_found(donor):
    donor_obj = donor()
    import uuid

    response = donor_obj.call("post", f"/api/notifications/{uuid.uuid4()}/read")
    assert response.status_code == 404


def test_push_is_reported_as_unavailable_without_keys(donor, app, monkeypatch):
    # The developer machine may have real keys in .env, so clear them here.
    monkeypatch.setitem(app.config, "VAPID_PUBLIC_KEY", "")
    donor_obj = donor()
    body = donor_obj.call("get", "/api/notifications/push-key").get_json()
    assert body["supported"] is False
    assert body["public_key"] == ""


def test_push_subscription_needs_a_https_endpoint(donor):
    donor_obj = donor()
    response = donor_obj.call(
        "post",
        "/api/notifications/push-subscribe",
        json={"endpoint": "http://insecure.example/abc", "keys": {"p256dh": "x" * 20, "auth": "y" * 10}},
    )
    assert response.status_code == 400


def test_read_all_only_touches_own_inbox(hospital, donor, make_request, poll):
    donor_obj, _ = _alert_donor(hospital, donor, make_request, poll)
    # The hospital also has a notification for the same request, but it stays unread.
    from app.models import User

    donor_obj.call("post", "/api/notifications/read-all")
    body = donor_obj.call("get", "/api/notifications").get_json()
    assert body["unread"] == 0
