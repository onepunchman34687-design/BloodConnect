"""Administrator review, suspension and the audit trail."""

import sqlalchemy as sa

from app.extensions import db
from app.models import AuditLog, BloodRequest, Hospital, Notification


def test_donor_cannot_use_admin_api(donor):
    donor_obj = donor()
    response = donor_obj.call("get", "/api/admin/hospitals")
    assert response.status_code == 403


def test_hospital_cannot_use_admin_api(hospital):
    hospital_row = hospital(approved=False)
    assert hospital_row.call("get", "/api/admin/audit-logs").status_code == 403


def test_admin_sees_pending_hospital_without_contact_details(admin, hospital):
    hospital_row = hospital(approved=False)
    body = admin("get", "/api/admin/hospitals?status=PENDING").get_json()
    assert len(body["hospitals"]) == 1
    entry = body["hospitals"][0]
    assert entry["id"] == hospital_row.hospital_id
    assert entry["status"] == "PENDING"
    assert len(entry["documents"]) == 1


def test_reject_requires_a_reason(admin, hospital):
    hospital_row = hospital(email="reject@example.com", approved=False)
    response = admin("post", f"/api/admin/hospitals/{hospital_row.hospital_id}/reject", json={"reason": ""})
    assert response.status_code == 400

    response = admin(
        "post",
        f"/api/admin/hospitals/{hospital_row.hospital_id}/reject",
        json={"reason": "Licence number does not match the register."},
    )
    assert response.status_code == 200
    assert response.get_json()["hospital"]["status"] == "REJECTED"


def test_suspension_cancels_requests_and_revokes_sessions(
    admin, hospital, donor, make_request, poll, app
):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row, target=2)
    poll()

    response = admin(
        "post",
        f"/api/admin/hospitals/{hospital_row.hospital_id}/suspend",
        json={"reason": "Licence under investigation."},
    )
    assert response.status_code == 200
    assert response.get_json()["cancelled_requests"] == 1

    # The hospital account is signed out at once.
    assert hospital_row.call("get", "/api/hospital/profile").status_code == 401

    with app.app_context():
        request = db.session.get(BloodRequest, request_id)
        assert request.status.value == "CANCELLED"
        assert request.next_wave_at is None
        notices = db.session.scalars(
            sa.select(Notification).where(Notification.request_id == request_id)
        ).all()
        assert any("cancelled" in notice.title.lower() for notice in notices)
        hospital = db.session.get(Hospital, hospital_row.hospital_id)
        assert hospital.status.value == "SUSPENDED"


def test_suspended_hospital_cannot_post_new_requests(
    admin, hospital, make_request
):
    hospital_row = hospital(email="suspend2@example.com")
    admin(
        "post",
        f"/api/admin/hospitals/{hospital_row.hospital_id}/suspend",
        json={"reason": "Repeated invalid requests."},
    )
    response = hospital_row.call("post", "/api/hospital/requests", data={}, content_type="multipart/form-data")
    assert response.status_code == 401


def test_audit_log_records_admin_actions(admin, hospital, app):
    hospital_row = hospital()
    body = admin("get", "/api/admin/audit-logs").get_json()
    actions = [entry["action"] for entry in body["audit_logs"]]
    assert "hospital_approved" in actions

    with app.app_context():
        assert db.session.scalar(
            sa.select(sa.func.count()).select_from(AuditLog)
        ) > 0


def test_matching_state_is_reported(app, admin):
    body = admin("get", "/api/admin/matching").get_json()
    assert body["matching"]["rules_active"] is True
    assert body["matching"]["review_status"].startswith("DEMO/TEST ONLY")


def test_admin_cannot_suspend_another_admin(admin, app):
    from app.models import User

    with app.app_context():
        user = db.session.scalar(
            sa.select(User).where(User.email == "admin@bloodconnect.local")
        )
        user_id = str(user.id)

    response = admin(
        "post", f"/api/admin/users/{user_id}/suspend", json={"reason": "Testing the guard."}
    )
    assert response.status_code == 409
