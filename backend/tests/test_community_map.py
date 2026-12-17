"""Community overview, geographic map, filters and privacy checks."""

from datetime import timedelta

from app.extensions import db
from app.models import AwarenessCampaign, BloodRequest, DonationCamp
from app.models.enums import CampaignStatus
from tests.conftest import FIXED_NOW


def test_map_returns_approved_hospitals_and_active_requests_without_private_fields(
    app, api, hospital, make_request
):
    row = hospital(
        blood_bank_floor="Second floor",
        blood_bank_room="Room 24",
        blood_bank_bed="Bed 4",
        donation_days="Monday to Saturday",
        donation_open_time="09:00",
        donation_close_time="17:00",
    )
    request_id = make_request(row, blood_group="O+", component="WHOLE_BLOOD", urgency="URGENT")

    response = api("get", "/api/community/request-map")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["privacy_note"]
    assert "not medical compatibility" in payload["privacy_note"]
    assert len(payload["hospitals"]) == 1
    hospital_row = payload["hospitals"][0]
    assert hospital_row["blood_bank_bed"] == "Bed 4"
    assert hospital_row["donation_open_time"] == "09:00"
    assert hospital_row["latitude"] is not None

    assert len(payload["requests"]) == 1
    request_row = payload["requests"][0]
    assert request_row["id"] == request_id
    assert request_row["blood_group"] == "O+"
    assert "patient_reference" not in request_row
    assert "requisition_stored_name" not in request_row
    assert "donor" not in request_row
    assert request_row["hospital"]["name"] == "City General Hospital"


def test_map_filters_by_blood_group_component_and_urgency(app, api, hospital, make_request):
    row = hospital()
    make_request(row, blood_group="O+", component="WHOLE_BLOOD", urgency="URGENT")
    make_request(row, blood_group="A-", component="PLASMA", urgency="CRITICAL")

    response = api("get", "/api/community/request-map?blood_group=A-")
    assert response.status_code == 200
    assert len(response.get_json()["requests"]) == 1
    assert response.get_json()["requests"][0]["blood_group"] == "A-"

    response = api("get", "/api/community/request-map?component=PLASMA&urgency=CRITICAL")
    assert len(response.get_json()["requests"]) == 1

    response = api("get", "/api/community/request-map?blood_group=AB+")
    assert response.get_json()["requests"] == []


def test_public_request_hides_private_fields_and_closed_request_is_not_found(
    app, api, hospital, make_request
):
    row = hospital()
    request_id = make_request(row, patient_reference="PRIVATE-999")

    response = api("get", f"/api/community/requests/{request_id}")
    assert response.status_code == 200
    payload = response.get_json()["request"]
    assert payload["blood_group"] == "O+"
    assert payload["hospital"]["name"] == "City General Hospital"
    assert "patient_reference" not in payload
    assert "PRIVATE-999" not in str(payload)
    assert "requisition" not in str(payload).lower()

    with app.app_context():
        request = db.session.get(BloodRequest, request_id)
        request.status = "CANCELLED"
        db.session.commit()

    closed = api("get", f"/api/community/requests/{request_id}")
    assert closed.status_code == 404


def test_community_overview_returns_only_aggregate_counts(app, api, hospital, make_request):
    approved = hospital()
    hospital(email="pending@example.com", approved=False)
    make_request(approved, start_round=False)

    with app.app_context():
        db.session.add(
            DonationCamp(
                title="Upcoming camp",
                venue="Community hall",
                starts_at=FIXED_NOW + timedelta(days=1),
                ends_at=FIXED_NOW + timedelta(days=1, hours=2),
            )
        )
        db.session.add(
            DonationCamp(
                title="Past camp",
                venue="Community hall",
                starts_at=FIXED_NOW - timedelta(days=2),
                ends_at=FIXED_NOW - timedelta(days=1),
            )
        )
        db.session.add(
            AwarenessCampaign(
                title="Published campaign",
                body="General awareness information.",
                status=CampaignStatus.PUBLISHED,
            )
        )
        db.session.add(
            AwarenessCampaign(
                title="Draft campaign",
                body="General awareness information.",
                status=CampaignStatus.DRAFT,
            )
        )
        db.session.commit()

    response = api("get", "/api/community/overview")
    assert response.status_code == 200
    payload = response.get_json()
    assert set(payload) == {
        "verified_hospitals",
        "active_requests",
        "upcoming_camps",
        "published_campaigns",
        "note",
    }
    assert payload["verified_hospitals"] == 1
    assert payload["active_requests"] == 1
    assert payload["upcoming_camps"] == 1
    assert payload["published_campaigns"] == 1
    assert payload["note"]


def test_community_hospitals_lists_only_approved_public_details(api, hospital):
    hospital()
    hospital(email="pending@example.com", approved=False)

    response = api("get", "/api/community/hospitals")
    assert response.status_code == 200
    rows = response.get_json()["hospitals"]
    assert len(rows) == 1
    row = rows[0]
    assert row["name"] == "City General Hospital"
    assert "blood_bank_floor" in row
    assert "donation_open_time" in row
    assert "donor" not in row
    assert "patient" not in row


def test_donor_hospital_list_is_sorted_by_distance_and_shows_donation_timing(
    app, api, donor, hospital
):
    donor_row = donor("near@example.com", latitude=12.9611, longitude=77.5940)
    hospital(
        email="hospital1@example.com",
        latitude=12.9611,
        longitude=77.5940,
        blood_bank_floor="Second floor",
        blood_bank_room="Room 24",
        blood_bank_bed="Bed 4",
        donation_days="Monday to Saturday",
        donation_open_time="09:00",
        donation_close_time="17:00",
    )
    hospital(
        email="hospital2@example.com",
        latitude=13.5,
        longitude=78.5,
    )

    response = donor_row.call("get", "/api/donor/hospitals")
    assert response.status_code == 200
    hospitals = response.get_json()["hospitals"]
    assert len(hospitals) == 2
    assert hospitals[0]["blood_bank_bed"] == "Bed 4"
    assert hospitals[0]["donation_open_time"] == "09:00"
    assert hospitals[0]["is_nearby"] is True
    assert hospitals[0]["distance_km"] <= hospitals[1]["distance_km"]
