"""The one place that decides which request status changes are allowed.

Nothing else in the codebase may write ``blood_requests.status``. The API turns
every refused change into a clear error, so an invalid transition can never be
stored, whoever calls it.

The acceptance count also lives here. One function counts the donor states that
fill a slot, so the API, the scheduler and the tests always agree.
"""

from datetime import datetime

import sqlalchemy as sa

from ..common.audit import record_request_event
from ..common.clock import now as clock_now
from ..common.errors import ApiError
from ..extensions import db
from ..models import BloodRequest, DonorResponse, MobilisationRound
from ..models.enums import (
    FINAL_REQUEST_STATUSES,
    SLOT_STATES,
    RequestStatus,
    ResponseState,
    RoundEndReason,
    RoundStatus,
)

# Every permitted transition, exactly as agreed in the plan.
ALLOWED: dict[RequestStatus, set[RequestStatus]] = {
    RequestStatus.OPEN: {
        RequestStatus.ALERTING,
        RequestStatus.CANCELLED,
        RequestStatus.EXPIRED,
    },
    RequestStatus.ALERTING: {
        RequestStatus.PARTIALLY_ACCEPTED,
        RequestStatus.ACCEPTED,
        RequestStatus.NO_DONOR_FOUND,
        RequestStatus.CANCELLED,
        RequestStatus.EXPIRED,
    },
    RequestStatus.PARTIALLY_ACCEPTED: {
        RequestStatus.ACCEPTED,
        RequestStatus.NO_DONOR_FOUND,
        RequestStatus.OPEN,
        RequestStatus.CANCELLED,
        RequestStatus.EXPIRED,
    },
    RequestStatus.ACCEPTED: {
        RequestStatus.PARTIALLY_ACCEPTED,
        RequestStatus.FULFILLED,
        RequestStatus.CANCELLED,
        RequestStatus.EXPIRED,
    },
    RequestStatus.NO_DONOR_FOUND: {
        RequestStatus.OPEN,
        RequestStatus.CANCELLED,
        RequestStatus.EXPIRED,
    },
    RequestStatus.FULFILLED: set(),
    RequestStatus.CANCELLED: set(),
    RequestStatus.EXPIRED: set(),
}


def can_transition(old: RequestStatus, new: RequestStatus) -> bool:
    return new in ALLOWED.get(old, set())


def count_slots(request_id) -> int:
    """How many acceptance slots are filled.

    Accepted, Contacted, Arrival Confirmed and Donation Completed fill a slot.
    Withdrawn, Declined, Did Not Arrive and Donation Not Completed do not.
    """
    return int(
        db.session.scalar(
            sa.select(sa.func.count())
            .select_from(DonorResponse)
            .where(
                DonorResponse.request_id == request_id,
                DonorResponse.state.in_(list(SLOT_STATES)),
            )
        )
        or 0
    )


def response_counts(request_id) -> dict:
    rows = db.session.execute(
        sa.select(DonorResponse.state, sa.func.count())
        .where(DonorResponse.request_id == request_id)
        .group_by(DonorResponse.state)
    ).all()
    return {state.value: count for state, count in rows}


def transition(
    request: BloodRequest,
    new_status: RequestStatus,
    *,
    actor_user_id=None,
    reason: str | None = None,
    detail: dict | None = None,
    when: datetime | None = None,
) -> BloodRequest:
    """Move the request to ``new_status``, or raise ApiError."""
    old_status = request.status
    if old_status == new_status:
        return request

    if not can_transition(old_status, new_status):
        raise ApiError(
            f"A request cannot move from {old_status.value} to {new_status.value}.",
            409,
            "invalid_transition",
        )

    moment = when or clock_now()
    request.status = new_status

    if new_status in {RequestStatus.CANCELLED, RequestStatus.FULFILLED, RequestStatus.NO_DONOR_FOUND}:
        request.next_wave_at = None

    if new_status == RequestStatus.CANCELLED:
        request.cancellation_reason = reason
        end_round(request, RoundEndReason.CANCELLED, moment)
    elif new_status == RequestStatus.EXPIRED:
        end_round(request, RoundEndReason.EXPIRED, moment)
    elif new_status == RequestStatus.FULFILLED:
        request.fulfilled_at = moment
        end_round(request, RoundEndReason.FULFILLED, moment)
    elif new_status == RequestStatus.NO_DONOR_FOUND:
        end_round(request, RoundEndReason.DEADLINE, moment)

    # A fully accepted request keeps its round RUNNING. If a donor withdraws,
    # rematching must continue inside that same round, with the same deadline.

    record_request_event(
        request.id,
        "status_changed",
        old_status=old_status.value,
        new_status=new_status.value,
        detail={"reason": reason, **(detail or {})},
        actor_user_id=actor_user_id,
    )
    return request


def end_round(request: BloodRequest, reason: RoundEndReason, when: datetime) -> None:
    """Close the running round. Safe to call twice."""
    if not request.current_round_id:
        return
    round_row = db.session.get(MobilisationRound, request.current_round_id)
    if round_row is None or round_row.status == RoundStatus.ENDED:
        return
    round_row.status = RoundStatus.ENDED
    round_row.ended_at = when
    round_row.end_reason = reason


# When the last acceptance is withdrawn from an ACCEPTED request, the status
# table has no direct edge back to OPEN. It goes through PARTIALLY_ACCEPTED.
_STEP_PATH = {
    (RequestStatus.ACCEPTED, RequestStatus.OPEN): RequestStatus.PARTIALLY_ACCEPTED,
    (RequestStatus.ACCEPTED, RequestStatus.ALERTING): RequestStatus.PARTIALLY_ACCEPTED,
    (RequestStatus.PARTIALLY_ACCEPTED, RequestStatus.ALERTING): RequestStatus.OPEN,
}


def refresh_status_from_responses(request: BloodRequest, *, actor_user_id=None) -> RequestStatus:
    """Recompute the status from the donor responses.

    Used after a withdrawal, a decline, a no-show or a donation outcome. It never
    moves a final request. A request with no filled slot goes back to OPEN, so
    the next wave can start again inside the same round.
    """
    if request.status in FINAL_REQUEST_STATUSES or request.status == RequestStatus.NO_DONOR_FOUND:
        return request.status

    slots = count_slots(request.id)
    if slots >= request.acceptance_target:
        desired = RequestStatus.ACCEPTED
    elif slots > 0:
        desired = RequestStatus.PARTIALLY_ACCEPTED
    else:
        desired = RequestStatus.OPEN

    for _ in range(3):
        if request.status == desired:
            break
        next_status = desired
        if not can_transition(request.status, next_status):
            next_status = _STEP_PATH.get((request.status, desired))
            if next_status is None:
                break
        transition(
            request, next_status, actor_user_id=actor_user_id, reason="response_update"
        )
    return request.status


def response_is_slot(state: ResponseState) -> bool:
    return state in SLOT_STATES
