"""Donor profile, consent and account rules (Phase 2).

Nothing here enables an alert. Alerts start only when the donor grants consent
and the profile is complete. Consent can be withdrawn at any time.
"""

import re
from datetime import date, datetime, timedelta, timezone

import sqlalchemy as sa

from ..common.audit import record_audit
from ..common.clock import now as clock_now
from ..common.errors import ApiError
from ..common.geo import round_coordinates
from ..extensions import db
from ..common.geo import haversine_km
from ..models import (
    BloodRequest,
    CampRegistration,
    ConsentRecord,
    DonationOutcome,
    DonationRecord,
    DonationVisit,
    DonorProfile,
    DonorResponse,
    Hospital,
    Notification,
    NotificationDelivery,
    NotificationSubscription,
    Role,
    User,
    UserStatus,
)
from ..models.enums import (
    OPEN_VISIT_STATUSES,
    BloodGroup,
    ConsentStatus,
    DeliveryStatus,
    DonationSource,
    HospitalStatus,
    ResponseState,
    VisitStatus,
)

NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'-]{1,119}$")
PHONE_RE = re.compile(r"^(?:\+?91)?([6-9]\d{9})$")

CONSENT_VERSION = "1.0"

CONSENT_TERMS = [
    "BloodConnect sends you a short alert when a verified hospital nearby needs donors.",
    "A hospital sees your name and phone number only after you accept its request.",
    "You choose your blood group and an approximate location. No exact address is stored.",
    "You can pause alerts, withdraw consent or delete your account at any time.",
    "Responding is always voluntary. Skipping a request has no penalty.",
    "BloodConnect never decides medical eligibility or blood compatibility. The hospital's "
    "blood bank screens every donor.",
]


def _as_date(value) -> date | None:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ApiError("Enter a valid date.", 400, "invalid_input") from None


def get_or_create_profile(user: User) -> DonorProfile:
    profile = db.session.scalar(
        db.select(DonorProfile).where(DonorProfile.user_id == user.id)
    )
    if profile is None:
        profile = DonorProfile(user_id=user.id, email=user.email)
        db.session.add(profile)
        db.session.commit()
    return profile


def profile_for_user(user: User) -> DonorProfile:
    profile = db.session.scalar(
        db.select(DonorProfile).where(DonorProfile.user_id == user.id)
    )
    if profile is None:
        raise ApiError("Donor profile not found.", 404, "not_found")
    return profile


def missing_fields(profile: DonorProfile) -> list[str]:
    missing = []
    if not profile.full_name:
        missing.append("full_name")
    if not profile.phone:
        missing.append("phone")
    if not profile.blood_group:
        missing.append("blood_group")
    if not profile.date_of_birth:
        missing.append("date_of_birth")
    if profile.latitude is None or profile.longitude is None:
        missing.append("location")
    return missing


def update_profile(profile: DonorProfile, data: dict) -> DonorProfile:
    full_name = str(data.get("full_name") or "").strip()
    if not NAME_RE.match(full_name):
        raise ApiError("Enter your full name.", 400, "invalid_input", {"full_name": "Enter your full name."})

    phone_raw = str(data.get("phone") or "").strip().replace(" ", "").replace("-", "")
    phone_match = PHONE_RE.match(phone_raw)
    if not phone_match:
        raise ApiError(
            "Enter a valid 10-digit Indian mobile number.",
            400,
            "invalid_input",
            {"phone": "Enter a valid 10-digit Indian mobile number."},
        )

    try:
        blood_group = BloodGroup(str(data.get("blood_group") or "").strip())
    except ValueError:
        raise ApiError(
            "Choose your blood group.", 400, "invalid_input", {"blood_group": "Choose your blood group."}
        ) from None

    date_of_birth = _as_date(data.get("date_of_birth"))
    if date_of_birth is None:
        raise ApiError("Enter your date of birth.", 400, "invalid_input", {"date_of_birth": "Enter your date of birth."})
    today = date.today()
    age = today.year - date_of_birth.year - ((today.month, today.day) < (date_of_birth.month, date_of_birth.day))
    if age < 18 or age > 65:
        raise ApiError(
            "BloodConnect matches donors aged 18 to 65.",
            400,
            "invalid_input",
            {"date_of_birth": "BloodConnect matches donors aged 18 to 65."},
        )

    try:
        latitude = float(data.get("latitude"))
        longitude = float(data.get("longitude"))
    except (TypeError, ValueError):
        raise ApiError(
            "Set an approximate location.", 400, "invalid_input", {"location": "Set an approximate location."}
        ) from None
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ApiError("Location is not valid.", 400, "invalid_input", {"location": "Location is not valid."})

    location_label = str(data.get("location_label") or "").strip()
    if len(location_label) < 2 or len(location_label) > 120:
        raise ApiError(
            "Add a short area name, for example a locality and city.",
            400,
            "invalid_input",
            {"location_label": "Add a short area name."},
        )

    rounded_lat, rounded_lon = round_coordinates(latitude, longitude)

    profile.full_name = full_name
    profile.phone = phone_match.group(1)
    profile.email = profile.user.email if profile.user else profile.email
    profile.blood_group = blood_group
    profile.date_of_birth = date_of_birth
    profile.latitude = rounded_lat
    profile.longitude = rounded_lon
    profile.location_label = location_label
    profile.updated_at = clock_now()
    db.session.commit()
    return profile


def set_donation_history(profile: DonorProfile, value) -> DonorProfile:
    last = _as_date(value)
    if last is not None:
        if last > date.today():
            raise ApiError("The last donation date cannot be in the future.", 400, "invalid_input")
        if last.year < 1970:
            raise ApiError("Enter a realistic last donation date.", 400, "invalid_input")
        profile.last_donation_date = last
        profile.donation_source = DonationSource.DONOR
    else:
        profile.last_donation_date = None
        profile.donation_source = DonationSource.UNKNOWN
    db.session.commit()
    return profile


def grant_consent(profile: DonorProfile, version: str = CONSENT_VERSION) -> DonorProfile:
    if version != CONSENT_VERSION:
        raise ApiError(
            "The consent terms changed. Reload the page and read them again.",
            409,
            "consent_version_mismatch",
        )
    missing = missing_fields(profile)
    if missing:
        raise ApiError(
            "Complete your donor profile before you turn on alerts.",
            409,
            "profile_incomplete",
            {field: "Required" for field in missing},
        )

    moment = clock_now()
    profile.consent_status = ConsentStatus.GRANTED
    profile.consent_at = moment
    profile.consent_version = version
    db.session.add(
        ConsentRecord(donor_id=profile.id, status=ConsentStatus.GRANTED, version=version)
    )
    db.session.commit()
    return profile


def withdraw_consent(profile: DonorProfile, actor_id=None) -> DonorProfile:
    """Stop matching and notifications at once, and keep an audit record."""
    profile.consent_status = ConsentStatus.WITHDRAWN
    profile.alerts_enabled = False
    profile.is_available = False
    db.session.add(
        ConsentRecord(
            donor_id=profile.id,
            status=ConsentStatus.WITHDRAWN,
            version=profile.consent_version or CONSENT_VERSION,
        )
    )
    record_audit(
        "donor_consent_withdrawn",
        target_type="donor_profile",
        target_id=profile.id,
        detail={"user_id": str(profile.user_id)},
        actor_user_id=actor_id,
    )
    db.session.commit()
    return profile


def set_availability(profile: DonorProfile, available: bool) -> DonorProfile:
    if available and not profile.has_consent:
        raise ApiError(
            "Accept the consent terms before you set yourself available.",
            409,
            "consent_required",
        )
    profile.is_available = bool(available)
    db.session.commit()
    return profile


def set_alerts(profile: DonorProfile, enabled: bool) -> DonorProfile:
    if enabled:
        if not profile.has_consent:
            raise ApiError(
                "Accept the consent terms before you turn on alerts.",
                409,
                "consent_required",
            )
        missing = missing_fields(profile)
        if missing:
            raise ApiError(
                "Complete your donor profile before you turn on alerts.",
                409,
                "profile_incomplete",
            )
    profile.alerts_enabled = bool(enabled)
    db.session.commit()
    return profile


def delete_account(user: User, profile: DonorProfile, password: str) -> None:
    """Delete a donor account and keep only pseudonymous operational history.

    Removed: direct identifiers, free-text notes, consent history, push
    subscriptions, camp registrations, self-reported donation records and the
    user's own inbox. Stopped: sessions, pending deliveries, open visits and
    open acceptances/alerts. Retained: the pseudonymous profile row (needed by
    audit/history foreign keys), verified donation records, request/match/
    response/outcome/contact-access history and audit logs.
    """
    if not user.check_password(password):
        raise ApiError("Password is incorrect.", 401, "invalid_credentials")

    from ..auth.service import mark_account_deleted
    from ..donor.responses import _resume_waves_if_possible
    from ..integrations import smartqueue
    from ..notifications.service import notify_user
    from ..requests.transitions import refresh_status_from_responses

    moment = clock_now()
    original_name = profile.full_name

    # Stop every pending external/in-app delivery for this donor.
    db.session.execute(
        sa.update(NotificationDelivery)
        .where(
            NotificationDelivery.donor_id == profile.id,
            NotificationDelivery.status.in_(
                [DeliveryStatus.PENDING, DeliveryStatus.PROCESSING]
            ),
        )
        .values(status=DeliveryStatus.EXPIRED)
    )

    # Remove device push subscriptions and the donor's own inbox.
    db.session.execute(
        sa.delete(NotificationSubscription).where(
            NotificationSubscription.donor_id == profile.id
        )
    )
    db.session.execute(
        sa.delete(Notification).where(Notification.user_id == user.id)
    )

    # Redact the donor's name from notifications already sent to other users.
    if original_name and original_name != "Deleted donor":
        rows = db.session.scalars(
            sa.select(Notification).where(
                sa.or_(
                    Notification.title.contains(original_name),
                    Notification.body.contains(original_name),
                )
            )
        ).all()
        for row in rows:
            row.title = row.title.replace(original_name, "A donor")
            row.body = row.body.replace(original_name, "Deleted donor")

    # Consent history is not needed after deletion; the profile records status.
    db.session.execute(
        sa.delete(ConsentRecord).where(ConsentRecord.donor_id == profile.id)
    )

    # Remove self-reported donation records; keep hospital-verified records
    # without free-text notes.
    db.session.execute(
        sa.delete(DonationRecord).where(
            DonationRecord.donor_id == profile.id,
            DonationRecord.verified.is_(False),
        )
    )
    db.session.execute(
        sa.update(DonationRecord)
        .where(DonationRecord.donor_id == profile.id)
        .values(notes=None)
    )

    # Cancel open visits, close their queue token, and clear free text/external
    # identifiers from all visit rows.
    visits = db.session.scalars(
        sa.select(DonationVisit).where(DonationVisit.donor_id == profile.id)
    ).all()
    for visit in visits:
        if visit.status in OPEN_VISIT_STATUSES:
            visit.status = VisitStatus.CANCELLED
            visit.cancelled_at = moment
            if visit.queue_token:
                smartqueue.close_visit_token(visit, "skipped")
        visit.notes = None
        visit.queue_token = None

    # Camp registrations are not needed for audited care history.
    db.session.execute(
        sa.delete(CampRegistration).where(CampRegistration.donor_id == profile.id)
    )

    # Keep outcome rows for audit, but remove free-text notes.
    db.session.execute(
        sa.update(DonationOutcome)
        .where(DonationOutcome.donor_id == profile.id)
        .values(notes=None)
    )

    # Stop open alerts/acceptances. A withdrawn slot reopens the request for
    # the same round, just like a donor withdrawal.
    reopened: dict = {}
    responses = db.session.scalars(
        sa.select(DonorResponse).where(DonorResponse.donor_id == profile.id)
    ).all()
    for response in responses:
        if response.state == ResponseState.ALERTED:
            response.state = ResponseState.DECLINED
            response.responded_at = response.responded_at or moment
        elif response.state in {ResponseState.ACCEPTED, ResponseState.CONTACTED}:
            request = db.session.get(BloodRequest, response.request_id)
            if request is not None and not request.is_final:
                response.state = ResponseState.WITHDRAWN
                response.responded_at = moment
                reopened[request.id] = request
                from ..common.audit import record_request_event

                record_request_event(
                    request.id,
                    "donor_account_deleted",
                    detail={"donor_id": str(profile.id)},
                    actor_user_id=user.id,
                )
    db.session.flush()

    for request in reopened.values():
        refresh_status_from_responses(request, actor_user_id=user.id)
        _resume_waves_if_possible(request, user.id)
        hospital = db.session.get(Hospital, request.hospital_id)
        if hospital is not None and hospital.user_id:
            notify_user(
                hospital.user_id,
                "A donor withdrew",
                "A donor withdrew from your request.",
                request_id=request.id,
            )

    # Anonymise the profile but keep the row for history foreign keys.
    profile.full_name = "Deleted donor"
    profile.phone = None
    profile.email = None
    profile.blood_group = None
    profile.latitude = None
    profile.longitude = None
    profile.location_label = None
    profile.date_of_birth = None
    profile.last_donation_date = None
    profile.donation_source = DonationSource.UNKNOWN
    profile.is_available = False
    profile.alerts_enabled = False
    profile.consent_status = ConsentStatus.WITHDRAWN
    profile.consent_at = None
    profile.consent_version = None
    profile.updated_at = moment

    # Scrub the login account and revoke all sessions in the same transaction.
    user.email = f"deleted-{user.id}@invalid.local"
    mark_account_deleted(user, commit=False)

    record_audit(
        "donor_account_deleted",
        target_type="donor_profile",
        target_id=profile.id,
        detail={"user_id": str(user.id), "withdrawn_requests": len(reopened)},
        actor_user_id=user.id,
    )
    db.session.commit()


def consent_payload(profile: DonorProfile) -> dict:
    return {
        "status": profile.consent_status.value,
        "consent_at": profile.consent_at.isoformat() if profile.consent_at else None,
        "stored_version": profile.consent_version,
        "current_version": CONSENT_VERSION,
        "terms": CONSENT_TERMS,
        "missing_fields": missing_fields(profile),
    }


def approved_hospitals(profile: DonorProfile) -> list[dict]:
    """Approved hospitals with distance from the donor and any open visit."""
    rows = db.session.scalars(
        sa.select(Hospital)
        .where(Hospital.status == HospitalStatus.APPROVED)
        .order_by(Hospital.name)
    ).all()
    open_visits: dict[str, dict] = {}
    for visit in db.session.scalars(
        sa.select(DonationVisit)
        .where(DonationVisit.donor_id == profile.id)
        .order_by(DonationVisit.created_at.desc())
    ).all():
        if visit.status in OPEN_VISIT_STATUSES and str(visit.hospital_id) not in open_visits:
            open_visits[str(visit.hospital_id)] = visit.to_dict()

    hospitals = []
    for row in rows:
        distance = None
        if (
            profile.latitude is not None
            and profile.longitude is not None
            and row.latitude is not None
            and row.longitude is not None
        ):
            distance = round(
                haversine_km(
                    float(profile.latitude),
                    float(profile.longitude),
                    float(row.latitude),
                    float(row.longitude),
                ),
                2,
            )
        hospitals.append(
            {
                "id": str(row.id),
                "name": row.name,
                "address": row.address,
                "phone": row.phone,
                "arrival_instructions": row.arrival_instructions,
                "blood_bank_floor": row.blood_bank_floor,
                "blood_bank_room": row.blood_bank_room,
                "blood_bank_bed": row.blood_bank_bed,
                "donation_days": row.donation_days,
                "donation_open_time": row.donation_open_time,
                "donation_close_time": row.donation_close_time,
                "distance_km": distance,
                "is_nearby": distance is not None and distance <= 25,
                "open_visit": open_visits.get(str(row.id)),
            }
        )
    hospitals.sort(key=lambda item: (item["distance_km"] is None, item["distance_km"] or 0, item["name"] or ""))
    return hospitals


def visits_for(profile: DonorProfile) -> list[DonationVisit]:
    return db.session.scalars(
        sa.select(DonationVisit)
        .where(DonationVisit.donor_id == profile.id)
        .order_by(DonationVisit.created_at.desc())
    ).all()


IST = timezone(timedelta(hours=5, minutes=30))


def visit_place(hospital: Hospital) -> str:
    """Where the donor should go inside the hospital blood bank."""
    parts = [part for part in (hospital.blood_bank_bed, hospital.blood_bank_room, hospital.blood_bank_floor) if part]
    if parts:
        place = ", ".join(parts)
    elif hospital.arrival_instructions:
        place = hospital.arrival_instructions
    elif hospital.name:
        place = f"{hospital.name} blood bank"
    else:
        place = "Blood bank"
    return place[:200]


def parse_visit_time(value) -> datetime:
    """Parse a donor-chosen date and time. Naive values are treated as UTC."""
    try:
        parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise ApiError(
            "Choose a valid date and time.", 400, "invalid_input",
            {"scheduled_at": "Choose a valid date and time."},
        ) from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def default_visit_slot(hospital: Hospital) -> tuple[datetime, str]:
    """Default visit time and place: next day at 10:00 AM IST, at the blood bank."""
    ist_now = clock_now().astimezone(IST)
    day = (ist_now + timedelta(days=1)).date()
    when = datetime(day.year, day.month, day.day, 10, 0, tzinfo=IST)
    return when, visit_place(hospital)


def create_visit(
    profile: DonorProfile,
    hospital_id,
    scheduled_at=None,
    notes=None,
) -> DonationVisit:
    """A donor books an approved hospital for a blood donation visit.

    The donor can choose a future date and time, like an appointment. When no
    time is sent, the visit gets a default slot (next day, 10:00 AM IST). The
    hospital can change the time or place later. BloodConnect never checks
    medical eligibility; the hospital blood bank screens every donor.
    """
    from ..integrations import smartqueue
    from ..notifications.service import notify_donor, notify_user

    if not profile.has_consent:
        raise ApiError(
            "Accept the consent terms before you ask a hospital to donate.",
            409,
            "consent_required",
        )
    if missing_fields(profile):
        raise ApiError("Complete your donor profile first.", 409, "profile_incomplete")

    hospital = db.session.get(Hospital, hospital_id)
    if hospital is None or hospital.status != HospitalStatus.APPROVED:
        raise ApiError("Hospital not found.", 404, "not_found")

    chosen = None
    if scheduled_at not in (None, ""):
        chosen = parse_visit_time(scheduled_at)
        if chosen <= clock_now():
            raise ApiError(
                "Choose a future date and time.", 400, "invalid_input",
                {"scheduled_at": "Choose a future date and time."},
            )

    existing = db.session.scalar(
        sa.select(DonationVisit).where(
            DonationVisit.donor_id == profile.id,
            DonationVisit.hospital_id == hospital.id,
            DonationVisit.status.in_(list(OPEN_VISIT_STATUSES)),
        )
    )
    if existing is not None:
        raise ApiError("You already asked this hospital.", 409, "duplicate_visit")

    if chosen is not None:
        when, place = chosen, visit_place(hospital)
    else:
        when, place = default_visit_slot(hospital)
    note_text = str(notes or "").strip()[:500] or None
    visit = DonationVisit(
        donor_id=profile.id,
        hospital_id=hospital.id,
        status=VisitStatus.SCHEDULED,
        scheduled_at=when,
        place=place,
        notes=note_text,
    )
    db.session.add(visit)
    notify_user(
        hospital.user_id,
        "New donation visit booked",
        f"{profile.full_name} ({profile.blood_group.value if profile.blood_group else 'group unknown'}) "
        f"booked a donation visit for {when:%d %b %Y, %I:%M %p}. "
        "Change the time or place if needed.",
    )
    notify_donor(
        profile.id,
        "Donation visit booked",
        f"{hospital.name or 'The hospital'} booked you for {when:%d %b %Y, %I:%M %p}. "
        f"Come to: {place}.",
    )
    db.session.commit()

    # Best effort: the donor gets a queue token right away when SmartQueue is up.
    token_number = smartqueue.create_visit_token(visit, hospital)
    if token_number:
        visit.queue_token = token_number
        db.session.commit()
    return visit


def cancel_visit(profile: DonorProfile, visit_id) -> DonationVisit:
    """The donor cancels an open visit."""
    from ..notifications.service import notify_user

    visit = db.session.scalar(
        sa.select(DonationVisit).where(
            DonationVisit.id == visit_id, DonationVisit.donor_id == profile.id
        )
    )
    if visit is None:
        raise ApiError("Visit not found.", 404, "not_found")
    if visit.status not in OPEN_VISIT_STATUSES:
        raise ApiError("This visit is already closed.", 409, "visit_closed")

    visit.status = VisitStatus.CANCELLED
    visit.cancelled_at = clock_now()
    notify_user(
        visit.hospital.user_id,
        "Donation visit cancelled",
        f"{profile.full_name or 'A donor'} cancelled the donation visit.",
    )
    db.session.commit()
    from ..integrations import smartqueue

    smartqueue.close_visit_token(visit, "skipped")
    return visit


def _as_component(value):
    from ..models.enums import Component

    try:
        return Component(str(value).strip().upper())
    except ValueError:
        raise ApiError("Choose a blood component.", 400, "invalid_input") from None


def list_donation_records(profile):
    return db.session.scalars(
        sa.select(DonationRecord)
        .where(DonationRecord.donor_id == profile.id)
        .order_by(DonationRecord.donated_on.desc(), DonationRecord.created_at.desc())
    ).all()


def create_donation_record(profile, data):
    donated_on = _as_date(data.get("donated_on"))
    if donated_on is None:
        raise ApiError("Enter the donation date.", 400, "invalid_input")
    if donated_on > date.today():
        raise ApiError("The donation date cannot be in the future.", 400, "invalid_input")
    component = _as_component(data.get("component"))
    hospital_name = str(data.get("hospital_name") or "").strip() or None
    notes = str(data.get("notes") or "").strip() or None
    if notes and len(notes) > 500:
        notes = notes[:500]

    record = DonationRecord(
        donor_id=profile.id,
        donated_on=donated_on,
        component=component,
        hospital_name=hospital_name,
        verified=False,
        source=DonationSource.DONOR,
        notes=notes,
    )
    db.session.add(record)
    db.session.commit()
    return record


def update_donation_record(profile, record_id, data):
    record = db.session.scalar(
        sa.select(DonationRecord).where(
            DonationRecord.id == record_id, DonationRecord.donor_id == profile.id
        )
    )
    if record is None:
        raise ApiError("Donation record not found.", 404, "not_found")
    if record.verified:
        raise ApiError("A verified record cannot be changed.", 409, "verified_record")

    if "donated_on" in data:
        donated_on = _as_date(data.get("donated_on"))
        if donated_on is None or donated_on > date.today():
            raise ApiError("Enter a valid donation date.", 400, "invalid_input")
        record.donated_on = donated_on
    if "component" in data:
        record.component = _as_component(data.get("component"))
    if "hospital_name" in data:
        record.hospital_name = str(data.get("hospital_name") or "").strip() or None
    if "notes" in data:
        notes = str(data.get("notes") or "").strip() or None
        record.notes = notes[:500] if notes else None
    db.session.commit()
    return record


def delete_donation_record(profile, record_id):
    record = db.session.scalar(
        sa.select(DonationRecord).where(
            DonationRecord.id == record_id, DonationRecord.donor_id == profile.id
        )
    )
    if record is None:
        raise ApiError("Donation record not found.", 404, "not_found")
    if record.verified:
        raise ApiError("A verified record cannot be removed.", 409, "verified_record")
    db.session.delete(record)
    db.session.commit()


def donation_record_stats(profile):
    records = list_donation_records(profile)
    total = len(records)
    verified = sum(1 for row in records if row.verified)
    most_recent = records[0].donated_on.isoformat() if records else None
    milestones = [
        {"code": "first_recorded_donation", "label": "First recorded donation", "achieved": total >= 1},
        {"code": "community_supporter", "label": "Community supporter", "achieved": total >= 3},
        {"code": "regular_donor", "label": "Regular donor", "achieved": total >= 5},
        {
            "code": "awareness_advocate",
            "label": "Awareness advocate",
            "achieved": profile.consent_status.value == "GRANTED" and profile.alerts_enabled,
        },
    ]
    return {
        "total": total,
        "verified": verified,
        "self_reported": total - verified,
        "most_recent": most_recent,
        "milestones": milestones,
    }


def record_verified_donation(profile, hospital, component, donated_on=None):
    from ..models.enums import Component

    component = component if isinstance(component, Component) else _as_component(component)
    moment = donated_on or date.today()
    existing = db.session.scalar(
        sa.select(DonationRecord).where(
            DonationRecord.donor_id == profile.id,
            DonationRecord.donated_on == moment,
            DonationRecord.hospital_id == hospital.id,
            DonationRecord.component == component,
            DonationRecord.verified.is_(True),
        )
    )
    if existing is not None:
        return existing
    record = DonationRecord(
        donor_id=profile.id,
        donated_on=moment,
        component=component,
        hospital_id=hospital.id,
        hospital_name=hospital.name,
        verified=True,
        source=DonationSource.HOSPITAL,
        verified_at=clock_now(),
    )
    db.session.add(record)
    from ..notifications.service import notify_donor

    notify_donor(
        profile.id,
        "Donation record verified",
        "A hospital recorded your donation. Your donation history now includes a verified record.",
    )
    return record
