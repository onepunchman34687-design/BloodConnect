"""Donor profile, consent and account rules."""

import sqlalchemy as sa

from app.extensions import db
from app.models import ConsentRecord, DonorProfile, Role, User

FULL_PROFILE = {
    "full_name": "Asha Rao",
    "phone": "9876543210",
    "blood_group": "O+",
    "date_of_birth": "1995-05-05",
    "latitude": 12.9716,
    "longitude": 77.5946,
    "location_label": "Indiranagar, Bengaluru",
}


def test_profile_rejects_bad_mobile(login_client):
    call = login_client("bad-mobile@example.com", Role.DONOR)
    response = call("put", "/api/donor/profile", json={**FULL_PROFILE, "phone": "12345"})
    assert response.status_code == 400
    assert "phone" in response.get_json()["fields"]


def test_profile_rounds_location(donor, app):
    donor_obj = donor()
    with app.app_context():
        profile = db.session.get(DonorProfile, donor_obj.profile_id)
    assert profile.location_label == "Indiranagar, Bengaluru"
    # Rounded to about 1 km, so the exact home cannot be recovered.
    assert abs(float(profile.latitude) - 12.9716) < 0.02
    assert abs(float(profile.longitude) - 77.5946) < 0.02


def test_consent_requires_complete_profile(login_client):
    call = login_client("empty@example.com", Role.DONOR)
    response = call("post", "/api/donor/consent", json={"accepted": True})
    assert response.status_code == 409
    assert response.get_json()["code"] == "profile_incomplete"


def test_consent_must_be_ticked(login_client):
    call = login_client("no-consent@example.com", Role.DONOR)
    call("put", "/api/donor/profile", json=FULL_PROFILE)
    response = call("post", "/api/donor/consent", json={"accepted": False})
    assert response.status_code == 400


def test_full_donor_signup_records_consent(donor, app):
    donor_obj = donor()
    response = donor_obj.call("get", "/api/donor/profile")
    body = response.get_json()
    assert body["profile"]["consent_status"] == "GRANTED"
    assert body["profile"]["alerts_enabled"] is True
    assert body["profile"]["is_available"] is True
    assert body["consent"]["status"] == "GRANTED"
    assert body["consent"]["missing_fields"] == []

    with app.app_context():
        stored = db.session.scalar(
            sa.select(sa.func.count())
            .select_from(ConsentRecord)
            .where(ConsentRecord.donor_id == donor_obj.profile_id)
        )
        assert stored == 1


def test_alerts_need_consent(login_client):
    call = login_client("alerts@example.com", Role.DONOR)
    call("put", "/api/donor/profile", json=FULL_PROFILE)
    response = call("patch", "/api/donor/alerts", json={"alerts_enabled": True})
    assert response.status_code == 409
    assert response.get_json()["code"] == "consent_required"


def test_withdraw_consent_stops_matching(donor):
    donor_obj = donor()
    response = donor_obj.call("post", "/api/donor/consent/withdraw")
    assert response.status_code == 200
    profile = response.get_json()["profile"]
    assert profile["consent_status"] == "WITHDRAWN"
    assert profile["alerts_enabled"] is False
    assert profile["is_available"] is False


def test_future_donation_date_is_rejected(donor):
    donor_obj = donor()
    response = donor_obj.call(
        "put", "/api/donor/donation-history", json={"last_donation_date": "2030-01-01"}
    )
    assert response.status_code == 400


def test_delete_account_anonymises_and_signs_out(donor, app):
    donor_obj = donor()
    response = donor_obj.call("delete", "/api/donor/account", json={"password": "wrong"})
    assert response.status_code == 401

    from tests.conftest import STRONG_PASSWORD

    response = donor_obj.call("delete", "/api/donor/account", json={"password": STRONG_PASSWORD})
    assert response.status_code == 200

    with app.app_context():
        profile = db.session.get(DonorProfile, donor_obj.profile_id)
        assert profile.full_name == "Deleted donor"
        assert profile.phone is None
        assert profile.latitude is None
        user = db.session.get(User, donor_obj.user_id)
        assert user.email.startswith("deleted-")

    assert donor_obj.call("get", "/api/donor/profile").status_code == 401
