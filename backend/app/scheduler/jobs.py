"""The scheduler job (Phase 4).

PostgreSQL is the queue. One short transaction claims due requests with
``FOR UPDATE SKIP LOCKED`` and writes everything the wave needs. Notifications
are sent after that transaction commits, so no row lock is held during a network
call. Pending deliveries survive a crash and are retried; the unique constraint
on the delivery table stops duplicate records.
"""

from datetime import timedelta

import sqlalchemy as sa

from ..common.audit import record_request_event
from ..common.clock import now as clock_now
from ..common.geo import radius_for_wave
from ..common.settings_service import get_setting
from ..extensions import db
from ..matching.engine import select_donors
from ..matching.rules import rules_for
from ..models import BloodRequest, Hospital, MobilisationRound
from ..models.enums import (
    RequestStatus,
    RoundEndReason,
    RoundStatus,
)
from ..notifications.service import (
    create_mobilisation_deliveries,
    dispatch_pending,
    expire_pending_for_request,
    notify_user,
    recover_stuck,
)
from ..requests.transitions import count_slots, end_round, transition

DUE_STATUSES = (RequestStatus.OPEN, RequestStatus.ALERTING, RequestStatus.PARTIALLY_ACCEPTED)


def _hospital_user(request: BloodRequest):
    hospital = db.session.get(Hospital, request.hospital_id)
    return hospital.user_id if hospital else None


def _notify_hospital(request: BloodRequest, title: str, body: str) -> None:
    user_id = _hospital_user(request)
    if user_id:
        notify_user(user_id, title, body, request_id=request.id)


def _stop_waves(request: BloodRequest) -> None:
    request.next_wave_at = None


def _handle_expired_before_required_by(request: BloodRequest, moment) -> str:
    """The required-by time passed without fulfilment."""
    transition(
        request,
        RequestStatus.EXPIRED,
        reason="required_by_passed",
        when=moment,
    )
    expire_pending_for_request(request.id)
    _notify_hospital(
        request,
        "Request expired",
        "The required-by time passed before this request was fulfilled.",
    )
    return "expired"


def _handle_deadline(request: BloodRequest, moment) -> str:
    """The round deadline arrived. Decide what the request becomes."""
    slots = count_slots(request.id)

    if slots == 0:
        if request.current_wave_number == 0:
            # The round ended before any alert could go out. Stay OPEN so the
            # hospital can start again; never invent a wave that did not run.
            _stop_waves(request)
            if request.current_round_id:
                round_row = db.session.get(MobilisationRound, request.current_round_id)
                if round_row and round_row.status == RoundStatus.RUNNING:
                    end_round(request, RoundEndReason.DEADLINE, moment)
            record_request_event(
                request.id, "round_ended", detail={"reason": "deadline_before_first_wave"}
            )
            _notify_hospital(
                request,
                "Mobilisation round ended",
                "The round ended before any donor alert was sent. You can start another round.",
            )
            return "round_ended_without_waves"

        transition(
            request,
            RequestStatus.NO_DONOR_FOUND,
            reason="deadline_with_zero_acceptances",
            when=moment,
        )
        expire_pending_for_request(request.id)
        _notify_hospital(
            request,
            "No donor found",
            "The mobilisation deadline passed with no acceptances. "
            "You can start another round if time remains.",
        )
        return "no_donor_found"

    if request.status == RequestStatus.ALERTING:
        transition(
            request,
            RequestStatus.PARTIALLY_ACCEPTED,
            reason="deadline_with_partial_acceptances",
            when=moment,
        )

    _stop_waves(request)
    if request.current_round_id:
        round_row = db.session.get(MobilisationRound, request.current_round_id)
        if round_row and round_row.status == RoundStatus.RUNNING:
            end_round(request, RoundEndReason.DEADLINE, moment)

    record_request_event(
        request.id,
        "round_ended",
        detail={"reason": "deadline", "acceptances": slots},
    )
    _notify_hospital(
        request,
        "Mobilisation round ended",
        f"{slots} of {request.acceptance_target} acceptances were recorded. "
        "Automatic alerts have stopped. You can contact the accepting donors, or start "
        "another round if time remains.",
    )
    return "partially_accepted_deadline"


def _run_wave(request: BloodRequest, moment) -> str:
    if not request.current_round_id:
        _stop_waves(request)
        return "no_round"

    round_row = db.session.get(MobilisationRound, request.current_round_id)
    if round_row is None or round_row.status != RoundStatus.RUNNING:
        _stop_waves(request)
        return "round_closed"

    if round_row.deadline_at <= moment:
        return _handle_deadline(request, moment)

    rules = rules_for(request.component)
    if rules is None:
        # Safety gate: no reviewed medical rule set, so no donor alert leaves.
        _stop_waves(request)
        end_round(request, RoundEndReason.DEADLINE, moment)
        record_request_event(
            request.id,
            "matching_blocked",
            detail={"reason": "no_reviewed_matching_rules"},
        )
        _notify_hospital(
            request,
            "Automatic matching is switched off",
            "No medically reviewed matching rules are active, so BloodConnect sent no "
            "donor alerts for this request. Contact your blood bank directly.",
        )
        return "matching_disabled"

    wave_number = request.current_wave_number + 1
    sequence = get_setting("radius_sequence_km")
    radius = radius_for_wave(wave_number, sequence)
    wave_size = int(get_setting("wave_size"))

    donors = select_donors(request, radius, wave_size, now=moment)
    create_mobilisation_deliveries(request, round_row, donors, now=moment)

    request.current_wave_number = wave_number
    request.current_radius_km = radius
    request.last_wave_at = moment

    interval = int(get_setting("wave_interval_minutes")[request.urgency.value])
    request.next_wave_at = moment + timedelta(minutes=interval)

    if request.status == RequestStatus.OPEN:
        transition(request, RequestStatus.ALERTING, reason="first_wave", when=moment)

    record_request_event(
        request.id,
        "wave_sent",
        detail={"wave": wave_number, "radius_km": radius, "donors": len(donors)},
    )
    return f"wave:{wave_number}:donors={len(donors)}"


def _process_request(request: BloodRequest, moment) -> str:
    if request.is_final or request.next_wave_at is None:
        return "skipped"

    if request.required_by <= moment:
        return _handle_expired_before_required_by(request, moment)

    if request.round_deadline_at is not None and request.round_deadline_at <= moment:
        return _handle_deadline(request, moment)

    return _run_wave(request, moment)


def claim_and_process_due(moment, limit: int = 5) -> list[tuple[str, str]]:
    """Claim due requests and process them in one short transaction."""
    ids = db.session.execute(
        sa.text(
            """
            SELECT id FROM blood_requests
            WHERE next_wave_at IS NOT NULL
              AND next_wave_at <= :now
              AND status IN ('OPEN', 'ALERTING', 'PARTIALLY_ACCEPTED')
            ORDER BY next_wave_at
            LIMIT :limit
            FOR UPDATE SKIP LOCKED
            """
        ),
        {"now": moment, "limit": limit},
    ).scalars().all()

    results: list[tuple[str, str]] = []
    for request_id in ids:
        request = db.session.get(BloodRequest, request_id)
        if request is None:
            continue
        results.append((str(request_id), _process_request(request, moment)))

    db.session.commit()
    return results


def expire_stale_requests(moment) -> int:
    """Requests whose required-by time passed are expired, even if waves stopped."""
    rows = db.session.scalars(
        sa.select(BloodRequest).where(
            BloodRequest.required_by <= moment,
            BloodRequest.status.in_(
                [status.value for status in DUE_STATUSES] + [RequestStatus.ACCEPTED.value]
            ),
        )
    ).all()
    count = 0
    for request in rows:
        _handle_expired_before_required_by(request, moment)
        count += 1
    if count:
        db.session.commit()
    return count


def close_rounds_past_deadline(moment) -> int:
    """Close a round that outlived its deadline after the target was reached.

    An accepted request keeps its round RUNNING so a withdrawal can rematch at
    once. When the deadline passes, rematching is no longer allowed, so the
    round is closed. The request stays ACCEPTED until the hospital fulfils it.
    """
    rows = db.session.scalars(
        sa.select(BloodRequest).where(
            BloodRequest.status == RequestStatus.ACCEPTED,
            BloodRequest.round_deadline_at.is_not(None),
            BloodRequest.round_deadline_at <= moment,
        )
    ).all()

    closed = 0
    for request in rows:
        if not request.current_round_id:
            continue
        round_row = db.session.get(MobilisationRound, request.current_round_id)
        if round_row is None or round_row.status != RoundStatus.RUNNING:
            continue
        end_round(request, RoundEndReason.DEADLINE, moment)
        record_request_event(
            request.id,
            "round_ended",
            detail={"reason": "deadline_target_reached"},
        )
        closed += 1

    if closed:
        db.session.commit()
    return closed


def run_once(now=None, limit: int = 5) -> dict:
    """One poll of the scheduler. Safe to call again after a crash."""
    moment = now or clock_now()
    recovered = recover_stuck(moment)
    expired = expire_stale_requests(moment)
    rounds_closed = close_rounds_past_deadline(moment)
    processed = claim_and_process_due(moment, limit)
    dispatch = dispatch_pending(now=moment)
    return {
        "at": moment.isoformat(),
        "recovered": recovered,
        "expired": expired,
        "rounds_closed": rounds_closed,
        "processed": processed,
        "dispatch": dispatch,
    }
