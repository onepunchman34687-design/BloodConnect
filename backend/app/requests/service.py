"""Request helpers shared by the hospital API, the scheduler and the admin API."""

from datetime import datetime, timedelta

import sqlalchemy as sa

from ..common.audit import record_request_event
from ..common.clock import now as clock_now
from ..common.errors import ApiError
from ..common.settings_service import get_setting
from ..extensions import db
from ..models import BloodRequest, MobilisationRound, RequestEvent
from ..models.enums import (
    FINAL_REQUEST_STATUSES,
    RequestStatus,
    RoundStatus,
    Urgency,
)
from .transitions import count_slots, response_counts, transition


def load_request(request_id) -> BloodRequest:
    request = db.session.get(BloodRequest, request_id)
    if request is None:
        raise ApiError("Request not found.", 404, "not_found")
    return request


def load_hospital_request(request_id, hospital) -> BloodRequest:
    request = load_request(request_id)
    if request.hospital_id != hospital.id:
        # 404 rather than 403, so the API does not confirm that the request exists.
        raise ApiError("Request not found.", 404, "not_found")
    return request


def round_deadline_for(urgency: Urgency, round_start: datetime, required_by: datetime) -> datetime:
    minutes = int(get_setting("round_deadline_minutes")[urgency.value])
    by_config = round_start + timedelta(minutes=minutes)
    return min(by_config, required_by)


def latest_round(request: BloodRequest) -> MobilisationRound | None:
    return db.session.scalar(
        sa.select(MobilisationRound)
        .where(MobilisationRound.request_id == request.id)
        .order_by(MobilisationRound.round_number.desc())
        .limit(1)
    )


def start_round(request: BloodRequest, *, actor_user_id=None) -> MobilisationRound:
    """Begin a fresh mobilisation round for a request.

    A round is how the hospital asks for donors again. It always gets its own
    id, start time, deadline and wave counter. The original request creation
    time is never changed.
    """
    if request.is_final:
        raise ApiError("This request is closed.", 409, "request_closed")

    moment = clock_now()
    if request.required_by <= moment:
        raise ApiError(
            "The required-by time has passed. This request cannot be mobilised.",
            409,
            "required_by_passed",
        )

    running = db.session.scalar(
        sa.select(MobilisationRound).where(
            MobilisationRound.request_id == request.id,
            MobilisationRound.status == RoundStatus.RUNNING,
        )
    )
    if running is not None:
        raise ApiError("A mobilisation round is already running.", 409, "round_running")

    if request.next_wave_at is not None:
        raise ApiError("Notification waves are still scheduled.", 409, "waves_running")

    previous = latest_round(request)
    round_row = MobilisationRound(
        request_id=request.id,
        round_number=(previous.round_number + 1) if previous else 1,
        started_at=moment,
        deadline_at=round_deadline_for(request.urgency, moment, request.required_by),
        status=RoundStatus.RUNNING,
    )
    db.session.add(round_row)
    db.session.flush()

    # A request that already had a round goes back to OPEN, then the scheduler
    # moves it to ALERTING when the first wave leaves.
    if request.status == RequestStatus.NO_DONOR_FOUND:
        transition(request, RequestStatus.OPEN, actor_user_id=actor_user_id, reason="new_round")

    request.current_round_id = round_row.id
    request.round_started_at = moment
    request.round_deadline_at = round_row.deadline_at
    request.current_wave_number = 0
    request.current_radius_km = int(get_setting("radius_sequence_km")[0])
    request.last_wave_at = None
    request.next_wave_at = moment

    record_request_event(
        request.id,
        "round_started",
        detail={"round_number": round_row.round_number, "deadline_at": round_row.deadline_at.isoformat()},
        actor_user_id=actor_user_id,
    )
    return round_row


def request_timeline(request: BloodRequest, limit: int = 50) -> list[dict]:
    rows = db.session.scalars(
        sa.select(RequestEvent)
        .where(RequestEvent.request_id == request.id)
        .order_by(RequestEvent.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "event_type": row.event_type,
            "old_status": row.old_status,
            "new_status": row.new_status,
            "detail": row.detail,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]


def request_progress(request: BloodRequest) -> dict:
    slots = count_slots(request.id)
    return {
        "accepted": slots,
        "target": request.acceptance_target,
        "remaining": max(request.acceptance_target - slots, 0),
        "is_final": request.is_final,
        "responses": response_counts(request.id),
        "wave_number": request.current_wave_number,
        "radius_km": request.current_radius_km,
    }


def is_active_status(status: RequestStatus) -> bool:
    return status not in FINAL_REQUEST_STATUSES


def create_request_from_payload(hospital, payload, *, actor_user_id=None) -> BloodRequest:
    """Validate and store a new request. Used by the hospital API."""
    from ..models import BloodRequest as Model

    request = Model(
        hospital_id=hospital.id,
        patient_reference=payload["patient_reference"],
        blood_group=payload["blood_group"],
        component=payload["component"],
        units_required=payload["units_required"],
        acceptance_target=payload["acceptance_target"],
        target_history=payload["target_history"],
        urgency=payload["urgency"],
        required_by=payload["required_by"],
        requisition_stored_name=payload.get("requisition_stored_name"),
        requisition_original_name=payload.get("requisition_original_name"),
        status=RequestStatus.OPEN,
    )
    db.session.add(request)
    db.session.flush()
    record_request_event(
        request.id,
        "request_created",
        new_status=RequestStatus.OPEN.value,
        detail={"acceptance_target": request.acceptance_target},
        actor_user_id=actor_user_id,
    )
    return request
