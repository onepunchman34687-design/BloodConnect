"""Community routes."""

from flask import g, jsonify, request

from ..common.errors import ApiError
from ..extensions import db
from ..models import AwarenessCampaign, DonationCamp, Hospital
from . import community_bp, service


@community_bp.get("/overview")
def overview():
    return jsonify(service.community_overview())


@community_bp.get("/camps")
def list_camps():
    filters = {
        "status": request.args.get("status"),
        "city": request.args.get("city"),
    }
    rows = service.list_camps(filters)
    registered = set()
    user = getattr(g, "user", None)
    if user is not None and getattr(user, "role", None) == "DONOR":
        from ..models import DonorProfile, CampRegistration
        from ..models.enums import CampRegistrationStatus

        profile = DonorProfile.query.filter_by(user_id=user.id).first()
        if profile is not None:
            regs = CampRegistration.query.filter_by(donor_id=profile.id, status=CampRegistrationStatus.REGISTERED).all()
            registered = {str(row.camp_id) for row in regs}
    payload = []
    for row in rows:
        item = row.to_dict()
        item["registered"] = str(row.id) in registered
        payload.append(item)
    return jsonify(camps=payload)


@community_bp.get("/camps/<uuid:camp_id>")
def get_camp(camp_id):
    camp = db.session.get(DonationCamp, camp_id)
    if camp is None:
        raise ApiError("Camp not found.", 404, "not_found")
    return jsonify(camp=camp.to_dict())


@community_bp.get("/campaigns")
def list_campaigns():
    rows = AwarenessCampaign.query.filter_by(status="PUBLISHED").order_by(
        AwarenessCampaign.starts_at.desc().nullslast(), AwarenessCampaign.created_at.desc()
    ).all()
    return jsonify(campaigns=[row.to_dict() for row in rows])


@community_bp.get("/hospitals")
def list_verified_hospitals():
    rows = Hospital.query.filter_by(status="APPROVED").order_by(Hospital.name).all()
    return jsonify(
        hospitals=[
            {
                "id": str(row.id),
                "name": row.name,
                "address": row.address,
                "phone": row.phone,
                "contact_email": row.contact_email,
                "latitude": float(row.latitude) if row.latitude is not None else None,
                "longitude": float(row.longitude) if row.longitude is not None else None,
                "blood_bank_floor": row.blood_bank_floor,
                "blood_bank_room": row.blood_bank_room,
                "blood_bank_bed": row.blood_bank_bed,
                "donation_days": row.donation_days,
                "donation_open_time": row.donation_open_time,
                "donation_close_time": row.donation_close_time,
            }
            for row in rows
        ]
    )


@community_bp.get("/requests/shareable")
def shareable_requests():
    return jsonify(requests=service.shareable_requests())


@community_bp.get("/request-map")
def request_map():
    filters = {
        "blood_group": request.args.get("blood_group"),
        "component": request.args.get("component"),
        "urgency": request.args.get("urgency"),
    }
    return jsonify(service.request_map_payload(filters))


@community_bp.get("/requests/<uuid:request_id>")
def public_request(request_id):
    payload = service.public_request(request_id)
    if payload is None:
        raise ApiError("Request not found or already closed.", 404, "not_found")
    return jsonify(request=payload)
