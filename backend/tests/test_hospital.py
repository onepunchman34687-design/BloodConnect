"""Hospital verification gating and request creation."""

from io import BytesIO

import sqlalchemy as sa

from app.extensions import db
from app.models import BloodRequest, Hospital, Role
from tests.conftest import HOSPITAL_DETAILS


def test_unapproved_hospital_cannot_create_request(hospital):
    pending = hospital(email="pending@example.com", approved=False)
    response = pending.call(
        "post",
        "/api/hospital/requests",
        data={
            "patient_reference": "P-100",
            "blood_group": "O+",
            "component": "WHOLE_BLOOD",
            "urgency": "URGENT",
            "units_required": "2",
            "acceptance_target": "1",
            "required_by": "2026-06-01T15:00:00+00:00",
            "requisition": (BytesIO(b"%PDF-1.4"), "req.pdf"),
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 403
    assert response.get_json()["code"] == "hospital_not_approved"


def test_submit_without_licence_is_refused(login_client, admin):
    call = login_client("nolicence@example.com", Role.HOSPITAL)
    call("put", "/api/hospital/profile", json=HOSPITAL_DETAILS)
    response = call("post", "/api/hospital/submit-verification")
    assert response.status_code == 409
    assert response.get_json()["code"] == "licence_required"


def test_admin_approval_unlocks_requests(hospital, make_request):
    hospital_row = hospital()
    request_id = make_request(hospital_row, target=2)
    assert request_id


def test_approval_requires_a_submitted_hospital(login_client, admin):
    """A hospital with no licence cannot be approved by an admin either."""
    call = login_client("emptyhosp@example.com", Role.HOSPITAL)
    call("put", "/api/hospital/profile", json=HOSPITAL_DETAILS)
    response = call("get", "/api/hospital/profile")
    hospital_id = response.get_json()["hospital"]["id"]

    response = admin("post", f"/api/admin/hospitals/{hospital_id}/approve")
    assert response.status_code == 409
    assert response.get_json()["code"] == "licence_required"


def test_request_needs_a_requisition_slip(hospital, app):
    hospital_row = hospital()
    response = hospital_row.call(
        "post",
        "/api/hospital/requests",
        data={
            "patient_reference": "P-200",
            "blood_group": "O+",
            "component": "WHOLE_BLOOD",
            "urgency": "URGENT",
            "units_required": "2",
            "acceptance_target": "1",
            "required_by": "2026-06-01T15:00:00+00:00",
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "requisition_required"


def test_duplicate_patient_reference_is_refused(hospital, make_request):
    hospital_row = hospital()
    make_request(hospital_row, patient_reference="P-300", start_round=False)

    response = hospital_row.call(
        "post",
        "/api/hospital/requests",
        data={
            "patient_reference": "P-300",
            "blood_group": "O+",
            "component": "WHOLE_BLOOD",
            "urgency": "URGENT",
            "units_required": "2",
            "acceptance_target": "1",
            "required_by": "2026-06-01T15:00:00+00:00",
            "requisition": (BytesIO(b"%PDF-1.4"), "req.pdf"),
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 409
    assert response.get_json()["code"] == "duplicate_request"


def test_hospital_cannot_read_another_hospitals_request(hospital, make_request):
    first = hospital(email="one@example.com")
    second = hospital(email="two@example.com", name="Second Hospital")
    request_id = make_request(first)
    response = second.call("get", f"/api/hospital/requests/{request_id}")
    assert response.status_code == 404


def test_patient_list_shows_blood_group_and_donor_availability(
    hospital, donor, make_request
):
    donor(blood_group="O+", last_donation="2025-01-01")
    hospital_row = hospital()
    make_request(hospital_row, blood_group="O+", target=1, start_round=False)
    make_request(hospital_row, blood_group="O-", target=1, start_round=False)

    rows = hospital_row.call("get", "/api/hospital/requests").get_json()["requests"]
    by_group = {row["blood_group"]: row for row in rows}

    assert by_group["O+"]["patient_reference"]
    assert by_group["O+"]["availability"] == {
        "status": "AVAILABLE",
        "donors_available": 1,
        "radius_km": 5,
    }
    assert by_group["O-"]["availability"]["status"] == "NONE"
    assert by_group["O-"]["availability"]["donors_available"] == 0


def test_target_locks_after_matching_starts(hospital, make_request, poll):
    hospital_row = hospital()
    request_id = make_request(hospital_row, target=2)
    poll()
    response = hospital_row.call(
        "post", f"/api/hospital/requests/{request_id}/target", json={"acceptance_target": 3}
    )
    assert response.status_code == 409
    assert response.get_json()["code"] == "target_locked"


def test_finished_request_has_no_availability(hospital, make_request):
    hospital_row = hospital()
    request_id = make_request(hospital_row, start_round=False)
    hospital_row.call(
        "post", f"/api/hospital/requests/{request_id}/cancel", json={"reason": "test done"}
    )

    row = hospital_row.call("get", "/api/hospital/requests").get_json()["requests"][0]
    assert row["status"] == "CANCELLED"
    assert row["availability"] is None


def test_request_detail_has_availability(hospital, donor, make_request):
    donor(last_donation="2025-01-01")
    hospital_row = hospital()
    request_id = make_request(hospital_row, start_round=False)

    payload = hospital_row.call("get", f"/api/hospital/requests/{request_id}").get_json()
    assert payload["request"]["availability"]["status"] == "AVAILABLE"
    assert payload["request"]["availability"]["donors_available"] == 1


def test_no_donor_found_request_has_no_availability(hospital, donor, make_request, app):
    from uuid import UUID

    from app.extensions import db
    from app.models import BloodRequest
    from app.models.enums import RequestStatus

    donor(last_donation="2025-01-01")
    hospital_row = hospital()
    request_id = make_request(hospital_row, start_round=False)
    with app.app_context():
        row = db.session.get(BloodRequest, UUID(request_id))
        row.status = RequestStatus.NO_DONOR_FOUND
        db.session.commit()

    listed = hospital_row.call("get", "/api/hospital/requests").get_json()["requests"][0]
    assert listed["availability"] is None

    detail = hospital_row.call("get", f"/api/hospital/requests/{request_id}").get_json()
    assert detail["request"]["availability"] is None
