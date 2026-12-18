"""Service API for SmartQueue: donor registration and visits without a login."""

KEY = {"X-API-Key": "test-integration-key"}


def donor_body(**overrides):
    body = {
        "external_ref": "7",
        "full_name": "Asha Rao",
        "phone": "9876543210",
        "blood_group": "O+",
        "date_of_birth": "1995-05-05",
        "latitude": 12.97,
        "longitude": 77.59,
        "location_label": "Indiranagar, Bengaluru",
        "consent": True,
    }
    body.update(overrides)
    return body


def test_api_needs_the_key(app, api):
    response = api("get", "/api/integration/donors/7")
    assert response.status_code == 401
    response = api("get", "/api/integration/donors/7", headers={"X-API-Key": "wrong"})
    assert response.status_code == 401


def test_register_donor_then_read_update_and_reuse(app, api):
    first = api("post", "/api/integration/donors", json=donor_body(), headers=KEY)
    assert first.status_code == 200, first.get_data(as_text=True)
    donor = first.get_json()["donor"]
    assert donor["full_name"] == "Asha Rao"
    assert donor["consent_status"] == "GRANTED"

    again = api(
        "post",
        "/api/integration/donors",
        json=donor_body(full_name="Asha R."),
        headers=KEY,
    )
    assert again.status_code == 200
    assert again.get_json()["donor"]["full_name"] == "Asha R."

    read = api("get", "/api/integration/donors/7", headers=KEY)
    assert read.status_code == 200
    assert read.get_json()["donor"]["full_name"] == "Asha R."

    from app.extensions import db
    from app.models import User

    with app.app_context():
        users = db.session.scalars(db.select(User).where(User.email.like("smartqueue-%"))).all()
        assert len(users) == 1
        assert users[0].email == "smartqueue-7@smartqueue.donor.bloodconnect.local"


def test_unknown_donor_is_not_registered(app, api):
    response = api("get", "/api/integration/donors/999", headers=KEY)
    assert response.status_code == 404
    assert response.get_json()["code"] == "not_registered"


def test_validation_errors_reach_the_caller(app, api):
    response = api(
        "post", "/api/integration/donors", json=donor_body(blood_group="ZZ"), headers=KEY
    )
    assert response.status_code == 400
    assert "error" in response.get_json() or "message" in response.get_json()


def test_visits_round_trip_and_cancel(app, api, hospital):
    hospital_row = hospital()
    api("post", "/api/integration/donors", json=donor_body(), headers=KEY)

    hospitals = api("get", "/api/integration/donors/7/hospitals", headers=KEY)
    assert hospitals.status_code == 200
    assert [row["name"] for row in hospitals.get_json()["hospitals"]] == [
        "City General Hospital"
    ]

    created = api(
        "post",
        "/api/integration/donors/7/visits",
        json={"hospital_id": str(hospital_row.hospital_id)},
        headers=KEY,
    )
    assert created.status_code == 201, created.get_data(as_text=True)
    visit = created.get_json()["visit"]
    assert visit["status"] == "SCHEDULED"
    assert visit["scheduled_at"]

    duplicate = api(
        "post",
        "/api/integration/donors/7/visits",
        json={"hospital_id": str(hospital_row.hospital_id)},
        headers=KEY,
    )
    assert duplicate.status_code == 409

    listed = api("get", "/api/integration/donors/7/visits", headers=KEY).get_json()
    assert len(listed["visits"]) == 1

    cancelled = api(
        "post", f"/api/integration/donors/7/visits/{visit['id']}/cancel", headers=KEY
    )
    assert cancelled.status_code == 200
    assert cancelled.get_json()["visit"]["status"] == "CANCELLED"


def test_integration_visit_accepts_a_chosen_time(app, api, hospital):
    hospital_row = hospital()
    api("post", "/api/integration/donors", json=donor_body(), headers=KEY)

    created = api(
        "post",
        "/api/integration/donors/7/visits",
        json={
            "hospital_id": str(hospital_row.hospital_id),
            "scheduled_at": "2026-06-05T10:00:00+05:30",
        },
        headers=KEY,
    )
    assert created.status_code == 201, created.get_data(as_text=True)
    visit = created.get_json()["visit"]
    assert visit["status"] == "SCHEDULED"
    assert visit["scheduled_at"].startswith("2026-06-05T10:00")
