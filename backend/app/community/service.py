"""Community feature helpers."""

import math
from datetime import datetime, timezone

import sqlalchemy as sa

from ..common.clock import now as clock_now
from ..common.errors import ApiError
from ..common.geo import haversine_km
from ..extensions import db
from ..models import AwarenessCampaign, CampRegistration, DonationCamp, Hospital, User
from ..models.enums import (
    FINAL_REQUEST_STATUSES,
    CampStatus,
    CampaignStatus,
    HospitalStatus,
)


def _as_dt(value) -> datetime:
    if value in (None, ""):
        raise ApiError("Choose a date and time.", 400, "invalid_input")
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        raise ApiError("Choose a valid date and time.", 400, "invalid_input") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def create_camp(data: dict, hospital=None, created_by=None) -> DonationCamp:
    title = str(data.get("title") or "").strip()
    if not 3 <= len(title) <= 160:
        raise ApiError("Enter a camp title.", 400, "invalid_input")
    venue = str(data.get("venue") or "").strip()
    if not 3 <= len(venue) <= 200:
        raise ApiError("Enter the camp venue.", 400, "invalid_input")
    starts_at = _as_dt(data.get("starts_at"))
    ends_at = _as_dt(data.get("ends_at"))
    if ends_at <= starts_at:
        raise ApiError("The end time must be after the start time.", 400, "invalid_input")
    if starts_at < clock_now():
        raise ApiError("The camp must start in the future.", 400, "invalid_input")

    latitude = data.get("latitude")
    longitude = data.get("longitude")
    try:
        latitude = float(latitude) if latitude not in (None, "") else None
        longitude = float(longitude) if longitude not in (None, "") else None
    except (TypeError, ValueError):
        raise ApiError("Location is not valid.", 400, "invalid_input") from None

    capacity = data.get("capacity")
    if capacity not in (None, ""):
        try:
            capacity = int(capacity)
        except (TypeError, ValueError):
            raise ApiError("Capacity must be a whole number.", 400, "invalid_input") from None
        if capacity < 1:
            raise ApiError("Capacity must be at least 1.", 400, "invalid_input")

    camp = DonationCamp(
        hospital_id=hospital.id if hospital else data.get("hospital_id"),
        created_by_user_id=created_by.id if created_by else None,
        title=title,
        description=str(data.get("description") or "").strip() or None,
        venue=venue,
        address=str(data.get("address") or "").strip() or None,
        latitude=latitude,
        longitude=longitude,
        starts_at=starts_at,
        ends_at=ends_at,
        contact_name=str(data.get("contact_name") or "").strip() or None,
        contact_phone=str(data.get("contact_phone") or "").strip() or None,
        contact_email=str(data.get("contact_email") or "").strip() or None,
        capacity=capacity,
    )
    db.session.add(camp)
    db.session.commit()
    return camp


def update_camp(camp: DonationCamp, data: dict) -> DonationCamp:
    if "title" in data:
        title = str(data.get("title") or "").strip()
        if not 3 <= len(title) <= 160:
            raise ApiError("Enter a camp title.", 400, "invalid_input")
        camp.title = title
    if "description" in data:
        camp.description = str(data.get("description") or "").strip() or None
    if "venue" in data:
        venue = str(data.get("venue") or "").strip()
        if not 3 <= len(venue) <= 200:
            raise ApiError("Enter the camp venue.", 400, "invalid_input")
        camp.venue = venue
    if "address" in data:
        camp.address = str(data.get("address") or "").strip() or None
    if "starts_at" in data:
        camp.starts_at = _as_dt(data.get("starts_at"))
    if "ends_at" in data:
        camp.ends_at = _as_dt(data.get("ends_at"))
    if camp.ends_at <= camp.starts_at:
        raise ApiError("The end time must be after the start time.", 400, "invalid_input")
    if "contact_name" in data:
        camp.contact_name = str(data.get("contact_name") or "").strip() or None
    if "contact_phone" in data:
        camp.contact_phone = str(data.get("contact_phone") or "").strip() or None
    if "contact_email" in data:
        camp.contact_email = str(data.get("contact_email") or "").strip() or None
    if "capacity" in data:
        capacity = data.get("capacity")
        if capacity in (None, ""):
            camp.capacity = None
        else:
            try:
                capacity = int(capacity)
            except (TypeError, ValueError):
                raise ApiError("Capacity must be a whole number.", 400, "invalid_input") from None
            if capacity < 1:
                raise ApiError("Capacity must be at least 1.", 400, "invalid_input")
            camp.capacity = capacity
    db.session.commit()
    return camp


def cancel_camp(camp: DonationCamp) -> DonationCamp:
    camp.status = CampStatus.CANCELLED
    db.session.commit()
    return camp


def list_camps(filters: dict) -> list[DonationCamp]:
    query = DonationCamp.query
    status = filters.get("status")
    if status:
        # Status filtering is applied after effective status calculation in Python.
        pass
    blood_group = filters.get("blood_group")
    city = str(filters.get("city") or "").strip().lower()
    rows = query.order_by(DonationCamp.starts_at.asc()).all()
    if city:
        rows = [row for row in rows if city in (row.address or "").lower() or city in (row.venue or "").lower()]
    if status:
        rows = [row for row in rows if row.effective_status().lower() == str(status).lower()]
    return rows


def register_donor(camp: DonationCamp, donor) -> CampRegistration:
    from ..models.enums import CampRegistrationStatus

    if camp.effective_status() in {"COMPLETED", "CANCELLED"}:
        raise ApiError("This camp is no longer open for registration.", 409, "camp_closed")
    existing = db.session.scalar(
        sa.select(CampRegistration).where(
            CampRegistration.camp_id == camp.id, CampRegistration.donor_id == donor.id
        )
    )
    if existing is not None and existing.status == CampRegistrationStatus.REGISTERED:
        raise ApiError("You are already registered for this camp.", 409, "already_registered")
    if camp.capacity is not None:
        registered = sum(
            1 for row in camp.registrations if row.status == CampRegistrationStatus.REGISTERED
        )
        if registered >= camp.capacity:
            raise ApiError("This camp is full.", 409, "camp_full")
    if existing is None:
        registration = CampRegistration(camp_id=camp.id, donor_id=donor.id)
        db.session.add(registration)
    else:
        existing.status = CampRegistrationStatus.REGISTERED
        registration = existing
    db.session.commit()
    return registration


def cancel_registration(camp: DonationCamp, donor) -> CampRegistration:
    from ..models.enums import CampRegistrationStatus

    registration = db.session.scalar(
        sa.select(CampRegistration).where(
            CampRegistration.camp_id == camp.id, CampRegistration.donor_id == donor.id
        )
    )
    if registration is None or registration.status != CampRegistrationStatus.REGISTERED:
        raise ApiError("You are not registered for this camp.", 404, "not_found")
    registration.status = CampRegistrationStatus.CANCELLED
    db.session.commit()
    return registration


def create_campaign(data: dict, created_by=None, hospital=None) -> AwarenessCampaign:
    title = str(data.get("title") or "").strip()
    if not 3 <= len(title) <= 200:
        raise ApiError("Enter a campaign title.", 400, "invalid_input")
    body = str(data.get("body") or "").strip()
    if len(body) < 10:
        raise ApiError("Enter the campaign body.", 400, "invalid_input")
    campaign = AwarenessCampaign(
        title=title,
        body=body,
        category=str(data.get("category") or "awareness").strip()[:60] or "awareness",
        starts_at=_as_dt(data.get("starts_at")) if data.get("starts_at") not in (None, "") else None,
        ends_at=_as_dt(data.get("ends_at")) if data.get("ends_at") not in (None, "") else None,
        status=CampaignStatus(str(data.get("status") or "DRAFT").upper()),
        created_by_user_id=created_by.id if created_by else None,
        hospital_id=hospital.id if hospital else None,
    )
    db.session.add(campaign)
    db.session.commit()
    return campaign


def _safe_hospital(hospital) -> dict | None:
    if hospital is None:
        return None
    return {
        "id": str(hospital.id),
        "name": hospital.name,
        "address": hospital.address,
        "phone": hospital.phone,
        "blood_bank_floor": hospital.blood_bank_floor,
        "blood_bank_room": hospital.blood_bank_room,
        "blood_bank_bed": hospital.blood_bank_bed,
        "donation_days": hospital.donation_days,
        "donation_open_time": hospital.donation_open_time,
        "donation_close_time": hospital.donation_close_time,
    }


def shareable_requests() -> list[dict]:
    from ..models import BloodRequest

    rows = BloodRequest.query.order_by(BloodRequest.created_at.desc()).limit(50).all()
    result = []
    for row in rows:
        if row.is_final:
            continue
        result.append(
            {
                "id": str(row.id),
                "blood_group": row.blood_group.value,
                "component": row.component.value,
                "urgency": row.urgency.value,
                "status": row.status.value,
                "required_by": row.required_by.isoformat(),
                "hospital": _safe_hospital(row.hospital),
                "link": f"/requests/{row.id}",
            }
        )
    return result


def community_overview() -> dict:
    """Aggregate, non-identifying activity counts for the public community page."""
    from ..models import BloodRequest

    moment = clock_now()
    verified_hospitals = int(
        db.session.scalar(
            sa.select(sa.func.count())
            .select_from(Hospital)
            .where(Hospital.status == HospitalStatus.APPROVED)
        )
        or 0
    )
    active_requests = int(
        db.session.scalar(
            sa.select(sa.func.count())
            .select_from(BloodRequest)
            .where(BloodRequest.status.notin_(list(FINAL_REQUEST_STATUSES)))
        )
        or 0
    )
    upcoming_camps = int(
        db.session.scalar(
            sa.select(sa.func.count())
            .select_from(DonationCamp)
            .where(
                DonationCamp.status != CampStatus.CANCELLED,
                DonationCamp.ends_at >= moment,
            )
        )
        or 0
    )
    published_campaigns = int(
        db.session.scalar(
            sa.select(sa.func.count())
            .select_from(AwarenessCampaign)
            .where(AwarenessCampaign.status == CampaignStatus.PUBLISHED)
        )
        or 0
    )
    return {
        "verified_hospitals": verified_hospitals,
        "active_requests": active_requests,
        "upcoming_camps": upcoming_camps,
        "published_campaigns": published_campaigns,
        "note": (
            "Aggregate counts only. No donor, patient, contact or medical details "
            "are included."
        ),
    }


def request_map_payload(filters: dict | None = None) -> dict:
    """Privacy-safe map data: approved hospitals and active requests only.

    No patient reference, requisition, donor contact or exact donor location is
    returned. Coordinates are stored rounded to about 1 km.
    """
    from ..models import BloodRequest

    filters = filters or {}
    blood_group = str(filters.get("blood_group") or "").strip()
    component = str(filters.get("component") or "").strip()
    urgency = str(filters.get("urgency") or "").strip()

    hospitals = Hospital.query.filter_by(status="APPROVED").order_by(Hospital.name).all()
    hospital_payload = []
    for row in hospitals:
        hospital_payload.append(
            {
                **_safe_hospital(row),
                "latitude": round(float(row.latitude), 2) if row.latitude is not None else None,
                "longitude": round(float(row.longitude), 2) if row.longitude is not None else None,
            }
        )

    rows = BloodRequest.query.order_by(BloodRequest.required_by.asc()).all()
    requests_payload = []
    for row in rows:
        if row.is_final:
            continue
        if blood_group and row.blood_group.value != blood_group:
            continue
        if component and row.component.value != component:
            continue
        if urgency and row.urgency.value != urgency:
            continue
        hospital = row.hospital
        if hospital is None or hospital.latitude is None or hospital.longitude is None:
            continue
        requests_payload.append(
            {
                "id": str(row.id),
                "blood_group": row.blood_group.value,
                "component": row.component.value,
                "urgency": row.urgency.value,
                "status": row.status.value,
                "required_by": row.required_by.isoformat(),
                "units_required": row.units_required,
                "hospital": {
                    "id": str(hospital.id),
                    "name": hospital.name,
                    "address": hospital.address,
                    "phone": hospital.phone,
                    "latitude": round(float(hospital.latitude), 2),
                    "longitude": round(float(hospital.longitude), 2),
                },
                "link": f"/requests/{row.id}",
            }
        )

    return {
        "requests": requests_payload,
        "hospitals": hospital_payload,
        "filters": {
            "blood_group": blood_group or None,
            "component": component or None,
            "urgency": urgency or None,
        },
        "privacy_note": (
            "Map markers use approximate hospital locations rounded to about 1 km. "
            "Donor and patient details are not shown. Location and distance are not "
            "medical compatibility or eligibility."
        ),
    }


def public_request(request_id) -> dict | None:
    from ..models import BloodRequest

    row = db.session.get(BloodRequest, request_id)
    if row is None or row.is_final:
        return None
    return {
        "id": str(row.id),
        "blood_group": row.blood_group.value,
        "component": row.component.value,
        "urgency": row.urgency.value,
        "status": row.status.value,
        "units_required": row.units_required,
        "required_by": row.required_by.isoformat(),
        "hospital": _safe_hospital(row.hospital),
        "privacy_note": "This page shows hospital and request details only. Patient and donor information stays private.",
    }


def nearby_donors_for_camp(camp: DonationCamp):
    from ..models import DonorProfile, User, UserStatus
    from ..models.enums import ConsentStatus

    if camp.latitude is None or camp.longitude is None:
        return []
    donors = db.session.scalars(
        sa.select(DonorProfile)
        .join(User, User.id == DonorProfile.user_id)
        .where(
            User.status == UserStatus.ACTIVE,
            DonorProfile.consent_status == ConsentStatus.GRANTED,
            DonorProfile.alerts_enabled.is_(True),
            DonorProfile.latitude.isnot(None),
            DonorProfile.longitude.isnot(None),
        )
    ).all()
    nearby = []
    for donor in donors:
        distance = haversine_km(
            float(camp.latitude), float(camp.longitude), float(donor.latitude), float(donor.longitude)
        )
        if distance <= 50:
            nearby.append((donor, distance))
    return nearby
