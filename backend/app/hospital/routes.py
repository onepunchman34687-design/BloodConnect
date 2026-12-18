"""Hospital endpoints: details, licence documents, requests and donor handoff."""

import sqlalchemy as sa
from flask import g, jsonify, request, send_file
from sqlalchemy.exc import IntegrityError

from ..common.audit import record_audit, record_request_event
from ..common.clock import now as clock_now
from ..common.errors import ApiError
from ..common.storage import delete_document, document_path, sanitize_original_name
from ..common.validation import require_json_body
from ..extensions import db
from ..matching.engine import availability_for_requests
from ..models import (
    BloodRequest,
    ContactAccessLog,
    DonationOutcome,
    DonationVisit,
    DonorResponse,
    Hospital,
    HospitalDocument,
    MobilisationRound,
    NotificationDelivery,
    Role,
)
from ..models.enums import (
    BloodGroup,
    Component,
    DeliveryStatus,
    HospitalStatus,
    DonationOutcomeType,
    DonationSource,
    OPEN_VISIT_STATUSES,
    RequestStatus,
    ResponseState,
    SLOT_STATES,
    Urgency,
    VisitStatus,
)
from ..integrations import smartqueue
from ..notifications.service import notify_donor, notify_user
from ..requests import service as request_service
from ..requests.transitions import count_slots, refresh_status_from_responses, transition
from . import hospital_bp, service

CONTACT_VISIBLE_STATES = SLOT_STATES | {
    ResponseState.DID_NOT_ARRIVE,
    ResponseState.DONATION_NOT_COMPLETED,
}


def _contact_reveal_allowed() -> bool:
    """Administrators run the hospital desk but never see donor contact details."""
    return getattr(g.user, "role", None) != Role.ADMIN


# --- Profile -----------------------------------------------------------------
@hospital_bp.get("/profile")
def get_profile():
    hospital = service.get_or_create_hospital(g.user)
    return jsonify(hospital=service.payload(hospital), can_create_requests=service.can_create_requests(hospital))


@hospital_bp.put("/profile")
def update_profile():
    hospital = service.get_or_create_hospital(g.user)
    updated = service.update_details(hospital, require_json_body())
    return jsonify(message="Hospital details saved.", hospital=service.payload(updated))


@hospital_bp.get("/blood-stock")
def get_blood_stock():
    hospital = service.get_or_create_hospital(g.user)
    return jsonify(stock=service.stock_for(hospital))


@hospital_bp.put("/blood-stock")
def update_blood_stock():
    hospital = service.get_or_create_hospital(g.user)
    stock = service.set_stock(hospital, require_json_body())
    return jsonify(message="Blood availability saved.", stock=stock)


@hospital_bp.get("/blood-stock/hospitals")
def list_other_hospital_stock():
    hospital = service.get_or_create_hospital(g.user)
    return jsonify(hospitals=service.other_hospitals_stock(hospital))


@hospital_bp.get("/blood-stock/requests")
def list_stock_requests():
    hospital = service.get_or_create_hospital(g.user)
    return jsonify(
        incoming=[row.to_dict() for row in service.incoming_stock_requests(hospital)],
        outgoing=[row.to_dict() for row in service.outgoing_stock_requests(hospital)],
    )


@hospital_bp.post("/blood-stock/requests")
def create_stock_request():
    hospital = service.get_or_create_hospital(g.user)
    row = service.create_stock_request(hospital, require_json_body())
    return (
        jsonify(
            message="Blood request sent. The hospital will approve or reject it.",
            request=row.to_dict(),
        ),
        201,
    )


@hospital_bp.post("/blood-stock/requests/<uuid:request_id>/approve")
def approve_stock_request(request_id):
    hospital = service.get_or_create_hospital(g.user)
    row = service.approve_stock_request(hospital, request_id)
    return jsonify(message="Blood request approved. Units moved.", request=row.to_dict())


@hospital_bp.post("/blood-stock/requests/<uuid:request_id>/reject")
def reject_stock_request(request_id):
    hospital = service.get_or_create_hospital(g.user)
    row = service.reject_stock_request(hospital, request_id)
    return jsonify(message="Blood request rejected.", request=row.to_dict())


@hospital_bp.post("/blood-stock/requests/<uuid:request_id>/cancel")
def cancel_stock_request(request_id):
    hospital = service.get_or_create_hospital(g.user)
    row = service.cancel_stock_request(hospital, request_id)
    return jsonify(message="Blood request cancelled.", request=row.to_dict())


@hospital_bp.post("/documents")
def upload_document():
    hospital = service.get_or_create_hospital(g.user)
    if hospital.status == HospitalStatus.SUSPENDED:
        raise ApiError("This hospital is suspended.", 409, "suspended")
    file_storage = request.files.get("file")
    doc_type = request.form.get("doc_type", "LICENCE")
    document = service.add_document(hospital, file_storage, doc_type)
    return jsonify(message="Document uploaded.", document=document.to_dict()), 201


@hospital_bp.get("/documents/<uuid:document_id>")
def download_document(document_id):
    hospital = service.get_or_create_hospital(g.user)
    document = db.session.get(HospitalDocument, document_id)
    if document is None or document.hospital_id != hospital.id:
        raise ApiError("Document not found.", 404, "not_found")
    record_audit(
        "hospital_document_download",
        target_type="hospital_document",
        target_id=document.id,
        detail={"hospital_id": str(hospital.id)},
    )
    db.session.commit()
    return send_file(
        document_path(document.doc_type.value.lower(), document.stored_filename),
        mimetype=(
            "application/pdf"
            if document.content_type == "pdf"
            else "image/jpeg"
            if document.content_type in {"jpg", "jpeg"}
            else f"image/{document.content_type}"
        ),
        as_attachment=True,
        download_name=document.original_name or "document",
    )


@hospital_bp.post("/submit-verification")
def submit_verification():
    hospital = service.get_or_create_hospital(g.user)
    updated = service.submit_for_verification(hospital, actor_user_id=g.user.id)
    return jsonify(message="Submitted. An administrator will review it.", hospital=service.payload(updated))


# --- Requests ----------------------------------------------------------------
def _approved_hospital() -> Hospital:
    hospital = service.get_or_create_hospital(g.user)
    if not service.can_create_requests(hospital):
        raise ApiError(
            "Only an approved hospital can create or change requests.",
            403,
            "hospital_not_approved",
        )
    return hospital


def _parse_request_form() -> dict:
    form = request.form
    try:
        blood_group = BloodGroup(str(form.get("blood_group") or ""))
    except ValueError:
        raise ApiError("Choose a blood group.", 400, "invalid_input", {"blood_group": "Choose a blood group."}) from None
    try:
        component = Component(str(form.get("component") or ""))
    except ValueError:
        raise ApiError("Choose a blood component.", 400, "invalid_input", {"component": "Choose a component."}) from None
    try:
        urgency = Urgency(str(form.get("urgency") or ""))
    except ValueError:
        raise ApiError("Choose an urgency.", 400, "invalid_input", {"urgency": "Choose an urgency."}) from None

    patient_reference = str(form.get("patient_reference") or "").strip()
    if not 2 <= len(patient_reference) <= 60:
        raise ApiError(
            "Enter a patient reference used by the hospital.",
            400,
            "invalid_input",
            {"patient_reference": "Enter a patient reference."},
        )

    try:
        units_required = int(form.get("units_required"))
        acceptance_target = int(form.get("acceptance_target"))
    except (TypeError, ValueError):
        raise ApiError("Enter whole numbers for units and target.", 400, "invalid_input") from None
    if not 1 <= units_required <= 20:
        raise ApiError("Units must be between 1 and 20.", 400, "invalid_input", {"units_required": "1 to 20."})
    if not 1 <= acceptance_target <= 40:
        raise ApiError(
            "The acceptance target must be between 1 and 40.",
            400,
            "invalid_input",
            {"acceptance_target": "1 to 40."},
        )

    required_by = service.parse_datetime(form.get("required_by"))
    if required_by <= clock_now():
        raise ApiError(
            "The required-by time must be in the future.",
            400,
            "invalid_input",
            {"required_by": "Choose a future date and time."},
        )

    return {
        "patient_reference": patient_reference,
        "blood_group": blood_group,
        "component": component,
        "urgency": urgency,
        "units_required": units_required,
        "acceptance_target": acceptance_target,
        "required_by": required_by,
    }


@hospital_bp.post("/requests")
def create_request():
    hospital = _approved_hospital()
    fields = _parse_request_form()

    existing = db.session.scalar(
        sa.select(BloodRequest).where(
            BloodRequest.hospital_id == hospital.id,
            BloodRequest.patient_reference == fields["patient_reference"],
            BloodRequest.status.notin_(
                [RequestStatus.FULFILLED, RequestStatus.CANCELLED, RequestStatus.EXPIRED]
            ),
        )
    )
    if existing is not None:
        raise ApiError(
            "An active request already exists for this patient reference.",
            409,
            "duplicate_request",
        )

    file_storage = request.files.get("requisition")
    if file_storage is None or not file_storage.filename:
        raise ApiError("Attach the requisition slip.", 400, "requisition_required")

    from ..common.storage import save_document

    stored_name, _, _ = save_document(file_storage, "requisition")

    fields["target_history"] = [
        {
            "target": fields["acceptance_target"],
            "at": clock_now().isoformat(),
            "by": str(g.user.id),
            "reason": "created",
        }
    ]
    fields["requisition_stored_name"] = stored_name
    fields["requisition_original_name"] = sanitize_original_name(file_storage.filename)

    try:
        created = request_service.create_request_from_payload(
            hospital, fields, actor_user_id=g.user.id
        )
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        delete_document("requisition", stored_name)
        raise ApiError(
            "An active request already exists for this patient reference.",
            409,
            "duplicate_request",
        ) from None
    except Exception:
        db.session.rollback()
        delete_document("requisition", stored_name)
        raise

    return jsonify(message="Request created.", request=created.to_dict()), 201


@hospital_bp.get("/requests")
def list_requests():
    hospital = service.get_or_create_hospital(g.user)
    rows = db.session.scalars(
        sa.select(BloodRequest)
        .where(BloodRequest.hospital_id == hospital.id)
        .order_by(BloodRequest.created_at.desc())
    ).all()
    availability = availability_for_requests(hospital, rows, now=clock_now())
    return jsonify(
        requests=[
            {
                **row.to_dict(include_hospital=False),
                "progress": request_service.request_progress(row),
                "availability": availability[str(row.id)],
            }
            for row in rows
        ]
    )


@hospital_bp.get("/requests/<uuid:request_id>")
def request_detail(request_id):
    hospital = service.get_or_create_hospital(g.user)
    req = request_service.load_hospital_request(request_id, hospital)
    contact_visible = not req.is_final and _contact_reveal_allowed()

    responses = db.session.scalars(
        sa.select(DonorResponse)
        .where(DonorResponse.request_id == req.id)
        .order_by(DonorResponse.responded_at.desc().nullslast())
    ).all()

    donor_rows = []
    for response in responses:
        if response.state in {ResponseState.ALERTED, ResponseState.DECLINED, ResponseState.WITHDRAWN}:
            continue
        reveal = contact_visible and response.state in CONTACT_VISIBLE_STATES
        donor_rows.append(response.to_hospital_dict(reveal_contact=reveal))

    rounds = db.session.scalars(
        sa.select(MobilisationRound)
        .where(MobilisationRound.request_id == req.id)
        .order_by(MobilisationRound.round_number)
    ).all()

    availability = availability_for_requests(hospital, [req], now=clock_now())

    return jsonify(
        request={
            **req.to_dict(),
            "progress": request_service.request_progress(req),
            "availability": availability[str(req.id)],
            "contact_visible": contact_visible,
            "requisition_name": req.requisition_original_name,
            "target_history": req.target_history,
        },
        donors=donor_rows,
        rounds=[row.to_dict() for row in rounds],
        events=request_service.request_timeline(req),
        can_start_round=bool(
            not req.is_final
            and req.next_wave_at is None
            and req.required_by > clock_now()
            and hospital.is_approved
        ),
    )


@hospital_bp.get("/requests/<uuid:request_id>/requisition")
def download_requisition(request_id):
    hospital = service.get_or_create_hospital(g.user)
    req = request_service.load_hospital_request(request_id, hospital)
    if not req.requisition_stored_name:
        raise ApiError("No requisition slip for this request.", 404, "not_found")
    suffix = req.requisition_stored_name.rsplit(".", 1)[-1].lower()
    return send_file(
        document_path("requisition", req.requisition_stored_name),
        mimetype=(
            "application/pdf"
            if suffix == "pdf"
            else "image/jpeg"
            if suffix in {"jpg", "jpeg"}
            else f"image/{suffix}"
        ),
        as_attachment=True,
        download_name=req.requisition_original_name or "requisition",
    )


@hospital_bp.post("/requests/<uuid:request_id>/target")
def adjust_target(request_id):
    hospital = _approved_hospital()
    req = request_service.load_hospital_request(request_id, hospital)
    body = require_json_body()

    if req.current_wave_number > 0 or req.is_final:
        raise ApiError(
            "The acceptance target can only change before matching starts.",
            409,
            "target_locked",
        )
    try:
        target = int(body.get("acceptance_target"))
    except (TypeError, ValueError):
        raise ApiError("Enter a whole number for the target.", 400, "invalid_input") from None
    if not 1 <= target <= 40:
        raise ApiError("The acceptance target must be between 1 and 40.", 400, "invalid_input")
    if target < count_slots(req.id):
        raise ApiError("The target cannot be below the current acceptances.", 409, "target_too_low")

    req.target_history = list(req.target_history or []) + [
        {
            "target": target,
            "at": clock_now().isoformat(),
            "by": str(g.user.id),
            "reason": "adjusted",
            "previous": req.acceptance_target,
        }
    ]
    req.acceptance_target = target
    db.session.commit()
    return jsonify(message="Acceptance target updated.", request=req.to_dict(), target_history=req.target_history)


@hospital_bp.post("/requests/<uuid:request_id>/rounds")
def start_round(request_id):
    hospital = _approved_hospital()
    req = request_service.load_hospital_request(request_id, hospital)
    round_row = request_service.start_round(req, actor_user_id=g.user.id)
    db.session.commit()
    return jsonify(
        message=f"Mobilisation round {round_row.round_number} started.",
        round=round_row.to_dict(),
        request=req.to_dict(),
    ), 201


@hospital_bp.post("/requests/<uuid:request_id>/cancel")
def cancel_request(request_id):
    hospital = service.get_or_create_hospital(g.user)
    req = request_service.load_hospital_request(request_id, hospital)
    body = require_json_body()
    reason = str(body.get("reason") or "").strip()
    if len(reason) < 3:
        raise ApiError("Give a short reason for the cancellation.", 400, "invalid_input")

    if req.is_final:
        raise ApiError("This request is already closed.", 409, "request_closed")

    transition(req, RequestStatus.CANCELLED, actor_user_id=g.user.id, reason=reason)

    # Stop pending deliveries and tell the donors who were already alerted.
    db.session.execute(
        sa.update(NotificationDelivery)
        .where(
            NotificationDelivery.request_id == req.id,
            NotificationDelivery.status.in_([DeliveryStatus.PENDING, DeliveryStatus.PROCESSING]),
        )
        .values(status=DeliveryStatus.EXPIRED)
    )
    for response in db.session.scalars(
        sa.select(DonorResponse).where(DonorResponse.request_id == req.id)
    ).all():
        if response.state in {ResponseState.ALERTED, ResponseState.ACCEPTED, ResponseState.CONTACTED}:
            notify_donor(
                response.donor_id,
                "Request cancelled",
                "A hospital cancelled a request you responded to. You do not need to go.",
                request_id=req.id,
            )
    db.session.commit()
    return jsonify(message="Request cancelled.", request=req.to_dict())


@hospital_bp.post("/requests/<uuid:request_id>/fulfil")
def fulfil_request(request_id):
    hospital = service.get_or_create_hospital(g.user)
    req = request_service.load_hospital_request(request_id, hospital)
    if req.status != RequestStatus.ACCEPTED:
        raise ApiError(
            "Only a request with all acceptances filled can be marked fulfilled.",
            409,
            "not_accepted",
        )
    transition(req, RequestStatus.FULFILLED, actor_user_id=g.user.id, reason="hospital_confirmed")
    db.session.commit()
    return jsonify(message="Request marked fulfilled.", request=req.to_dict())


# --- Contact handoff and outcomes -------------------------------------------
def _response_for(hospital: Hospital, req: BloodRequest, donor_id) -> DonorResponse:
    response = db.session.scalar(
        sa.select(DonorResponse).where(
            DonorResponse.request_id == req.id, DonorResponse.donor_id == donor_id
        )
    )
    if response is None:
        raise ApiError("Donor not found for this request.", 404, "not_found")
    if response.state not in CONTACT_VISIBLE_STATES:
        raise ApiError(
            "Contact details are only available for donors who accepted.",
            403,
            "contact_not_allowed",
        )
    return response


@hospital_bp.post("/requests/<uuid:request_id>/donors/<uuid:donor_id>/contact")
def reveal_contact(request_id, donor_id):
    if not _contact_reveal_allowed():
        raise ApiError(
            "Administrator accounts cannot reveal donor contact details.",
            403,
            "forbidden",
        )
    hospital = service.get_or_create_hospital(g.user)
    req = request_service.load_hospital_request(request_id, hospital)
    response = _response_for(hospital, req, donor_id)

    if req.is_final:
        raise ApiError(
            "This request is closed. Contact details are no longer available.",
            409,
            "request_closed",
        )

    if response.state == ResponseState.ACCEPTED:
        response.state = ResponseState.CONTACTED
        response.contacted_at = clock_now()

    db.session.add(
        ContactAccessLog(
            request_id=req.id,
            hospital_id=hospital.id,
            hospital_user_id=g.user.id,
            donor_id=response.donor_id,
            action="contact_reveal",
        )
    )
    record_request_event(
        req.id,
        "donor_contacted",
        detail={"donor_id": str(donor_id)},
        actor_user_id=g.user.id,
    )
    notify_donor(
        response.donor_id,
        "The hospital will contact you",
        "The hospital you accepted has your contact details and may call you.",
        request_id=req.id,
    )
    db.session.commit()

    profile = response.donor
    return jsonify(
        donor={
            "donor_id": str(donor_id),
            "full_name": profile.full_name if profile else None,
            "phone": profile.phone if profile else None,
            "state": response.state.value,
        }
    )


@hospital_bp.post("/requests/<uuid:request_id>/donors/<uuid:donor_id>/outcome")
def record_outcome(request_id, donor_id):
    hospital = service.get_or_create_hospital(g.user)
    req = request_service.load_hospital_request(request_id, hospital)
    body = require_json_body()

    try:
        outcome = DonationOutcomeType(str(body.get("outcome") or ""))
    except ValueError:
        raise ApiError("Choose arrival, completion or not completed.", 400, "invalid_input") from None

    response = db.session.execute(
        sa.select(DonorResponse)
        .where(DonorResponse.request_id == req.id, DonorResponse.donor_id == donor_id)
        .with_for_update()
    ).scalar_one_or_none()
    if response is None:
        raise ApiError("Donor not found for this request.", 404, "not_found")
    if response.state not in CONTACT_VISIBLE_STATES:
        raise ApiError("Record an outcome for a donor who accepted.", 409, "invalid_state")

    moment = clock_now()
    if outcome == DonationOutcomeType.ARRIVED:
        response.state = ResponseState.ARRIVAL_CONFIRMED
        response.arrived_at = response.arrived_at or moment
    elif outcome == DonationOutcomeType.COMPLETED:
        response.state = ResponseState.DONATION_COMPLETED
        response.arrived_at = response.arrived_at or moment
        response.outcome_at = moment
        donor = response.donor
        if donor is not None:
            donor.last_donation_date = moment.date()
            donor.donation_source = DonationSource.HOSPITAL
            from ..donor import service as donor_service

            donor_service.record_verified_donation(
                donor, hospital, req.component, moment.date()
            )
    else:
        response.state = ResponseState.DONATION_NOT_COMPLETED
        response.outcome_at = moment

    db.session.add(
        DonationOutcome(
            request_id=req.id,
            donor_id=donor_id,
            outcome=outcome,
            notes=str(body.get("notes") or "").strip()[:500] or None,
            recorded_by=g.user.id,
        )
    )
    record_request_event(
        req.id,
        "donation_outcome",
        detail={"donor_id": str(donor_id), "outcome": outcome.value},
        actor_user_id=g.user.id,
    )
    notify_donor(
        donor_id,
        "Outcome recorded",
        "The hospital recorded the outcome of your visit.",
        request_id=req.id,
    )
    db.session.flush()
    refresh_status_from_responses(req, actor_user_id=g.user.id)
    db.session.commit()
    return jsonify(message="Outcome recorded.", donor={"donor_id": str(donor_id), "state": response.state.value})


@hospital_bp.post("/requests/<uuid:request_id>/donors/<uuid:donor_id>/did-not-arrive")
def did_not_arrive(request_id, donor_id):
    hospital = service.get_or_create_hospital(g.user)
    req = request_service.load_hospital_request(request_id, hospital)

    response = db.session.execute(
        sa.select(DonorResponse)
        .where(DonorResponse.request_id == req.id, DonorResponse.donor_id == donor_id)
        .with_for_update()
    ).scalar_one_or_none()
    if response is None:
        raise ApiError("Donor not found for this request.", 404, "not_found")
    if response.state not in {ResponseState.ACCEPTED, ResponseState.CONTACTED}:
        raise ApiError("Only an accepted donor can be marked as not arrived.", 409, "invalid_state")

    response.state = ResponseState.DID_NOT_ARRIVE
    response.outcome_at = clock_now()
    record_request_event(
        req.id,
        "donor_did_not_arrive",
        detail={"donor_id": str(donor_id)},
        actor_user_id=g.user.id,
    )
    db.session.flush()
    refresh_status_from_responses(req, actor_user_id=g.user.id)

    # A slot opened again, so rematching inside the same round may continue.
    from ..donor.responses import _resume_waves_if_possible

    _resume_waves_if_possible(req, g.user.id)
    db.session.commit()
    return jsonify(message="Marked as did not arrive.", donor={"donor_id": str(donor_id), "state": response.state.value})


# --- Donation visits --------------------------------------------------------
def _hospital_visit(hospital: Hospital, visit_id) -> DonationVisit:
    visit = db.session.scalar(
        sa.select(DonationVisit).where(
            DonationVisit.id == visit_id, DonationVisit.hospital_id == hospital.id
        )
    )
    if visit is None:
        raise ApiError("Visit not found.", 404, "not_found")
    return visit


def _visit_payload(visit: DonationVisit) -> dict:
    return visit.to_hospital_dict(reveal_contact=_contact_reveal_allowed())


@hospital_bp.get("/visits")
def list_visits():
    hospital = service.get_or_create_hospital(g.user)
    rows = db.session.scalars(
        sa.select(DonationVisit)
        .where(DonationVisit.hospital_id == hospital.id)
        .order_by(DonationVisit.created_at.desc())
    ).all()
    return jsonify(visits=[_visit_payload(row) for row in rows])


@hospital_bp.get("/visits/<uuid:visit_id>/queue")
def visit_queue(visit_id):
    hospital = service.get_or_create_hospital(g.user)
    visit = _hospital_visit(hospital, visit_id)
    queue = smartqueue.get_visit_token(visit) if visit.queue_token else None
    return jsonify(queue=queue)


def _visit_hospital() -> Hospital:
    hospital = service.get_or_create_hospital(g.user)
    if hospital.status == HospitalStatus.SUSPENDED:
        raise ApiError("This hospital is suspended.", 409, "suspended")
    return hospital


@hospital_bp.post("/visits/<uuid:visit_id>/schedule")
def schedule_visit(visit_id):
    hospital = _visit_hospital()
    visit = _hospital_visit(hospital, visit_id)
    if visit.status not in OPEN_VISIT_STATUSES:
        raise ApiError("This visit is closed.", 409, "visit_closed")

    body = require_json_body()
    when = service.parse_datetime(body.get("scheduled_at"))
    if when <= clock_now():
        raise ApiError(
            "Choose a future date and time.", 400, "invalid_input",
            {"scheduled_at": "Choose a future date and time."},
        )
    place = str(body.get("place") or "").strip()
    if not 3 <= len(place) <= 200:
        raise ApiError(
            "Enter where the donor should come.", 400, "invalid_input",
            {"place": "Enter the room or the blood bank desk."},
        )

    visit.status = VisitStatus.SCHEDULED
    visit.scheduled_at = when
    visit.place = place
    notes = str(body.get("notes") or "").strip()
    visit.notes = notes[:500] or None
    # `when` keeps the offset the hospital sent, so the message shows the same
    # clock time as the page.
    notify_donor(
        visit.donor_id,
        "Donation time set",
        f"{hospital.name or 'The hospital'} set {when:%d %b %Y, %I:%M %p}. "
        f"Come to: {place}.",
    )
    db.session.commit()

    # Best effort: a SmartQueue outage never blocks the schedule action.
    token_number = smartqueue.create_visit_token(visit, hospital)
    if token_number:
        visit.queue_token = token_number
        db.session.commit()
    return jsonify(message="Visit scheduled. The donor was told.", visit=_visit_payload(visit))


@hospital_bp.post("/visits/<uuid:visit_id>/complete")
def complete_visit(visit_id):
    hospital = _visit_hospital()
    visit = _hospital_visit(hospital, visit_id)
    if visit.status != VisitStatus.SCHEDULED:
        raise ApiError("Only a scheduled visit can be completed.", 409, "visit_closed")

    moment = clock_now()
    visit.status = VisitStatus.COMPLETED
    visit.completed_at = moment

    # The visit is proof of a donation, so the donor's history moves with it.
    donor = visit.donor
    if donor is not None:
        donor.last_donation_date = moment.date()
        donor.donation_source = DonationSource.HOSPITAL
        from ..donor import service as donor_service
        from ..models.enums import Component

        donor_service.record_verified_donation(
            donor, hospital, Component.WHOLE_BLOOD, moment.date()
        )

    notify_donor(
        visit.donor_id,
        "Donation visit completed",
        "The hospital recorded your visit and your donation date.",
    )
    db.session.commit()
    smartqueue.close_visit_token(visit, "completed")
    return jsonify(message="Visit completed.", visit=_visit_payload(visit))


@hospital_bp.post("/visits/<uuid:visit_id>/cancel")
def cancel_visit(visit_id):
    hospital = _visit_hospital()
    visit = _hospital_visit(hospital, visit_id)
    if visit.status not in OPEN_VISIT_STATUSES:
        raise ApiError("This visit is already closed.", 409, "visit_closed")

    visit.status = VisitStatus.CANCELLED
    visit.cancelled_at = clock_now()
    notify_donor(visit.donor_id, "Donation visit cancelled", "The hospital cancelled your donation visit.")
    db.session.commit()
    smartqueue.close_visit_token(visit, "skipped")
    return jsonify(message="Visit cancelled.", visit=_visit_payload(visit))


# --- Donation camps ---------------------------------------------------------
@hospital_bp.get("/camps")
def list_hospital_camps():
    hospital = service.get_or_create_hospital(g.user)
    from ..models import DonationCamp

    rows = DonationCamp.query.filter_by(hospital_id=hospital.id).order_by(DonationCamp.starts_at.desc()).all()
    return jsonify(camps=[row.to_dict() for row in rows])


@hospital_bp.post("/camps")
def create_hospital_camp():
    hospital = service.get_or_create_hospital(g.user)
    if hospital.status != HospitalStatus.APPROVED:
        raise ApiError("Only an approved hospital can create camps.", 403, "hospital_not_approved")
    body = require_json_body()
    from ..community import service as community_service

    camp = community_service.create_camp(body, hospital=hospital, created_by=g.user)
    # Notify nearby donors (best effort).
    from ..notifications.service import notify_donor

    for donor, _distance in community_service.nearby_donors_for_camp(camp):
        notify_donor(
            donor.id,
            "New donation camp nearby",
            f"{hospital.name or 'A hospital'} is organising a donation camp: {camp.title}.",
        )
    db.session.commit()
    return jsonify(message="Camp created.", camp=camp.to_dict()), 201


@hospital_bp.put("/camps/<uuid:camp_id>")
def update_hospital_camp(camp_id):
    hospital = service.get_or_create_hospital(g.user)
    from ..models import DonationCamp

    camp = db.session.get(DonationCamp, camp_id)
    if camp is None or camp.hospital_id != hospital.id:
        raise ApiError("Camp not found.", 404, "not_found")
    body = require_json_body()
    from ..community import service as community_service

    updated = community_service.update_camp(camp, body)
    return jsonify(message="Camp updated.", camp=updated.to_dict())


@hospital_bp.post("/camps/<uuid:camp_id>/cancel")
def cancel_hospital_camp(camp_id):
    hospital = service.get_or_create_hospital(g.user)
    from ..models import DonationCamp

    camp = db.session.get(DonationCamp, camp_id)
    if camp is None or camp.hospital_id != hospital.id:
        raise ApiError("Camp not found.", 404, "not_found")
    from ..community import service as community_service
    from ..notifications.service import notify_donor
    from ..models.enums import CampRegistrationStatus

    community_service.cancel_camp(camp)
    for registration in camp.registrations:
        if registration.status == CampRegistrationStatus.REGISTERED:
            notify_donor(
                registration.donor_id,
                "Donation camp cancelled",
                f"The camp {camp.title} has been cancelled.",
            )
    db.session.commit()
    return jsonify(message="Camp cancelled.", camp=camp.to_dict())
