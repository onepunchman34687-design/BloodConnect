"""The matching engine: software filters only, never a medical decision."""

from datetime import date

import sqlalchemy as sa

from app.extensions import db
from app.matching import rules
from app.matching.engine import select_donors
from app.models import BloodRequest, DonorMatch, MobilisationRound
from tests.conftest import FIXED_NOW


def _donors_for(app, request_id, radius_km=5, limit=10):
    with app.app_context():
        request = db.session.get(BloodRequest, request_id)
        return [(str(profile.id), distance) for profile, distance in
                select_donors(request, radius_km, limit, now=FIXED_NOW)]


def test_production_rules_are_empty_and_labelled(app):
    app.config["MATCHING_MODE"] = "disabled"
    with app.app_context():
        state = rules.describe()
    assert state["rules_active"] is False
    assert state["review_status"].startswith("PENDING REVIEW BY A QUALIFIED BLOOD-BANK")
    assert state["mode"] == "disabled"


def test_no_donor_is_selected_without_reviewed_rules(hospital, donor, make_request, app):
    hospital_row = hospital()
    donor()
    request_id = make_request(hospital_row)
    app.config["MATCHING_MODE"] = "disabled"
    assert _donors_for(app, request_id) == []


def test_demo_rules_select_same_group_nearby(hospital, donor, make_request, app):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)

    selected = _donors_for(app, request_id, radius_km=5)
    assert [donor_id for donor_id, _ in selected] == [donor_obj.profile_id]
    assert selected[0][1] < 5


def test_far_donor_is_not_selected(hospital, donor, make_request, app):
    hospital_row = hospital()
    donor(latitude=13.35, longitude=77.60, last_donation="2025-01-01")  # about 42 km away
    request_id = make_request(hospital_row)
    assert _donors_for(app, request_id, radius_km=5) == []
    assert _donors_for(app, request_id, radius_km=20) == []


def test_other_blood_group_is_not_selected(hospital, donor, make_request, app):
    hospital_row = hospital()
    donor(blood_group="A+", last_donation="2025-01-01")
    request_id = make_request(hospital_row)  # O+ request
    assert _donors_for(app, request_id) == []


def test_unavailable_or_paused_donor_is_not_selected(hospital, donor, make_request, app):
    hospital_row = hospital()
    donor(email="paused@example.com", alerts=False)
    request_id = make_request(hospital_row)
    assert _donors_for(app, request_id) == []


def test_recent_donor_is_not_selected(hospital, donor, make_request, app):
    hospital_row = hospital()
    donor(last_donation="2026-05-01")  # 31 days ago, inside the 120-day gap
    request_id = make_request(hospital_row)
    assert _donors_for(app, request_id) == []


def test_unknown_donation_history_is_excluded(hospital, donor, make_request, app):
    hospital_row = hospital()
    donor()  # no donation history recorded at all
    request_id = make_request(hospital_row)
    assert _donors_for(app, request_id) == []


def test_history_after_the_interval_is_selected(hospital, donor, make_request, app):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)
    selected = _donors_for(app, request_id)
    assert [donor_id for donor_id, _ in selected] == [donor_obj.profile_id]


def test_young_donor_is_not_selected(hospital, donor, make_request, app):
    """A donor who is 17 on the application clock is filtered out."""
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    with app.app_context():
        from app.models import DonorProfile

        db.session.execute(
            sa.update(DonorProfile)
            .where(DonorProfile.id == donor_obj.profile_id)
            .values(date_of_birth=date(2008, 7, 1))
        )
        db.session.commit()
    request_id = make_request(hospital_row)
    assert _donors_for(app, request_id) == []


def test_donor_already_alerted_is_skipped(hospital, donor, make_request, app):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)

    with app.app_context():
        request = db.session.get(BloodRequest, request_id)
        round_row = db.session.get(MobilisationRound, request.current_round_id)
        db.session.add(
            DonorMatch(
                request_id=request.id,
                round_id=round_row.id,
                donor_id=donor_obj.profile_id,
                distance_km=1.0,
            )
        )
        db.session.commit()

    assert _donors_for(app, request_id) == []


def test_alert_limit_per_seven_days(hospital, donor, make_request, poll, app):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)

    # Two earlier alerts in the last seven days use up the limit.
    other_ids = [
        make_request(hospital_row, patient_reference=f"OLD-{number}")
        for number in (1, 2)
    ]
    with app.app_context():
        for other_id in other_ids:
            other = db.session.get(BloodRequest, other_id)
            db.session.add(
                DonorMatch(
                    request_id=other.id,
                    round_id=other.current_round_id,
                    donor_id=donor_obj.profile_id,
                    distance_km=2.0,
                )
            )
        db.session.commit()

    assert _donors_for(app, request_id) == []
