"""Service API for SmartQueue: the donor side without a BloodConnect login.

SmartQueue sends the key in ``X-API-Key`` and the SmartQueue user id as
``external_ref``. Each reference maps to one BloodConnect donor account with
a synthetic email, so a SmartQueue user never needs a BloodConnect password.
"""

import re
import secrets
from uuid import UUID

import sqlalchemy as sa
from flask import Blueprint, current_app, jsonify, request

from ..common.errors import ApiError
from ..common.validation import require_json_body
from ..donor import service as donor_service
from ..extensions import csrf, db
from ..models import DonorProfile, Role, User, UserStatus
from ..models.enums import ConsentStatus
from . import smartqueue

integration_bp = Blueprint("integration", __name__, url_prefix="/api/integration")
csrf.exempt(integration_bp)

EMAIL_DOMAIN = "smartqueue.donor.bloodconnect.local"
REF_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


@integration_bp.before_request
def _check_key():
    key = current_app.config.get("INTEGRATION_API_KEY", "")
    if not key:
        raise ApiError("Integration is not configured.", 503, "integration_disabled")
    sent = request.headers.get("X-API-Key", "")
    if not secrets.compare_digest(sent, key):
        raise ApiError("Invalid API key.", 401, "invalid_api_key")


def _email_for(ref: str) -> str:
    return f"smartqueue-{ref}@{EMAIL_DOMAIN}"


def _profile_for(ref: str) -> DonorProfile:
    if not REF_RE.match(ref):
        raise ApiError("Donor is not registered.", 404, "not_registered")
    user = db.session.scalar(sa.select(User).where(User.email == _email_for(ref)))
    if user is None or user.role != Role.DONOR:
        raise ApiError("Donor is not registered.", 404, "not_registered")
    profile = db.session.scalar(
        sa.select(DonorProfile).where(DonorProfile.user_id == user.id)
    )
    if profile is None:
        raise ApiError("Donor is not registered.", 404, "not_registered")
    return profile


def _payload(profile: DonorProfile) -> dict:
    return {
        "donor": profile.to_dict(),
        "consent": donor_service.consent_payload(profile),
    }


def _uuid_or_404(value, label: str) -> UUID:
    try:
        return UUID(str(value))
    except ValueError:
        raise ApiError(f"{label} not found.", 404, "not_found") from None


@integration_bp.post("/donors")
def register_donor():
    """Create the donor account for a SmartQueue user, or update it."""
    body = require_json_body()
    ref = str(body.get("external_ref") or "").strip()
    if not REF_RE.match(ref):
        raise ApiError(
            "external_ref is required.",
            400,
            "invalid_input",
            {"external_ref": "Use letters, digits, '_' or '-'."},
        )

    email = _email_for(ref)
    user = db.session.scalar(sa.select(User).where(User.email == email))
    if user is None:
        user = User(email=email, role=Role.DONOR, status=UserStatus.ACTIVE)
        # The donor signs in through SmartQueue only; this password is random.
        user.set_password(secrets.token_urlsafe(32))
        db.session.add(user)
        db.session.commit()
    elif user.role != Role.DONOR:
        raise ApiError("This reference belongs to another account type.", 409, "conflict")

    profile = donor_service.get_or_create_profile(user)
    updated = donor_service.update_profile(profile, body)
    if body.get("consent") is True and updated.consent_status != ConsentStatus.GRANTED:
        updated = donor_service.grant_consent(updated)
    return jsonify(**_payload(updated))


@integration_bp.get("/donors/<ref>")
def get_donor(ref):
    return jsonify(**_payload(_profile_for(ref)))


@integration_bp.get("/blood-availability")
def blood_availability():
    """Approved hospitals with blood bank room, floor and units per group."""
    from ..hospital.service import stock_for
    from ..models import Hospital
    from ..models.enums import HospitalStatus

    rows = db.session.scalars(
        sa.select(Hospital).where(Hospital.status == HospitalStatus.APPROVED).order_by(Hospital.name)
    ).all()
    return jsonify(
        hospitals=[
            {
                "id": str(row.id),
                "name": row.name,
                "address": row.address,
                "blood_bank_floor": row.blood_bank_floor,
                "blood_bank_room": row.blood_bank_room,
                "blood_bank_bed": row.blood_bank_bed,
                "donation_days": row.donation_days,
                "donation_open_time": row.donation_open_time,
                "donation_close_time": row.donation_close_time,
                "stock": stock_for(row),
            }
            for row in rows
        ]
    )


@integration_bp.get("/donors/<ref>/hospitals")
def list_hospitals(ref):
    profile = _profile_for(ref)
    return jsonify(hospitals=donor_service.approved_hospitals(profile))


@integration_bp.get("/donors/<ref>/visits")
def list_visits(ref):
    profile = _profile_for(ref)
    return jsonify(visits=[row.to_dict() for row in donor_service.visits_for(profile)])


@integration_bp.post("/donors/<ref>/visits")
def request_visit(ref):
    profile = _profile_for(ref)
    body = require_json_body()
    hospital_id = _uuid_or_404(body.get("hospital_id"), "Hospital")
    visit = donor_service.create_visit(
        profile,
        hospital_id,
        scheduled_at=body.get("scheduled_at"),
        notes=body.get("notes"),
    )
    return (
        jsonify(
            message="Donation appointment booked. The hospital can change the time or place if needed.",
            visit=visit.to_dict(),
        ),
        201,
    )


@integration_bp.post("/donors/<ref>/visits/<visit_id>/cancel")
def cancel_visit(ref, visit_id):
    profile = _profile_for(ref)
    visit = donor_service.cancel_visit(profile, _uuid_or_404(visit_id, "Visit"))
    smartqueue.close_visit_token(visit, "skipped")
    return jsonify(message="Visit cancelled.", visit=visit.to_dict())
