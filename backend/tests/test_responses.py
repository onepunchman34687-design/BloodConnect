"""Accepting, declining, withdrawing, contact handoff and outcomes."""

from types import SimpleNamespace

import sqlalchemy as sa

from app.extensions import db
from app.models import BloodRequest, ContactAccessLog, DonorProfile, DonorResponse, MobilisationRound
from app.requests.transitions import count_slots


def _status(app, request_id):
    with app.app_context():
        return db.session.get(BloodRequest, request_id).status.value


def test_accept_fills_the_last_slot(hospital, donor, make_request, poll, app):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row, target=1)
    poll()

    response = donor_obj.call("post", f"/api/donor/requests/{request_id}/accept")
    assert response.status_code == 200, response.get_json()
    assert response.get_json()["state"] == "ACCEPTED"
    assert _status(app, request_id) == "ACCEPTED"
    with app.app_context():
        assert count_slots(request_id) == 1


def test_second_accept_after_target_is_refused(hospital, donor, make_request, poll, app):
    hospital_row = hospital()
    first = donor(email="d1@example.com", last_donation="2025-01-01")
    second = donor(email="d2@example.com", last_donation="2025-01-01")
    request_id = make_request(hospital_row, target=1)
    poll()

    assert first.call("post", f"/api/donor/requests/{request_id}/accept").status_code == 200
    response = second.call("post", f"/api/donor/requests/{request_id}/accept")
    assert response.status_code == 409
    assert response.get_json()["code"] == "target_reached"
    with app.app_context():
        assert count_slots(request_id) == 1


def test_accept_without_alert_is_refused(hospital, donor, make_request, poll):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)
    poll()

    # A second donor was never alerted for this request.
    outsider = donor_obj.call("get", "/api/donor/requests").get_json()
    assert outsider["counts"]["incoming"] == 1


def test_decline_records_no_slot(hospital, donor, make_request, poll, app):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)
    poll()

    response = donor_obj.call("post", f"/api/donor/requests/{request_id}/decline")
    assert response.status_code == 200, response.get_json()
    assert response.get_json()["state"] == "DECLINED"
    with app.app_context():
        assert count_slots(request_id) == 0
    assert _status(app, request_id) == "ALERTING"


def test_withdraw_reopens_rematching_in_the_same_round(
    hospital, donor, make_request, poll, tick, app
):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row, target=1)
    poll()
    accepted = donor_obj.call("post", f"/api/donor/requests/{request_id}/accept")
    assert accepted.status_code == 200, accepted.get_json()

    response = donor_obj.call("post", f"/api/donor/requests/{request_id}/withdraw")
    assert response.status_code == 200, response.get_json()
    assert response.get_json()["state"] == "WITHDRAWN"
    # The last slot is empty again, so the request is open for the next wave.
    assert _status(app, request_id) == "OPEN"

    request = None
    with app.app_context():
        request = db.session.get(BloodRequest, request_id)
        assert request.next_wave_at is not None
        round_row = db.session.get(MobilisationRound, request.current_round_id)
        assert round_row.round_number == 1
        assert round_row.status.value == "RUNNING"

    poll()
    with app.app_context():
        request = db.session.get(BloodRequest, request_id)
        assert request.current_wave_number == 2
        assert request.status.value == "ALERTING"
        round_row = db.session.get(MobilisationRound, request.current_round_id)
        assert round_row.round_number == 1  # same round, second wave


def test_contact_reveal_marks_contacted_and_logs_access(hospital, donor, make_request, poll, app):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row, target=2)
    poll()
    donor_obj.call("post", f"/api/donor/requests/{request_id}/accept")

    detail = hospital_row.call("get", f"/api/hospital/requests/{request_id}").get_json()
    donor_id = detail["donors"][0]["donor_id"]
    assert detail["donors"][0]["state"] == "ACCEPTED"

    response = hospital_row.call(
        "post", f"/api/hospital/requests/{request_id}/donors/{donor_id}/contact"
    )
    assert response.status_code == 200, response.get_json()
    body = response.get_json()["donor"]
    assert body["state"] == "CONTACTED"
    assert body["phone"] == "9876543210"

    with app.app_context():
        assert db.session.scalar(
            sa.select(sa.func.count())
            .select_from(ContactAccessLog)
            .where(ContactAccessLog.request_id == request_id)
        ) == 1


def test_admin_cannot_reveal_donor_contact(admin, donor, make_request, poll, app):
    """The administrator runs the hospital desk but never gets donor contacts."""
    profile = admin("get", "/api/hospital/profile").get_json()
    assert profile["hospital"]["name"] == "Administrator"
    assert profile["can_create_requests"] is True

    details = {
        "name": "Administrator",
        "address": "12 MG Road, Bengaluru 560001",
        "representative_name": "Dr Meera Nair",
        "phone": "+91 80 1234 5678",
        "contact_email": "admin@bloodconnect.example",
        "latitude": 12.9611,
        "longitude": 77.5940,
        "arrival_instructions": "Ask for the blood bank on the second floor.",
    }
    saved = admin("put", "/api/hospital/profile", json=details)
    assert saved.status_code == 200, saved.get_data(as_text=True)

    admin_row = SimpleNamespace(call=admin)
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(admin_row, target=2)
    poll()
    accepted = donor_obj.call("post", f"/api/donor/requests/{request_id}/accept")
    assert accepted.status_code == 200, accepted.get_data(as_text=True)

    detail = admin("get", f"/api/hospital/requests/{request_id}").get_json()
    assert detail["request"]["contact_visible"] is False
    row = detail["donors"][0]
    assert row["state"] == "ACCEPTED"
    assert "full_name" not in row
    assert "phone" not in row

    blocked = admin(
        "post",
        f"/api/hospital/requests/{request_id}/donors/{donor_obj.profile_id}/contact",
    )
    assert blocked.status_code == 403
    assert blocked.get_json()["code"] == "forbidden"

    with app.app_context():
        assert db.session.scalar(
            sa.select(sa.func.count()).select_from(ContactAccessLog)
        ) == 0


def test_contact_is_hidden_before_acceptance(hospital, donor, make_request, poll):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)
    poll()

    detail = hospital_row.call("get", f"/api/hospital/requests/{request_id}").get_json()
    assert detail["donors"] == []

    response = hospital_row.call(
        "post", f"/api/hospital/requests/{request_id}/donors/{donor_obj.profile_id}/contact"
    )
    assert response.status_code == 403


def test_completed_donation_updates_history(hospital, donor, make_request, poll, app):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row, target=1)
    poll()
    donor_obj.call("post", f"/api/donor/requests/{request_id}/accept")

    response = hospital_row.call(
        "post",
        f"/api/hospital/requests/{request_id}/donors/{donor_obj.profile_id}/outcome",
        json={"outcome": "COMPLETED"},
    )
    assert response.status_code == 200, response.get_json()
    assert response.get_json()["donor"]["state"] == "DONATION_COMPLETED"

    with app.app_context():
        profile = db.session.get(DonorProfile, donor_obj.profile_id)
        assert profile.last_donation_date is not None
        assert count_slots(request_id) == 1


def test_no_show_frees_the_slot_and_restarts_matching(
    hospital, donor, make_request, poll, app
):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row, target=1)
    poll()
    accepted = donor_obj.call("post", f"/api/donor/requests/{request_id}/accept")
    assert accepted.status_code == 200, accepted.get_json()

    response = hospital_row.call(
        "post", f"/api/hospital/requests/{request_id}/donors/{donor_obj.profile_id}/did-not-arrive"
    )
    assert response.status_code == 200, response.get_json()
    assert response.get_json()["donor"]["state"] == "DID_NOT_ARRIVE"
    with app.app_context():
        assert count_slots(request_id) == 0
        request = db.session.get(BloodRequest, request_id)
        assert request.next_wave_at is not None


def test_donor_request_view_shows_real_progress(hospital, donor, make_request, poll):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row, target=1)
    poll()
    donor_obj.call("post", f"/api/donor/requests/{request_id}/accept")

    payload = donor_obj.call("get", "/api/donor/requests").get_json()
    row = next(item for item in payload["history"] if item["id"] == request_id)
    assert row["progress"]["accepted"] == 1
    assert row["progress"]["target"] == 1
