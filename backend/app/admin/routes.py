"""Administrator endpoints: hospital review, suspension, audit trail."""

import sqlalchemy as sa
from datetime import datetime

from flask import g, jsonify, request

from ..auth import service as auth_service
from ..auth.decorators import role_required
from ..common.audit import record_audit
from ..common.clock import now as clock_now
from ..common.errors import ApiError
from ..common.validation import require_json_body
from ..extensions import db
from ..matching import rules as matching_rules
from ..models import (
    AuditLog,
    BloodRequest,
    DonorResponse,
    Hospital,
    HospitalVerification,
    User,
)
from ..models.enums import HospitalStatus, RequestStatus, ResponseState
from ..notifications.service import expire_pending_for_request, notify_donor, notify_user
from ..requests import service as request_service
from ..requests.transitions import count_slots, transition
from . import admin_bp


def _hospital_or_404(hospital_id) -> Hospital:
    hospital = db.session.get(Hospital, hospital_id)
    if hospital is None:
        raise ApiError("Hospital not found.", 404, "not_found")
    return hospital


def _record_verification(hospital: Hospital, status: HospitalStatus, reason: str | None) -> None:
    db.session.add(
        HospitalVerification(
            hospital_id=hospital.id,
            status=status,
            reason=reason,
            actor_id=g.user.id,
        )
    )


@admin_bp.get("/hospitals")
def list_hospitals():
    status_filter = request.args.get("status")
    query = sa.select(Hospital).order_by(Hospital.submitted_at.desc().nullslast(), Hospital.created_at.desc())
    if status_filter:
        try:
            query = query.where(Hospital.status == HospitalStatus(status_filter.upper()))
        except ValueError:
            raise ApiError("Unknown status filter.", 400, "invalid_input") from None

    rows = db.session.scalars(query).all()
    return jsonify(
        hospitals=[
            {
                **hospital.to_dict(),
                "documents": [doc.to_dict() for doc in hospital_user_documents(hospital)],
                "user_email": hospital.user.email if hospital.user else None,
            }
            for hospital in rows
        ]
    )


def hospital_user_documents(hospital: Hospital):
    from ..models import HospitalDocument

    return db.session.scalars(
        sa.select(HospitalDocument)
        .where(HospitalDocument.hospital_id == hospital.id)
        .order_by(HospitalDocument.uploaded_at.desc())
    ).all()


@admin_bp.get("/hospitals/<uuid:hospital_id>/documents/<uuid:document_id>")
def download_document(hospital_id, document_id):
    from flask import send_file

    from ..common.storage import document_path
    from ..models import HospitalDocument

    hospital = _hospital_or_404(hospital_id)
    document = db.session.get(HospitalDocument, document_id)
    if document is None or document.hospital_id != hospital.id:
        raise ApiError("Document not found.", 404, "not_found")

    record_audit(
        "admin_document_download",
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


@admin_bp.post("/hospitals/<uuid:hospital_id>/approve")
def approve_hospital(hospital_id):
    hospital = _hospital_or_404(hospital_id)
    if hospital.status == HospitalStatus.APPROVED:
        raise ApiError("This hospital is already approved.", 409, "already_approved")
    if not hospital.is_complete:
        raise ApiError("The hospital profile is incomplete.", 409, "incomplete_profile")
    if not hospital_user_documents(hospital):
        raise ApiError("No licence document has been uploaded.", 409, "licence_required")

    hospital.status = HospitalStatus.APPROVED
    hospital.reviewed_at = clock_now()
    hospital.reviewed_by = g.user.id
    hospital.rejection_reason = None
    hospital.suspension_reason = None
    hospital.suspended_at = None
    _record_verification(hospital, HospitalStatus.APPROVED, None)
    record_audit(
        "hospital_approved",
        target_type="hospital",
        target_id=hospital.id,
        detail={"name": hospital.name},
    )
    notify_user(
        hospital.user_id,
        "Hospital approved",
        "Your hospital is verified. You can now create blood requests.",
    )
    db.session.commit()
    return jsonify(message="Hospital approved.", hospital=hospital.to_dict())


@admin_bp.post("/hospitals/<uuid:hospital_id>/reject")
def reject_hospital(hospital_id):
    hospital = _hospital_or_404(hospital_id)
    body = require_json_body()
    reason = str(body.get("reason") or "").strip()
    if len(reason) < 5:
        raise ApiError("Give a short reason for the rejection.", 400, "invalid_input")

    hospital.status = HospitalStatus.REJECTED
    hospital.reviewed_at = clock_now()
    hospital.reviewed_by = g.user.id
    hospital.rejection_reason = reason
    _record_verification(hospital, HospitalStatus.REJECTED, reason)
    record_audit(
        "hospital_rejected",
        target_type="hospital",
        target_id=hospital.id,
        detail={"reason": reason},
    )
    notify_user(
        hospital.user_id,
        "Hospital verification rejected",
        f"An administrator rejected your documents: {reason}",
    )
    db.session.commit()
    return jsonify(message="Hospital rejected.", hospital=hospital.to_dict())


@admin_bp.post("/hospitals/<uuid:hospital_id>/suspend")
def suspend_hospital(hospital_id):
    """Suspension takes effect on the server at once.

    New requests are blocked, sessions are revoked, active requests are
    cancelled, pending notification waves stop and affected donors are told.
    """
    hospital = _hospital_or_404(hospital_id)
    body = require_json_body()
    reason = str(body.get("reason") or "").strip()
    if len(reason) < 5:
        raise ApiError("Give a short reason for the suspension.", 400, "invalid_input")

    hospital.status = HospitalStatus.SUSPENDED
    hospital.suspended_at = clock_now()
    hospital.suspension_reason = reason
    hospital.reviewed_by = g.user.id
    _record_verification(hospital, HospitalStatus.SUSPENDED, reason)

    # Revoke every active session of the hospital account.
    hospital_user = db.session.get(User, hospital.user_id)
    if hospital_user is not None:
        hospital_user.revoke_sessions()

    cancelled = 0
    active_requests = db.session.scalars(
        sa.select(BloodRequest).where(
            BloodRequest.hospital_id == hospital.id,
            BloodRequest.status.notin_(
                [RequestStatus.FULFILLED, RequestStatus.CANCELLED, RequestStatus.EXPIRED]
            ),
        )
    ).all()

    for req in active_requests:
        if req.status == RequestStatus.NO_DONOR_FOUND:
            # No live donors to tell, but the request must not be mobilised again.
            req.next_wave_at = None
            continue
        transition(req, RequestStatus.CANCELLED, reason=f"Hospital suspended: {reason}", actor_user_id=g.user.id)
        expire_pending_for_request(req.id)
        cancelled += 1
        for response in db.session.scalars(
            sa.select(DonorResponse).where(DonorResponse.request_id == req.id)
        ).all():
            if response.state in {
                ResponseState.ALERTED,
                ResponseState.ACCEPTED,
                ResponseState.CONTACTED,
            }:
                notify_donor(
                    response.donor_id,
                    "Request cancelled",
                    "The hospital is no longer active on BloodConnect. "
                    "You do not need to go.",
                    request_id=req.id,
                )

    record_audit(
        "hospital_suspended",
        target_type="hospital",
        target_id=hospital.id,
        detail={"reason": reason, "cancelled_requests": cancelled},
    )
    db.session.commit()
    return jsonify(
        message="Hospital suspended. Sessions revoked and active requests cancelled.",
        hospital=hospital.to_dict(),
        cancelled_requests=cancelled,
    )


@admin_bp.get("/requests")
def list_requests():
    """Operational overview. Never includes donor contact details."""
    status_filter = request.args.get("status")
    query = sa.select(BloodRequest).order_by(BloodRequest.created_at.desc()).limit(200)
    if status_filter:
        try:
            query = query.where(BloodRequest.status == RequestStatus(status_filter.upper()))
        except ValueError:
            raise ApiError("Unknown status filter.", 400, "invalid_input") from None

    rows = db.session.scalars(query).all()
    return jsonify(
        requests=[
            {
                "id": str(row.id),
                "hospital_name": row.hospital.name if row.hospital else None,
                "blood_group": row.blood_group.value,
                "component": row.component.value,
                "urgency": row.urgency.value,
                "status": row.status.value,
                "acceptance_target": row.acceptance_target,
                "accepted": count_slots(row.id),
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "required_by": row.required_by.isoformat(),
            }
            for row in rows
        ]
    )


@admin_bp.get("/audit-logs")
def audit_logs():
    limit = min(int(request.args.get("limit", 100)), 500)
    rows = db.session.scalars(
        sa.select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    ).all()
    return jsonify(audit_logs=[row.to_dict() for row in rows])


@admin_bp.get("/matching")
def matching_state():
    return jsonify(matching=matching_rules.describe())


@admin_bp.post("/users/<uuid:user_id>/suspend")
def suspend_user(user_id):
    body = require_json_body()
    reason = str(body.get("reason") or "").strip()
    if len(reason) < 5:
        raise ApiError("Give a short reason for the suspension.", 400, "invalid_input")

    user = db.session.get(User, user_id)
    if user is None:
        raise ApiError("Account not found.", 404, "not_found")
    if user.role.value == "ADMIN":
        raise ApiError("An administrator account cannot be suspended here.", 409, "protected_account")

    auth_service.suspend_account(user, reason, actor_id=g.user.id)
    record_audit(
        "account_suspended",
        target_type="user",
        target_id=user.id,
        detail={"reason": reason},
    )
    db.session.commit()
    return jsonify(message="Account suspended and sessions revoked.")


# --- Awareness content management --------------------------------------------
@admin_bp.get("/awareness/articles")
def list_awareness_articles():
    from ..models import EducationalArticle

    rows = EducationalArticle.query.order_by(EducationalArticle.updated_at.desc()).all()
    return jsonify(articles=[row.to_dict() for row in rows])


@admin_bp.post("/awareness/articles")
def create_awareness_article():
    from ..awareness.service import create_article

    body = require_json_body()
    article = create_article(body, author_id=g.user.id)
    return jsonify(message="Article created.", article=article.to_dict()), 201


@admin_bp.put("/awareness/articles/<uuid:article_id>")
def update_awareness_article(article_id):
    from ..awareness.service import update_article
    from ..models import EducationalArticle

    article = db.session.get(EducationalArticle, article_id)
    if article is None:
        raise ApiError("Article not found.", 404, "not_found")
    body = require_json_body()
    updated = update_article(article, body)
    return jsonify(message="Article updated.", article=updated.to_dict())


@admin_bp.delete("/awareness/articles/<uuid:article_id>")
def delete_awareness_article(article_id):
    from ..models import EducationalArticle

    article = db.session.get(EducationalArticle, article_id)
    if article is None:
        raise ApiError("Article not found.", 404, "not_found")
    db.session.delete(article)
    db.session.commit()
    return jsonify(message="Article removed.")


# --- Community moderation ----------------------------------------------------
@admin_bp.get("/camps")
def list_admin_camps():
    from ..models import DonationCamp

    rows = DonationCamp.query.order_by(DonationCamp.starts_at.desc()).all()
    return jsonify(camps=[row.to_dict() for row in rows])


@admin_bp.post("/camps/<uuid:camp_id>/cancel")
def cancel_admin_camp(camp_id):
    from ..models import DonationCamp
    from ..community import service as community_service
    from ..notifications.service import notify_donor
    from ..models.enums import CampRegistrationStatus

    camp = db.session.get(DonationCamp, camp_id)
    if camp is None:
        raise ApiError("Camp not found.", 404, "not_found")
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


@admin_bp.get("/campaigns")
def list_admin_campaigns():
    from ..models import AwarenessCampaign

    rows = AwarenessCampaign.query.order_by(AwarenessCampaign.created_at.desc()).all()
    return jsonify(campaigns=[row.to_dict() for row in rows])


@admin_bp.post("/campaigns")
def create_admin_campaign():
    from ..community import service as community_service

    body = require_json_body()
    campaign = community_service.create_campaign(body, created_by=g.user)
    return jsonify(message="Campaign created.", campaign=campaign.to_dict()), 201


@admin_bp.put("/campaigns/<uuid:campaign_id>")
def update_admin_campaign(campaign_id):
    from ..models import AwarenessCampaign
    from ..community import service as community_service

    campaign = db.session.get(AwarenessCampaign, campaign_id)
    if campaign is None:
        raise ApiError("Campaign not found.", 404, "not_found")
    body = require_json_body()
    # Reuse create validation by updating fields manually.
    if "title" in body:
        campaign.title = str(body.get("title") or "").strip()
    if "body" in body:
        campaign.body = str(body.get("body") or "").strip()
    if "category" in body:
        campaign.category = str(body.get("category") or "awareness").strip()[:60] or "awareness"
    if "status" in body:
        from ..models.enums import CampaignStatus

        campaign.status = CampaignStatus(str(body.get("status")).upper())
    if "starts_at" in body:
        campaign.starts_at = None if body.get("starts_at") in (None, "") else datetime.fromisoformat(str(body.get("starts_at")).replace("Z", "+00:00"))
    if "ends_at" in body:
        campaign.ends_at = None if body.get("ends_at") in (None, "") else datetime.fromisoformat(str(body.get("ends_at")).replace("Z", "+00:00"))
    db.session.commit()
    return jsonify(message="Campaign updated.", campaign=campaign.to_dict())


@admin_bp.delete("/campaigns/<uuid:campaign_id>")
def delete_admin_campaign(campaign_id):
    from ..models import AwarenessCampaign

    campaign = db.session.get(AwarenessCampaign, campaign_id)
    if campaign is None:
        raise ApiError("Campaign not found.", 404, "not_found")
    db.session.delete(campaign)
    db.session.commit()
    return jsonify(message="Campaign removed.")
