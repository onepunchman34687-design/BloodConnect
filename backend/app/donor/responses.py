"""Accept, decline and withdraw (Phase 5).

The request row is locked before an acceptance is counted. Two donors who tap
"Accept" on the last slot at the same moment are handled one after the other, so
the acceptance target can never be exceeded.
"""

import sqlalchemy as sa

from ..common.audit import record_request_event
from ..common.clock import now as clock_now
from ..common.errors import ApiError
from ..common.settings_service import get_setting
from ..extensions import db
from ..models import BloodRequest, DonorResponse, Hospital, MobilisationRound
from ..models.enums import (
    HospitalStatus,
    RequestStatus,
    ResponseState,
    RoundStatus,
)
from ..requests import service as request_service
from ..requests.transitions import count_slots, refresh_status_from_responses


def _lock_request(request_id) -> BloodRequest:
    request = db.session.execute(
        sa.select(BloodRequest).where(BloodRequest.id == request_id).with_for_update()
    ).scalar_one_or_none()
    if request is None:
        raise ApiError("Request not found.", 404, "not_found")
    return request


def _response_for(profile, request_id) -> DonorResponse:
    response = db.session.scalar(
        sa.select(DonorResponse).where(
            DonorResponse.request_id == request_id,
            DonorResponse.donor_id == profile.id,
        )
    )
    if response is None:
        raise ApiError(
            "You have no alert for this request.", 404, "not_alerted"
        )
    return response


def _check_hospital_active(request: BloodRequest) -> None:
    hospital = db.session.get(Hospital, request.hospital_id)
    if hospital is None or hospital.status != HospitalStatus.APPROVED:
        raise ApiError(
            "This hospital is not approved to receive donors right now.",
            409,
            "hospital_not_approved",
        )


def accept(request_id, profile, user) -> DonorResponse:
    request = _lock_request(request_id)
    _check_hospital_active(request)

    if request.is_final:
        raise ApiError("This request is closed.", 409, "request_closed")
    if request.status not in {RequestStatus.ALERTING, RequestStatus.PARTIALLY_ACCEPTED}:
        if request.status == RequestStatus.ACCEPTED:
            raise ApiError(
                "This request already has enough donors.", 409, "target_reached"
            )
        raise ApiError("This request is not open for acceptances.", 409, "not_accepting")

    if not profile.has_consent or not profile.alerts_enabled:
        raise ApiError(
            "Turn donor alerts on before you accept a request.", 409, "consent_required"
        )

    response = _response_for(profile, request.id)
    if response.state != ResponseState.ALERTED:
        raise ApiError("You have already responded to this request.", 409, "already_responded")

    if count_slots(request.id) >= request.acceptance_target:
        raise ApiError("This request already has enough donors.", 409, "target_reached")

    moment = clock_now()
    response.state = ResponseState.ACCEPTED
    response.responded_at = moment
    db.session.flush()

    refresh_status_from_responses(request, actor_user_id=user.id)
    record_request_event(
        request.id,
        "donor_accepted",
        detail={"donor_id": str(profile.id)},
        actor_user_id=user.id,
    )
    db.session.commit()
    return response


def decline(request_id, profile, user) -> DonorResponse:
    request = _lock_request(request_id)
    response = _response_for(profile, request.id)
    if response.state != ResponseState.ALERTED:
        raise ApiError("You have already responded to this request.", 409, "already_responded")

    response.state = ResponseState.DECLINED
    response.responded_at = clock_now()
    record_request_event(
        request.id,
        "donor_declined",
        detail={"donor_id": str(profile.id)},
        actor_user_id=user.id,
    )
    db.session.commit()
    return response


def withdraw(request_id, profile, user) -> DonorResponse:
    request = _lock_request(request_id)
    response = _response_for(profile, request.id)
    if response.state not in {ResponseState.ACCEPTED, ResponseState.CONTACTED}:
        raise ApiError("Only an acceptance can be withdrawn.", 409, "not_acceptable")

    if request.is_final:
        raise ApiError("This request is closed.", 409, "request_closed")

    response.state = ResponseState.WITHDRAWN
    response.responded_at = clock_now()
    db.session.flush()

    refresh_status_from_responses(request, actor_user_id=user.id)
    record_request_event(
        request.id,
        "donor_withdrew",
        detail={"donor_id": str(profile.id)},
        actor_user_id=user.id,
    )
    _resume_waves_if_possible(request, user.id)
    _notify_hospital(request, "A donor withdrew", "A donor withdrew from your request.")
    db.session.commit()
    return response


def _resume_waves_if_possible(request: BloodRequest, actor_user_id=None) -> None:
    """Continue the current round when a slot opens again.

    This is rematching inside the same round: same round id, same deadline,
    same wave counter. It is not a new round.
    """
    moment = clock_now()
    if request.is_final:
        return
    if request.round_deadline_at is None or request.round_deadline_at <= moment:
        return
    if request.required_by <= moment:
        return
    if not request.current_round_id:
        return
    round_row = db.session.get(MobilisationRound, request.current_round_id)
    if round_row is None or round_row.status != RoundStatus.RUNNING:
        return
    # A slot opened now, so the next wave runs now. If a later wave was
    # already scheduled, bring it forward; never move it later.
    if request.next_wave_at is None or request.next_wave_at > moment:
        request.next_wave_at = moment
    record_request_event(
        request.id,
        "waves_resumed",
        detail={"reason": "slot_opened"},
        actor_user_id=actor_user_id,
    )


def _notify_hospital(request: BloodRequest, title: str, body: str) -> None:
    from ..notifications.service import notify_user

    hospital = db.session.get(Hospital, request.hospital_id)
    if hospital is not None:
        notify_user(hospital.user_id, title, body, request_id=request.id)
