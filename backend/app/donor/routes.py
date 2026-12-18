"""Donor endpoints: profile, consent, availability, history, responses."""

import sqlalchemy as sa
from flask import g, jsonify, request
from flask_wtf.csrf import generate_csrf

from ..common.clock import now as clock_now
from ..common.errors import ApiError
from ..common.geo import haversine_km
from ..common.validation import require_json_body
from ..extensions import db, limiter
from ..models import BloodRequest, DonationVisit, DonorResponse, Hospital
from ..models.enums import (
    OPEN_VISIT_STATUSES,
    HospitalStatus,
    RequestStatus,
    ResponseState,
    VisitStatus,
)
from ..notifications.service import notify_user
from ..requests import service as request_service
from ..requests.transitions import count_slots
from . import donor_bp, service
from . import responses as response_service


@donor_bp.get("/profile")
def get_profile():
    profile = service.get_or_create_profile(g.user)
    return jsonify(profile=profile.to_dict(), consent=service.consent_payload(profile))


@donor_bp.put("/profile")
def update_profile():
    profile = service.get_or_create_profile(g.user)
    updated = service.update_profile(profile, require_json_body())
    return jsonify(
        message="Donor profile saved.", profile=updated.to_dict(), consent=service.consent_payload(updated)
    )


@donor_bp.patch("/availability")
def set_availability():
    body = require_json_body()
    profile = service.get_or_create_profile(g.user)
    updated = service.set_availability(profile, bool(body.get("is_available")))
    return jsonify(message="Availability updated.", profile=updated.to_dict())


@donor_bp.patch("/alerts")
def set_alerts():
    body = require_json_body()
    profile = service.get_or_create_profile(g.user)
    updated = service.set_alerts(profile, bool(body.get("alerts_enabled")))
    return jsonify(message="Alert preference updated.", profile=updated.to_dict())


@donor_bp.put("/donation-history")
def set_donation_history():
    body = require_json_body()
    profile = service.get_or_create_profile(g.user)
    updated = service.set_donation_history(profile, body.get("last_donation_date"))
    return jsonify(message="Donation history updated.", profile=updated.to_dict())


@donor_bp.get("/consent")
def get_consent():
    profile = service.get_or_create_profile(g.user)
    return jsonify(consent=service.consent_payload(profile))


@donor_bp.post("/consent")
def grant_consent():
    body = require_json_body()
    profile = service.get_or_create_profile(g.user)
    if body.get("accepted") is not True:
        raise ApiError("Tick the consent box to continue.", 400, "consent_not_accepted")

    version = str(body.get("version") or service.CONSENT_VERSION)
    updated = service.grant_consent(profile, version)

    # Turning consent on makes the donor reachable only after they also set
    # availability and alerts. Keep both off until the donor chooses.
    return jsonify(
        message="Consent recorded. Alerts are still off until you turn them on.",
        profile=updated.to_dict(),
        consent=service.consent_payload(updated),
    )


@donor_bp.post("/consent/withdraw")
def withdraw_consent():
    profile = service.get_or_create_profile(g.user)
    updated = service.withdraw_consent(profile, actor_id=g.user.id)
    return jsonify(
        message="Consent withdrawn. Matching and alerts have stopped.",
        profile=updated.to_dict(),
        consent=service.consent_payload(updated),
    )


@donor_bp.delete("/account")
def delete_account():
    body = require_json_body()
    profile = service.get_or_create_profile(g.user)
    service.delete_account(g.user, profile, str(body.get("password") or ""))
    return jsonify(message="Your account has been deleted. You have been signed out.")


def _request_view(request: BloodRequest, response: DonorResponse) -> dict:
    data = request.to_dict()
    data["response_state"] = response.state.value
    data["notified_at"] = response.notified_at.isoformat() if response.notified_at else None
    data["progress"] = request_service.request_progress(request)
    data["can_respond"] = (
        response.state == ResponseState.ALERTED
        and request.status in {RequestStatus.ALERTING, RequestStatus.PARTIALLY_ACCEPTED}
        and count_slots(request.id) < request.acceptance_target
        and not request.is_final
    )
    data["can_withdraw"] = (
        response.state in {ResponseState.ACCEPTED, ResponseState.CONTACTED} and not request.is_final
    )
    return data


@donor_bp.get("/requests")
def list_requests():
    profile = service.get_or_create_profile(g.user)
    scope = "incoming"

    rows = db.session.execute(
        sa.select(DonorResponse, BloodRequest)
        .join(BloodRequest, BloodRequest.id == DonorResponse.request_id)
        .where(DonorResponse.donor_id == profile.id)
        .order_by(DonorResponse.created_at.desc())
    ).all()

    incoming, history = [], []
    for response, request in rows:
        view = _request_view(request, response)
        if (
            response.state == ResponseState.ALERTED
            and not request.is_final
            and request.status in {RequestStatus.ALERTING, RequestStatus.PARTIALLY_ACCEPTED}
        ):
            incoming.append(view)
        else:
            history.append(view)

    payload = {
        "incoming": incoming,
        "history": history,
        "counts": {"incoming": len(incoming), "history": len(history)},
        "now": clock_now().isoformat(),
    }
    if scope == "incoming":
        return jsonify(payload)
    return jsonify(payload)


@donor_bp.post("/requests/<uuid:request_id>/accept")
def accept_request(request_id):
    profile = service.get_or_create_profile(g.user)
    response = response_service.accept(request_id, profile, g.user)
    return jsonify(message="Acceptance recorded. The hospital can now see your contact details.", state=response.state.value)


@donor_bp.post("/requests/<uuid:request_id>/decline")
def decline_request(request_id):
    profile = service.get_or_create_profile(g.user)
    response = response_service.decline(request_id, profile, g.user)
    return jsonify(message="Response recorded.", state=response.state.value)


@donor_bp.post("/requests/<uuid:request_id>/withdraw")
def withdraw_request(request_id):
    profile = service.get_or_create_profile(g.user)
    response = response_service.withdraw(request_id, profile, g.user)
    return jsonify(message="Acceptance withdrawn.", state=response.state.value)


@donor_bp.get("/csrf-token")
@limiter.limit(lambda: "60 per minute")
def refresh_csrf():
    return jsonify(csrf_token=generate_csrf())


# --- Hospitals where the donor can give blood --------------------------------
@donor_bp.get("/hospitals")
def list_hospitals():
    profile = service.get_or_create_profile(g.user)
    return jsonify(hospitals=service.approved_hospitals(profile))


@donor_bp.post("/hospitals/<uuid:hospital_id>/visits")
def request_visit(hospital_id):
    profile = service.get_or_create_profile(g.user)
    body = request.get_json(silent=True)
    if body is not None and not isinstance(body, dict):
        raise ApiError("Request body must be a JSON object.", 400, "invalid_body")
    body = body or {}
    visit = service.create_visit(
        profile,
        hospital_id,
        scheduled_at=body.get("scheduled_at"),
        notes=body.get("notes"),
    )
    return jsonify(
        message="Donation appointment booked. The hospital can change the time or place if needed.",
        visit=visit.to_dict(),
    ), 201


@donor_bp.get("/visits")
def list_visits():
    profile = service.get_or_create_profile(g.user)
    return jsonify(visits=[row.to_dict() for row in service.visits_for(profile)])


@donor_bp.post("/visits/<uuid:visit_id>/cancel")
def cancel_visit(visit_id):
    profile = service.get_or_create_profile(g.user)
    visit = service.cancel_visit(profile, visit_id)
    return jsonify(message="Visit cancelled.", visit=visit.to_dict())


@donor_bp.get("/visits/<uuid:visit_id>/queue")
def visit_queue(visit_id):
    profile = service.get_or_create_profile(g.user)
    visit = db.session.scalar(
        sa.select(DonationVisit).where(
            DonationVisit.id == visit_id, DonationVisit.donor_id == profile.id
        )
    )
    if visit is None:
        raise ApiError("Visit not found.", 404, "not_found")
    from ..integrations import smartqueue

    queue = smartqueue.get_visit_token(visit) if visit.queue_token else None
    return jsonify(queue=queue)


# --- Donation records (self-reported and hospital-verified) -------------------
@donor_bp.get("/donation-records")
def list_donation_records():
    profile = service.get_or_create_profile(g.user)
    rows = service.list_donation_records(profile)
    return jsonify(
        records=[row.to_dict() for row in rows],
        stats=service.donation_record_stats(profile),
    )


@donor_bp.post("/donation-records")
def create_donation_record():
    profile = service.get_or_create_profile(g.user)
    body = require_json_body()
    record = service.create_donation_record(profile, body)
    return jsonify(message="Donation record added.", record=record.to_dict()), 201


@donor_bp.put("/donation-records/<uuid:record_id>")
def update_donation_record(record_id):
    profile = service.get_or_create_profile(g.user)
    body = require_json_body()
    record = service.update_donation_record(profile, record_id, body)
    return jsonify(message="Donation record updated.", record=record.to_dict())


@donor_bp.delete("/donation-records/<uuid:record_id>")
def delete_donation_record(record_id):
    profile = service.get_or_create_profile(g.user)
    service.delete_donation_record(profile, record_id)
    return jsonify(message="Donation record removed.")


# --- Donation camp registration ----------------------------------------------
@donor_bp.post("/camps/<uuid:camp_id>/register")
def register_for_camp(camp_id):
    profile = service.get_or_create_profile(g.user)
    from ..models import DonationCamp
    from ..community import service as community_service
    from ..notifications.service import notify_user

    camp = db.session.get(DonationCamp, camp_id)
    if camp is None:
        raise ApiError("Camp not found.", 404, "not_found")
    registration = community_service.register_donor(camp, profile)
    if camp.hospital and camp.hospital.user_id:
        notify_user(
            camp.hospital.user_id,
            "New camp registration",
            f"{profile.full_name or 'A donor'} registered for {camp.title}.",
        )
    db.session.commit()
    return jsonify(message="Registered for the camp.", registration_id=str(registration.id)), 201


@donor_bp.delete("/camps/<uuid:camp_id>/register")
def cancel_camp_registration(camp_id):
    profile = service.get_or_create_profile(g.user)
    from ..models import DonationCamp
    from ..community import service as community_service

    camp = db.session.get(DonationCamp, camp_id)
    if camp is None:
        raise ApiError("Camp not found.", 404, "not_found")
    community_service.cancel_registration(camp, profile)
    return jsonify(message="Camp registration cancelled.")
