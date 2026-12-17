"""The scheduler: waves, deadlines, idempotency and the safety gate."""

import sqlalchemy as sa

from app.extensions import db
from app.models import (
    BloodRequest,
    DonorMatch,
    MobilisationRound,
    DonorResponse,
    Notification,
    NotificationDelivery,
)
from tests.conftest import FIXED_NOW


def _request(app, request_id):
    with app.app_context():
        return db.session.get(BloodRequest, request_id)


def _deliveries(app, request_id):
    with app.app_context():
        return db.session.scalars(
            sa.select(NotificationDelivery).where(NotificationDelivery.request_id == request_id)
        ).all()


def test_first_wave_alerts_donor_and_moves_to_alerting(
    hospital, donor, make_request, poll, app
):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)

    result = poll()

    assert any("wave:1" in action for _, action in result["processed"])
    request = _request(app, request_id)
    assert request.status.value == "ALERTING"
    assert request.current_wave_number == 1
    assert request.current_radius_km == 5

    with app.app_context():
        response = db.session.scalar(
            sa.select(DonorResponse).where(DonorResponse.request_id == request_id)
        )
        assert response.state.value == "ALERTED"
        assert str(response.donor_id) == donor_obj.profile_id

    # In-app plus email, because the profile has an email address.
    channels = {delivery.channel.value for delivery in _deliveries(app, request_id)}
    assert channels == {"IN_APP", "EMAIL"}


def test_in_app_notification_is_written_once(hospital, donor, make_request, poll, app):
    from app.notifications.service import dispatch_pending

    hospital_row = hospital()
    donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)
    poll()

    with app.app_context():
        dispatch_pending()
        dispatch_pending()
        count = db.session.scalar(
            sa.select(sa.func.count())
            .select_from(Notification)
            .where(Notification.request_id == request_id)
        )
    assert count == 1


def test_email_without_smtp_fails_without_retrying(hospital, donor, make_request, poll, tick, app):
    hospital_row = hospital()
    donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)
    poll()

    with app.app_context():
        delivery = db.session.scalar(
            sa.select(NotificationDelivery).where(
                NotificationDelivery.request_id == request_id,
                NotificationDelivery.channel == "EMAIL",
            )
        )
        # Missing SMTP configuration is permanent; it must not retry.
        assert delivery.status.value == "FAILED"
        assert delivery.last_error == "email_not_configured"
        assert delivery.attempts == 1

    for _ in range(3):
        tick(minutes=10)
        poll()

    with app.app_context():
        delivery = db.session.scalar(
            sa.select(NotificationDelivery).where(
                NotificationDelivery.request_id == request_id,
                NotificationDelivery.channel == "EMAIL",
            )
        )
        assert delivery.status.value == "FAILED"
        assert delivery.attempts == 1


def test_second_wave_widens_radius_and_skips_alerted_donor(
    hospital, donor, make_request, poll, tick, app
):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)
    poll()

    tick(minutes=31)
    result = poll()

    assert any("wave:2" in action for _, action in result["processed"])
    request = _request(app, request_id)
    assert request.current_radius_km == 10
    assert request.current_wave_number == 2

    with app.app_context():
        assert db.session.scalar(
            sa.select(sa.func.count())
            .select_from(DonorResponse)
            .where(DonorResponse.donor_id == donor_obj.profile_id)
        ) == 1
        assert db.session.scalar(
            sa.select(sa.func.count())
            .select_from(NotificationDelivery)
            .where(NotificationDelivery.request_id == request_id)
        ) == 2  # one in-app and one email, not four


def test_deadline_with_no_acceptance_ends_as_no_donor_found(
    hospital, donor, make_request, poll, tick, app
):
    hospital_row = hospital()
    donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)
    poll()

    tick(minutes=181)  # URGENT round deadline is 180 minutes
    result = poll()

    assert result["processed"] == [(request_id, "no_donor_found")]
    assert _request(app, request_id).status.value == "NO_DONOR_FOUND"


def test_deadline_with_partial_acceptance(hospital, donor, make_request, poll, tick, app):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row, target=2)
    poll()

    response = donor_obj.call("post", f"/api/donor/requests/{request_id}/accept")
    assert response.status_code == 200

    tick(minutes=181)
    poll()

    request = _request(app, request_id)
    assert request.status.value == "PARTIALLY_ACCEPTED"
    assert request.next_wave_at is None


def test_required_by_passed_expires_the_request(hospital, make_request, poll, tick, app):
    hospital_row = hospital()
    request_id = make_request(hospital_row, start_round=False, required_in_hours=2)

    tick(hours=3)
    result = poll()

    assert result["expired"] == 1
    assert _request(app, request_id).status.value == "EXPIRED"


def test_new_round_does_not_alert_the_same_donor_again(
    hospital, donor, make_request, poll, tick, app
):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row, required_in_hours=24)
    poll()

    tick(minutes=181)
    poll()  # NO_DONOR_FOUND

    response = hospital_row.call("post", f"/api/hospital/requests/{request_id}/rounds")
    assert response.status_code == 201
    poll()

    with app.app_context():
        matches = db.session.scalar(
            sa.select(sa.func.count())
            .select_from(DonorMatch)
            .where(DonorMatch.request_id == request_id)
        )
        assert matches == 1
        request = db.session.get(BloodRequest, request_id)
        assert request.current_wave_number == 1  # the new round starts its own count
        assert request.status.value == "ALERTING"


def test_matching_disabled_sends_no_alert_and_tells_the_hospital(
    hospital, donor, make_request, poll, app
):
    hospital_row = hospital()
    donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row)

    app.config["MATCHING_MODE"] = "disabled"
    result = poll()

    assert result["processed"] == [(request_id, "matching_disabled")]
    with app.app_context():
        assert db.session.scalar(
            sa.select(sa.func.count())
            .select_from(NotificationDelivery)
            .where(NotificationDelivery.request_id == request_id)
        ) == 0
        hospital_notice = db.session.scalar(
            sa.select(Notification).where(Notification.request_id == request_id)
        )
        assert "matching is switched off" in hospital_notice.title.lower()


def test_round_closes_at_its_deadline_after_target_reached(
    hospital, donor, make_request, poll, tick, app
):
    hospital_row = hospital()
    donor_obj = donor(last_donation="2025-01-01")
    request_id = make_request(hospital_row, target=1)
    poll()
    accepted = donor_obj.call("post", f"/api/donor/requests/{request_id}/accept")
    assert accepted.status_code == 200, accepted.get_json()

    # The round stays running so a withdrawal can rematch at once.
    with app.app_context():
        request = db.session.get(BloodRequest, request_id)
        round_row = db.session.get(MobilisationRound, request.current_round_id)
        assert round_row.status.value == "RUNNING"

    tick(minutes=181)
    result = poll()
    assert result["rounds_closed"] == 1

    with app.app_context():
        request = db.session.get(BloodRequest, request_id)
        assert request.status.value == "ACCEPTED"
        round_row = db.session.get(MobilisationRound, request.current_round_id)
        assert round_row.status.value == "ENDED"
        assert round_row.end_reason.value == "DEADLINE"
