"""Live queue status endpoints for donor and hospital visit cards."""

from uuid import UUID


def _book_visit(donor_obj, hospital_row):
    response = donor_obj.call(
        "post", f"/api/donor/hospitals/{hospital_row.hospital_id}/visits"
    )
    assert response.status_code == 201, response.get_data(as_text=True)
    return response.get_json()["visit"]


def test_queue_status_returns_token_state_for_donor_and_hospital(
    app, hospital, donor, monkeypatch
):
    from app.extensions import db
    from app.integrations import smartqueue
    from app.models import DonationVisit

    donor_obj = donor()
    hospital_row = hospital()
    other = hospital(email="other@example.com", name="Other Hospital")
    visit = _book_visit(donor_obj, hospital_row)

    with app.app_context():
        row = db.session.get(DonationVisit, UUID(visit["id"]))
        row.queue_token = "T-0472"
        db.session.commit()

    monkeypatch.setattr(
        smartqueue,
        "get_visit_token",
        lambda visit: {
            "token_number": visit.queue_token,
            "status": "ACTIVE",
            "queue_position": 3,
        },
    )

    donor_response = donor_obj.call("get", f"/api/donor/visits/{visit['id']}/queue")
    assert donor_response.status_code == 200, donor_response.get_data(as_text=True)
    assert donor_response.get_json()["queue"] == {
        "token_number": "T-0472",
        "status": "ACTIVE",
        "queue_position": 3,
    }

    hospital_response = hospital_row.call(
        "get", f"/api/hospital/visits/{visit['id']}/queue"
    )
    assert hospital_response.status_code == 200, hospital_response.get_data(as_text=True)
    assert hospital_response.get_json()["queue"]["queue_position"] == 3

    other_response = other.call("get", f"/api/hospital/visits/{visit['id']}/queue")
    assert other_response.status_code == 404


def test_queue_status_returns_null_when_smartqueue_is_unavailable(
    app, hospital, donor, monkeypatch
):
    from app.extensions import db
    from app.integrations import smartqueue
    from app.models import DonationVisit

    donor_obj = donor()
    hospital_row = hospital()
    visit = _book_visit(donor_obj, hospital_row)

    with app.app_context():
        row = db.session.get(DonationVisit, UUID(visit["id"]))
        row.queue_token = "T-0472"
        db.session.commit()

    monkeypatch.setattr(smartqueue, "get_visit_token", lambda visit: None)
    response = donor_obj.call("get", f"/api/donor/visits/{visit['id']}/queue")
    assert response.status_code == 200
    assert response.get_json()["queue"] is None
