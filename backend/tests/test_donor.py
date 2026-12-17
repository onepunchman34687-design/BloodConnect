"""Donor profile, consent and account rules."""

import sqlalchemy as sa

from app.extensions import db
from app.models import (
    AuditLog,
    BloodRequest,
    ConsentRecord,
    DonationOutcome,
    DonationRecord,
    DonationVisit,
    DonorProfile,
    DonorResponse,
    Notification,
    NotificationDelivery,
    NotificationSubscription,
    Role,
    User,
    UserStatus,
)
from app.models.enums import (
    Component,
    DeliveryStatus,
    DonationOutcomeType,
    DonationSource,
)
from tests.conftest import FIXED_NOW, STRONG_PASSWORD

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
    donor_obj = donor(last_donation="2025-01-01")
    with app.app_context():
        before_user = db.session.get(User, donor_obj.user_id)
        session_version = before_user.session_version

    response = donor_obj.call("delete", "/api/donor/account", json={"password": "wrong"})
    assert response.status_code == 401

    response = donor_obj.call("delete", "/api/donor/account", json={"password": STRONG_PASSWORD})
    assert response.status_code == 200

    with app.app_context():
        profile = db.session.get(DonorProfile, donor_obj.profile_id)
        assert profile.full_name == "Deleted donor"
        assert profile.phone is None
        assert profile.email is None
        assert profile.blood_group is None
        assert profile.date_of_birth is None
        assert profile.latitude is None
        assert profile.longitude is None
        assert profile.location_label is None
        assert profile.last_donation_date is None
        assert profile.is_available is False
        assert profile.alerts_enabled is False
        assert profile.consent_status.value == "WITHDRAWN"
        assert profile.consent_at is None
        assert profile.consent_version is None

        user = db.session.get(User, donor_obj.user_id)
        assert user.status == UserStatus.DELETED
        assert user.email.startswith("deleted-")
        assert user.password_hash == "!deleted-account"
        assert user.check_password(STRONG_PASSWORD) is False
        assert user.session_version == session_version + 1
        assert user.last_login_at is None

        assert db.session.scalar(
            sa.select(sa.func.count())
            .select_from(ConsentRecord)
            .where(ConsentRecord.donor_id == donor_obj.profile_id)
        ) == 0
        audit = db.session.scalar(
            sa.select(AuditLog).where(AuditLog.action == "donor_account_deleted")
        )
        assert audit is not None
        assert str(audit.actor_user_id) == donor_obj.user_id

    assert donor_obj.call("get", "/api/donor/profile").status_code == 401
    login = donor_obj.call(
        "post",
        "/api/auth/login",
        json={"email": donor_obj.email, "password": STRONG_PASSWORD},
    )
    assert login.status_code == 401


def test_delete_account_scrubs_linked_data_and_stops_open_response(
    hospital, donor, make_request, poll, app
):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row, target=1)
    poll()

    accepted = donor_obj.call("post", f"/api/donor/requests/{request_id}/accept")
    assert accepted.status_code == 200, accepted.get_data(as_text=True)

    subscription = donor_obj.call(
        "post",
        "/api/notifications/push-subscribe",
        json={
            "endpoint": "https://push.example/device",
            "keys": {"p256dh": "x" * 20, "auth": "y" * 10},
        },
    )
    assert subscription.status_code == 200

    record_response = donor_obj.call(
        "post",
        "/api/donor/donation-records",
        json={
            "donated_on": "2025-02-01",
            "component": "WHOLE_BLOOD",
            "hospital_name": "Old hospital",
            "notes": "self-reported note",
        },
    )
    assert record_response.status_code == 201

    visit_response = donor_obj.call(
        "post", f"/api/donor/hospitals/{hospital_row.hospital_id}/visits"
    )
    assert visit_response.status_code == 201, visit_response.get_data(as_text=True)
    visit_id = visit_response.get_json()["visit"]["id"]

    with app.app_context():
        profile = db.session.get(DonorProfile, donor_obj.profile_id)
        visit = db.session.get(DonationVisit, visit_id)
        visit.notes = "private visit note"
        visit.queue_token = "T-0009"
        db.session.add(
            DonationRecord(
                donor_id=profile.id,
                donated_on=FIXED_NOW.date(),
                component=Component.WHOLE_BLOOD,
                hospital_id=hospital_row.hospital_id,
                verified=True,
                source=DonationSource.HOSPITAL,
                notes="verified note",
            )
        )
        db.session.add(
            DonationOutcome(
                request_id=request_id,
                donor_id=profile.id,
                outcome=DonationOutcomeType.ARRIVED,
                notes="outcome note",
            )
        )
        db.session.add(
            Notification(
                user_id=hospital_row.user_id,
                title="New donor",
                body="Asha Rao registered for a visit.",
            )
        )
        # Force one delivery back to pending to prove deletion expires it.
        delivery = db.session.scalar(
            sa.select(NotificationDelivery).where(
                NotificationDelivery.donor_id == profile.id
            )
        )
        delivery.status = DeliveryStatus.PENDING
        delivery.processing_at = None
        db.session.commit()

    response = donor_obj.call(
        "delete", "/api/donor/account", json={"password": STRONG_PASSWORD}
    )
    assert response.status_code == 200, response.get_data(as_text=True)

    with app.app_context():
        profile = db.session.get(DonorProfile, donor_obj.profile_id)
        assert profile.full_name == "Deleted donor"

        assert db.session.scalar(
            sa.select(sa.func.count())
            .select_from(NotificationSubscription)
            .where(NotificationSubscription.donor_id == profile.id)
        ) == 0
        assert db.session.scalar(
            sa.select(sa.func.count())
            .select_from(Notification)
            .where(Notification.user_id == donor_obj.user_id)
        ) == 0
        hospital_notice = db.session.scalar(
            sa.select(Notification).where(
                Notification.user_id == hospital_row.user_id,
                Notification.title == "New donor",
            )
        )
        assert hospital_notice is not None
        assert "Asha Rao" not in hospital_notice.body
        assert "Deleted donor" in hospital_notice.body

        pending = db.session.scalar(
            sa.select(sa.func.count())
            .select_from(NotificationDelivery)
            .where(
                NotificationDelivery.donor_id == profile.id,
                NotificationDelivery.status.in_(
                    [DeliveryStatus.PENDING, DeliveryStatus.PROCESSING]
                ),
            )
        )
        assert pending == 0

        response_row = db.session.scalar(
            sa.select(DonorResponse).where(DonorResponse.donor_id == profile.id)
        )
        assert response_row.state.value == "WITHDRAWN"
        request = db.session.get(BloodRequest, request_id)
        assert request.status.value == "OPEN"

        visit = db.session.get(DonationVisit, visit_id)
        assert visit.status.value == "CANCELLED"
        assert visit.notes is None
        assert visit.queue_token is None

        records = db.session.scalars(
            sa.select(DonationRecord).where(DonationRecord.donor_id == profile.id)
        ).all()
        assert len(records) == 1
        assert records[0].verified is True
        assert records[0].notes is None

        outcome = db.session.scalar(
            sa.select(DonationOutcome).where(DonationOutcome.donor_id == profile.id)
        )
        assert outcome is not None
        assert outcome.notes is None

    assert donor_obj.call("get", "/api/donor/requests").status_code == 401
    contact = hospital_row.call(
        "post", f"/api/hospital/requests/{request_id}/donors/{donor_obj.profile_id}/contact"
    )
    assert contact.status_code == 403
    assert contact.get_json()["code"] == "contact_not_allowed"
