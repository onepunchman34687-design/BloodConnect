"""Donation visits: a donor asks a hospital, the hospital sets time and place."""


def test_donor_sees_hospitals_and_asks_to_donate(hospital, donor):
    donor_obj = donor()
    hospital_row = hospital()

    hospitals = donor_obj.call("get", "/api/donor/hospitals").get_json()["hospitals"]
    assert [row["name"] for row in hospitals] == ["City General Hospital"]
    assert hospitals[0]["distance_km"] is not None
    assert hospitals[0]["open_visit"] is None

    response = donor_obj.call(
        "post", f"/api/donor/hospitals/{hospital_row.hospital_id}/visits"
    )
    assert response.status_code == 201, response.get_data(as_text=True)
    visit = response.get_json()["visit"]
    assert visit["status"] == "SCHEDULED"
    assert visit["scheduled_at"].endswith("+05:30")
    assert visit["scheduled_at"].startswith("2026-06-02T10:00")
    assert visit["place"]

    response = donor_obj.call(
        "post", f"/api/donor/hospitals/{hospital_row.hospital_id}/visits"
    )
    assert response.status_code == 409
    assert response.get_json()["code"] == "duplicate_visit"


def test_hospital_schedules_the_visit_and_the_donor_sees_it(hospital, donor):
    donor_obj = donor()
    hospital_row = hospital()
    visit = donor_obj.call(
        "post", f"/api/donor/hospitals/{hospital_row.hospital_id}/visits"
    ).get_json()["visit"]

    rows = hospital_row.call("get", "/api/hospital/visits").get_json()["visits"]
    assert rows[0]["donor"]["full_name"] == "Asha Rao"
    assert rows[0]["donor"]["blood_group"] == "O+"
    assert rows[0]["donor"]["phone"]

    response = hospital_row.call(
        "post",
        f"/api/hospital/visits/{visit['id']}/schedule",
        json={"scheduled_at": "2026-06-03T10:00:00+00:00", "place": "Blood bank, 2nd floor"},
    )
    assert response.status_code == 200, response.get_data(as_text=True)
    assert response.get_json()["visit"]["status"] == "SCHEDULED"

    donor_visits = donor_obj.call("get", "/api/donor/visits").get_json()["visits"]
    assert donor_visits[0]["place"] == "Blood bank, 2nd floor"
    assert donor_visits[0]["hospital"]["name"] == "City General Hospital"
    assert donor_visits[0]["status"] == "SCHEDULED"


def test_visit_needs_consent_and_a_complete_profile(hospital, donor):
    donor_obj = donor(consent=False, available=False, alerts=False)
    hospital_row = hospital()

    response = donor_obj.call(
        "post", f"/api/donor/hospitals/{hospital_row.hospital_id}/visits"
    )
    assert response.status_code == 409
    assert response.get_json()["code"] == "consent_required"


def test_another_hospital_cannot_schedule_the_visit(hospital, donor):
    donor_obj = donor()
    first = hospital(email="first@example.com")
    second = hospital(email="second@example.com", name="Second Hospital")
    visit = donor_obj.call("post", f"/api/donor/hospitals/{first.hospital_id}/visits").get_json()[
        "visit"
    ]

    response = second.call(
        "post",
        f"/api/hospital/visits/{visit['id']}/schedule",
        json={"scheduled_at": "2026-06-03T10:00:00+00:00", "place": "Blood bank"},
    )
    assert response.status_code == 404


def test_scheduled_message_shows_the_hospital_clock_time(hospital, donor):
    donor_obj = donor()
    hospital_row = hospital()
    visit = donor_obj.call(
        "post", f"/api/donor/hospitals/{hospital_row.hospital_id}/visits"
    ).get_json()["visit"]

    # The browser sends its own offset. 3:30 PM in +05:30 must stay 3:30 PM.
    response = hospital_row.call(
        "post",
        f"/api/hospital/visits/{visit['id']}/schedule",
        json={"scheduled_at": "2026-06-03T15:30:00+05:30", "place": "Blood bank"},
    )
    assert response.status_code == 200, response.get_data(as_text=True)

    bodies = [
        row["body"]
        for row in donor_obj.call("get", "/api/notifications").get_json()["notifications"]
    ]
    assert any("03 Jun 2026, 03:30 PM" in body for body in bodies)


def test_completed_visit_records_the_donation_date(hospital, donor, app):
    from app.models import DonorProfile
    from app.extensions import db
    from tests.conftest import FIXED_NOW

    donor_obj = donor(last_donation="2025-01-01")
    hospital_row = hospital()
    visit = donor_obj.call(
        "post", f"/api/donor/hospitals/{hospital_row.hospital_id}/visits"
    ).get_json()["visit"]
    hospital_row.call(
        "post",
        f"/api/hospital/visits/{visit['id']}/schedule",
        json={"scheduled_at": "2026-06-03T10:00:00+00:00", "place": "Blood bank"},
    )

    response = hospital_row.call("post", f"/api/hospital/visits/{visit['id']}/complete")
    assert response.status_code == 200, response.get_data(as_text=True)

    with app.app_context():
        profile = db.session.scalar(
            db.select(DonorProfile).where(DonorProfile.id == donor_obj.profile_id)
        )
        assert profile.last_donation_date == FIXED_NOW.date()
        assert profile.donation_source.value == "HOSPITAL"


def test_suspended_hospital_cannot_change_visits(hospital, donor, app):
    from app.extensions import db
    from app.models import Hospital
    from app.models.enums import HospitalStatus

    donor_obj = donor()
    hospital_row = hospital()
    visit = donor_obj.call(
        "post", f"/api/donor/hospitals/{hospital_row.hospital_id}/visits"
    ).get_json()["visit"]
    hospital_row.call(
        "post",
        f"/api/hospital/visits/{visit['id']}/schedule",
        json={"scheduled_at": "2026-06-03T10:00:00+00:00", "place": "Blood bank"},
    )

    with app.app_context():
        row = db.session.get(Hospital, hospital_row.hospital_id)
        row.status = HospitalStatus.SUSPENDED
        db.session.commit()

    actions = {
        "schedule": {"scheduled_at": "2026-06-04T10:00:00+00:00", "place": "Blood bank"},
        "complete": None,
        "cancel": None,
    }
    for action, body in actions.items():
        response = hospital_row.call(
            "post", f"/api/hospital/visits/{visit['id']}/{action}", json=body
        )
        assert response.status_code == 409, action
        assert response.get_json()["code"] == "suspended", action


def test_schedule_creates_a_smartqueue_token_and_complete_closes_it(
    hospital, donor, app, monkeypatch
):
    from app.integrations import smartqueue

    calls = []

    def fake_post(path, payload):
        calls.append((path, payload))
        if path == "/api/integration/tokens":
            return {"token": {"token_number": "T-0042", "status": "active"}}
        return {"token": {"token_number": "T-0042", "status": payload["status"]}}

    monkeypatch.setitem(app.config, "SMARTQUEUE_URL", "http://smartqueue.test")
    monkeypatch.setattr(smartqueue, "_post", fake_post)

    donor_obj = donor()
    hospital_row = hospital()
    visit = donor_obj.call(
        "post", f"/api/donor/hospitals/{hospital_row.hospital_id}/visits"
    ).get_json()["visit"]

    response = hospital_row.call(
        "post",
        f"/api/hospital/visits/{visit['id']}/schedule",
        json={"scheduled_at": "2026-06-03T10:00:00+00:00", "place": "Blood bank"},
    )
    assert response.status_code == 200, response.get_data(as_text=True)
    assert response.get_json()["visit"]["queue_token"] == "T-0042"
    token_calls = [call for call in calls if call[0] == "/api/integration/tokens"]
    assert token_calls, calls
    assert token_calls[0][1]["external_ref"] == visit["id"]
    assert "Blood donation visit" in token_calls[0][1]["purpose"]

    response = hospital_row.call("post", f"/api/hospital/visits/{visit['id']}/complete")
    assert response.status_code == 200, response.get_data(as_text=True)
    assert calls[-1] == (
        f"/api/integration/tokens/{visit['id']}/status",
        {"status": "completed"},
    )

    donor_visits = donor_obj.call("get", "/api/donor/visits").get_json()["visits"]
    assert donor_visits[0]["queue_token"] == "T-0042"


def test_cancelled_visit_skips_the_smartqueue_token(hospital, donor, app, monkeypatch):
    from app.integrations import smartqueue

    calls = []

    def fake_post(path, payload):
        calls.append((path, payload))
        return {"token": {"token_number": "T-0043"}}

    monkeypatch.setitem(app.config, "SMARTQUEUE_URL", "http://smartqueue.test")
    monkeypatch.setattr(smartqueue, "_post", fake_post)

    donor_obj = donor()
    hospital_row = hospital()
    visit = donor_obj.call(
        "post", f"/api/donor/hospitals/{hospital_row.hospital_id}/visits"
    ).get_json()["visit"]
    hospital_row.call(
        "post",
        f"/api/hospital/visits/{visit['id']}/schedule",
        json={"scheduled_at": "2026-06-03T10:00:00+00:00", "place": "Blood bank"},
    )
    hospital_row.call("post", f"/api/hospital/visits/{visit['id']}/cancel")
    assert calls[-1] == (
        f"/api/integration/tokens/{visit['id']}/status",
        {"status": "skipped"},
    )


def test_donor_books_an_appointment_at_a_chosen_time(hospital, donor):
    donor_obj = donor()
    hospital_row = hospital()

    response = donor_obj.call(
        "post",
        f"/api/donor/hospitals/{hospital_row.hospital_id}/visits",
        json={
            "scheduled_at": "2026-06-05T11:15:00+05:30",
            "notes": "Need wheelchair access",
        },
    )
    assert response.status_code == 201, response.get_data(as_text=True)
    visit = response.get_json()["visit"]
    assert visit["status"] == "SCHEDULED"
    assert visit["scheduled_at"].startswith("2026-06-05T11:15")
    assert visit["place"]
    assert visit["notes"] == "Need wheelchair access"

    bodies = [
        row["body"]
        for row in donor_obj.call("get", "/api/notifications").get_json()["notifications"]
    ]
    assert any("05 Jun 2026, 11:15 AM" in body for body in bodies)


def test_donor_booking_rejects_past_and_bad_times(hospital, donor):
    donor_obj = donor()
    hospital_row = hospital()
    url = f"/api/donor/hospitals/{hospital_row.hospital_id}/visits"

    past = donor_obj.call("post", url, json={"scheduled_at": "2026-05-31T10:00:00+05:30"})
    assert past.status_code == 400

    bad = donor_obj.call("post", url, json={"scheduled_at": "not-a-date"})
    assert bad.status_code == 400

    ok = donor_obj.call("post", url, json={"scheduled_at": "2026-06-05T10:00:00+05:30"})
    assert ok.status_code == 201, ok.get_data(as_text=True)


def test_donor_cancel_closes_the_smartqueue_token(hospital, donor, app, monkeypatch):
    from app.integrations import smartqueue

    calls = []

    def fake_post(path, payload):
        calls.append((path, payload))
        return {"token": {"token_number": "T-0044"}}

    monkeypatch.setitem(app.config, "SMARTQUEUE_URL", "http://smartqueue.test")
    monkeypatch.setattr(smartqueue, "_post", fake_post)

    donor_obj = donor()
    hospital_row = hospital()
    visit = donor_obj.call(
        "post",
        f"/api/donor/hospitals/{hospital_row.hospital_id}/visits",
        json={"scheduled_at": "2026-06-05T10:00:00+05:30"},
    ).get_json()["visit"]
    assert visit["queue_token"] == "T-0044"

    response = donor_obj.call("post", f"/api/donor/visits/{visit['id']}/cancel")
    assert response.status_code == 200, response.get_data(as_text=True)
    assert calls[-1] == (
        f"/api/integration/tokens/{visit['id']}/status",
        {"status": "skipped"},
    )


def test_visit_still_works_when_smartqueue_is_down(hospital, donor, app, monkeypatch):
    from app.integrations import smartqueue

    def down(path, payload):
        return None

    monkeypatch.setitem(app.config, "SMARTQUEUE_URL", "http://smartqueue.test")
    monkeypatch.setattr(smartqueue, "_post", down)

    donor_obj = donor()
    hospital_row = hospital()
    visit = donor_obj.call(
        "post", f"/api/donor/hospitals/{hospital_row.hospital_id}/visits"
    ).get_json()["visit"]
    response = hospital_row.call(
        "post",
        f"/api/hospital/visits/{visit['id']}/schedule",
        json={"scheduled_at": "2026-06-03T10:00:00+00:00", "place": "Blood bank"},
    )
    assert response.status_code == 200, response.get_data(as_text=True)
    assert response.get_json()["visit"]["queue_token"] is None
