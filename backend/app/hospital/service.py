"""Hospital profile rules (Phase 3).

A hospital user always has exactly one hospital row. Documents are stored with
random names in a private folder and every download is authorised.
"""

import re
from datetime import datetime, timezone

import sqlalchemy as sa

from ..common.audit import record_audit
from ..common.clock import now as clock_now
from ..common.errors import ApiError
from ..common.geo import round_coordinates
from ..common.storage import delete_document, sanitize_original_name, save_document
from ..common.validation import validate_email
from ..extensions import db
from ..models import Hospital, HospitalBloodStock, HospitalDocument
from ..models.enums import BloodGroup, DocumentType, HospitalStatus

PHONE_RE = re.compile(r"^\+?[0-9][0-9 -]{6,18}$")
TIME_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")

BLOOD_BANK_FLOORS = (
    "Ground floor",
    "First floor",
    "Second floor",
    "Third floor",
    "Fourth floor",
    "Fifth floor",
)


def _blood_bank_location(data: dict) -> tuple[str | None, str | None, str | None]:
    """Check the floor, room and bed number of the blood bank.

    Ground to Fourth floor use room numbers 1 to 50. The Fifth floor uses
    room numbers 41 to 55.
    """
    raw_floor = str(data.get("blood_bank_floor") or "").strip()
    raw_room = str(data.get("blood_bank_room") or "").strip()
    raw_bed = str(data.get("blood_bank_bed") or "").strip()

    floor = None
    if raw_floor:
        floor = next(
            (name for name in BLOOD_BANK_FLOORS if name.lower() == raw_floor.lower()), None
        )
        if floor is None:
            raise ApiError(
                "Choose the blood bank floor from Ground floor to Fifth floor.",
                400,
                "invalid_input",
                {
                    "blood_bank_floor": "Choose Ground floor, First floor, Second floor, "
                    "Third floor, Fourth floor or Fifth floor."
                },
            )

    room = None
    if raw_room:
        match = re.fullmatch(r"(?:room\s*)?(\d{1,2})", raw_room, flags=re.IGNORECASE)
        if match is None:
            raise ApiError(
                "Enter the blood bank room number.",
                400,
                "invalid_input",
                {"blood_bank_room": "Enter a room number, for example 12."},
            )
        if floor is None:
            raise ApiError(
                "Choose the blood bank floor first.",
                400,
                "invalid_input",
                {"blood_bank_floor": "Choose the blood bank floor."},
            )
        number = int(match.group(1))
        low, high = (41, 55) if floor == "Fifth floor" else (1, 50)
        if not low <= number <= high:
            message = f"On the {floor}, use room numbers {low} to {high}."
            raise ApiError(
                message, 400, "invalid_input", {"blood_bank_room": message}
            )
        room = f"Room {number}"

    bed = None
    if raw_bed:
        match = re.fullmatch(r"(?:bed\s*)?([A-Za-z0-9-]{1,10})", raw_bed, flags=re.IGNORECASE)
        if match is None:
            raise ApiError(
                "Enter the blood bank bed number.",
                400,
                "invalid_input",
                {"blood_bank_bed": "Enter a bed number, for example Bed 4."},
            )
        if floor is None or room is None:
            raise ApiError(
                "Choose the blood bank floor and room first.",
                400,
                "invalid_input",
                {"blood_bank_room": "Choose the blood bank floor and room first."},
            )
        bed = f"Bed {match.group(1)}"

    return floor, room, bed


def _donation_timing(data: dict) -> tuple[str | None, str | None, str | None]:
    days = str(data.get("donation_days") or "").strip()[:100] or None
    open_time = str(data.get("donation_open_time") or "").strip() or None
    close_time = str(data.get("donation_close_time") or "").strip() or None
    if (open_time is None) != (close_time is None):
        raise ApiError(
            "Enter both opening and closing times.",
            400,
            "invalid_input",
            {"donation_open_time": "Enter both opening and closing times."},
        )
    for label, value in (("opening", open_time), ("closing", close_time)):
        if value is not None and not TIME_RE.match(value):
            raise ApiError(
                f"Enter the {label} time as HH:MM.",
                400,
                "invalid_input",
                {"donation_open_time" if label == "opening" else "donation_close_time": "Use HH:MM."},
            )
    if open_time and close_time and close_time <= open_time:
        raise ApiError(
            "The closing time must be after the opening time.",
            400,
            "invalid_input",
            {"donation_close_time": "The closing time must be after the opening time."},
        )
    return days, open_time, close_time


def get_or_create_hospital(user) -> Hospital:
    hospital = db.session.scalar(sa.select(Hospital).where(Hospital.user_id == user.id))
    if hospital is None:
        hospital = Hospital(user_id=user.id, contact_email=user.email)
        db.session.add(hospital)
        db.session.commit()
    return hospital


def hospital_for_user(user) -> Hospital:
    hospital = db.session.scalar(sa.select(Hospital).where(Hospital.user_id == user.id))
    if hospital is None:
        raise ApiError("Hospital profile not found.", 404, "not_found")
    return hospital


def _clean_phone(value: str) -> str:
    cleaned = str(value or "").strip()
    if not PHONE_RE.match(cleaned):
        raise ApiError(
            "Enter a valid institutional phone number.",
            400,
            "invalid_input",
            {"phone": "Enter a valid institutional phone number."},
        )
    return cleaned


def update_details(hospital: Hospital, data: dict) -> Hospital:
    name = str(data.get("name") or "").strip()
    if len(name) < 3 or len(name) > 160:
        raise ApiError("Enter the official hospital name.", 400, "invalid_input", {"name": "Enter the official hospital name."})

    address = str(data.get("address") or "").strip()
    if len(address) < 10 or len(address) > 300:
        raise ApiError("Enter the registered address.", 400, "invalid_input", {"address": "Enter the registered address."})

    representative = str(data.get("representative_name") or "").strip()
    if len(representative) < 3 or len(representative) > 120:
        raise ApiError(
            "Enter the authorised representative's name.",
            400,
            "invalid_input",
            {"representative_name": "Enter the authorised representative's name."},
        )

    try:
        contact_email = validate_email(str(data.get("contact_email") or ""))
    except ApiError as err:
        raise ApiError(
            "Enter a valid institutional email address.",
            400,
            "invalid_input",
            {"contact_email": err.message},
        ) from None

    try:
        latitude = float(data.get("latitude"))
        longitude = float(data.get("longitude"))
    except (TypeError, ValueError):
        raise ApiError(
            "Set the hospital location.", 400, "invalid_input", {"location": "Set the hospital location."}
        ) from None
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ApiError("Location is not valid.", 400, "invalid_input", {"location": "Location is not valid."})

    latitude, longitude = round_coordinates(latitude, longitude)

    hospital.name = name
    hospital.address = address
    hospital.phone = _clean_phone(data.get("phone"))
    hospital.contact_email = contact_email
    hospital.representative_name = representative
    hospital.latitude = latitude
    hospital.longitude = longitude
    hospital.arrival_instructions = str(data.get("arrival_instructions") or "").strip()[:1000] or None
    hospital.blood_bank_floor, hospital.blood_bank_room, hospital.blood_bank_bed = _blood_bank_location(data)
    hospital.donation_days, hospital.donation_open_time, hospital.donation_close_time = _donation_timing(data)
    db.session.commit()
    return hospital


STOCK_ORDER = ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"]


def stock_for(hospital: Hospital) -> dict:
    """Units available for each blood group (0 when the hospital has no row yet)."""
    rows = db.session.scalars(
        sa.select(HospitalBloodStock).where(HospitalBloodStock.hospital_id == hospital.id)
    ).all()
    by_group = {row.blood_group: row.units for row in rows}
    return {group: int(by_group.get(group, 0)) for group in STOCK_ORDER}


def set_stock(hospital: Hospital, data: dict) -> dict:
    raw = data.get("stock") if isinstance(data.get("stock"), dict) else data
    if not isinstance(raw, dict):
        raise ApiError("Send the units for each blood group.", 400, "invalid_input")

    rows = {
        row.blood_group: row
        for row in db.session.scalars(
            sa.select(HospitalBloodStock).where(HospitalBloodStock.hospital_id == hospital.id)
        ).all()
    }
    for group in STOCK_ORDER:
        if group not in raw:
            continue
        try:
            units = int(raw[group])
        except (TypeError, ValueError):
            raise ApiError(
                f"Enter a whole number of units for {group}.",
                400,
                "invalid_input",
                {"stock": f"Enter a whole number of units for {group}."},
            ) from None
        if units < 0 or units > 9999:
            raise ApiError(
                f"Enter 0 to 9999 units for {group}.",
                400,
                "invalid_input",
                {"stock": f"Enter 0 to 9999 units for {group}."},
            )
        row = rows.get(group)
        if row is None:
            db.session.add(
                HospitalBloodStock(hospital_id=hospital.id, blood_group=group, units=units)
            )
        else:
            row.units = units
    db.session.commit()
    return stock_for(hospital)


def documents(hospital: Hospital) -> list[HospitalDocument]:
    return db.session.scalars(
        sa.select(HospitalDocument)
        .where(HospitalDocument.hospital_id == hospital.id)
        .order_by(HospitalDocument.uploaded_at.desc())
    ).all()


def add_document(hospital: Hospital, file_storage, doc_type: str) -> HospitalDocument:
    try:
        kind = DocumentType(doc_type)
    except ValueError:
        raise ApiError("Unknown document type.", 400, "invalid_input") from None

    stored_name, size, extension = save_document(file_storage, kind.value.lower())
    document = HospitalDocument(
        hospital_id=hospital.id,
        doc_type=kind,
        stored_filename=stored_name,
        original_name=sanitize_original_name(file_storage.filename),
        content_type=extension,
        size_bytes=size,
    )
    try:
        db.session.add(document)
        db.session.commit()
    except Exception:
        db.session.rollback()
        delete_document(kind.value.lower(), stored_name)
        raise
    return document


def submit_for_verification(hospital: Hospital, actor_user_id=None) -> Hospital:
    if hospital.status == HospitalStatus.APPROVED:
        raise ApiError("This hospital is already verified.", 409, "already_approved")
    if hospital.status == HospitalStatus.SUSPENDED:
        raise ApiError("This hospital is suspended. Contact the BloodConnect team.", 409, "suspended")
    if not hospital.is_complete:
        raise ApiError("Complete the hospital details first.", 409, "incomplete_profile")
    if not any(doc.doc_type == DocumentType.LICENCE for doc in documents(hospital)):
        raise ApiError("Upload the licence document first.", 409, "licence_required")

    hospital.status = HospitalStatus.PENDING
    hospital.submitted_at = clock_now()
    hospital.rejection_reason = None
    record_audit(
        "hospital_submitted_for_verification",
        target_type="hospital",
        target_id=hospital.id,
        detail={"name": hospital.name},
        actor_user_id=actor_user_id,
    )
    db.session.commit()
    return hospital


def payload(hospital: Hospital) -> dict:
    data = hospital.to_dict()
    docs = documents(hospital)
    data["documents"] = [doc.to_dict() for doc in docs]
    data["has_licence"] = any(doc.doc_type == DocumentType.LICENCE for doc in docs)
    return data


def can_create_requests(hospital: Hospital) -> bool:
    return hospital.status == HospitalStatus.APPROVED


def parse_datetime(value) -> datetime:
    try:
        parsed = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise ApiError("Enter a valid required-by date and time.", 400, "invalid_input") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed
