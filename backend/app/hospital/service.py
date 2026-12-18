"""Hospital profile rules (Phase 3).

A hospital user always has exactly one hospital row. Documents are stored with
random names in a private folder and every download is authorised.
"""

import re
from datetime import datetime, timezone
from uuid import UUID

import sqlalchemy as sa

from ..common.audit import record_audit
from ..common.clock import now as clock_now
from ..common.errors import ApiError
from ..common.geo import round_coordinates
from ..common.storage import delete_document, sanitize_original_name, save_document
from ..common.validation import validate_email
from ..extensions import db
from ..models import BloodStockRequest, Hospital, HospitalBloodStock, HospitalDocument, Role
from ..models.enums import BloodGroup, DocumentType, HospitalStatus, StockRequestStatus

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
        if getattr(user, "role", None) == Role.ADMIN:
            # The administrator combines the hospital and supplier desk in one
            # account, so its hospital record opens approved right away.
            hospital.name = "Administrator"
            hospital.status = HospitalStatus.APPROVED
            hospital.submitted_at = clock_now()
            hospital.reviewed_at = clock_now()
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


def _parse_stock_group(value) -> str:
    group = str(value or "").strip()
    if group not in STOCK_ORDER:
        raise ApiError(
            "Choose a blood group.", 400, "invalid_input",
            {"blood_group": "Choose a blood group."},
        )
    return group


def _parse_stock_units(value) -> int:
    if isinstance(value, bool):
        units = 0
    else:
        try:
            units = int(str(value).strip())
        except (TypeError, ValueError):
            units = 0
    if units < 1 or units > 999:
        raise ApiError(
            "Enter 1 to 999 units.", 400, "invalid_input",
            {"units": "Enter 1 to 999 units."},
        )
    return units


def other_hospitals_stock(hospital: Hospital) -> list[dict]:
    """Approved hospitals other than this one, with their blood availability."""
    rows = db.session.scalars(
        sa.select(Hospital)
        .where(Hospital.status == HospitalStatus.APPROVED, Hospital.id != hospital.id)
        .order_by(Hospital.name)
    ).all()
    return [
        {
            "id": str(row.id),
            "name": row.name,
            "address": row.address,
            "phone": row.phone,
            "blood_bank_floor": row.blood_bank_floor,
            "blood_bank_room": row.blood_bank_room,
            "blood_bank_bed": row.blood_bank_bed,
            "stock": stock_for(row),
        }
        for row in rows
    ]


def _stock_row(hospital_id, group: str, lock: bool = False):
    query = sa.select(HospitalBloodStock).where(
        HospitalBloodStock.hospital_id == hospital_id,
        HospitalBloodStock.blood_group == group,
    )
    if lock:
        query = query.with_for_update()
    return db.session.scalar(query)


def create_stock_request(hospital: Hospital, data: dict) -> BloodStockRequest:
    """A hospital asks another approved hospital for blood units (always PENDING)."""
    from ..notifications.service import notify_user

    if hospital.status != HospitalStatus.APPROVED:
        raise ApiError(
            "Only an approved hospital can request blood.", 403, "hospital_not_approved"
        )
    try:
        supplier_id = UUID(str(data.get("supplier_hospital_id") or ""))
    except (TypeError, ValueError):
        raise ApiError("Hospital not found.", 404, "not_found") from None
    supplier = db.session.get(Hospital, supplier_id)
    if supplier is None or supplier.status != HospitalStatus.APPROVED:
        raise ApiError("Hospital not found.", 404, "not_found")
    if supplier.id == hospital.id:
        raise ApiError("Choose another hospital.", 400, "self_request")

    group = _parse_stock_group(data.get("blood_group"))
    units = _parse_stock_units(data.get("units"))
    available = stock_for(supplier).get(group, 0)
    if units > available:
        raise ApiError(
            f"Only {available} unit(s) of {group} are available.",
            400,
            "insufficient_stock",
            {"units": f"Only {available} unit(s) available."},
        )

    request = BloodStockRequest(
        requester_hospital_id=hospital.id,
        supplier_hospital_id=supplier.id,
        blood_group=group,
        units=units,
        status=StockRequestStatus.PENDING,
    )
    db.session.add(request)
    notify_user(
        supplier.user_id,
        "Blood request received",
        f"{hospital.name or 'A hospital'} requested {units} unit(s) of {group} from your blood bank.",
    )
    db.session.commit()
    return request


def incoming_stock_requests(hospital: Hospital) -> list[BloodStockRequest]:
    return db.session.scalars(
        sa.select(BloodStockRequest)
        .where(BloodStockRequest.supplier_hospital_id == hospital.id)
        .order_by(BloodStockRequest.created_at.desc())
    ).all()


def outgoing_stock_requests(hospital: Hospital) -> list[BloodStockRequest]:
    return db.session.scalars(
        sa.select(BloodStockRequest)
        .where(BloodStockRequest.requester_hospital_id == hospital.id)
        .order_by(BloodStockRequest.created_at.desc())
    ).all()


def _supplier_request(hospital: Hospital, request_id) -> BloodStockRequest:
    request = db.session.scalar(
        sa.select(BloodStockRequest)
        .where(
            BloodStockRequest.id == request_id,
            BloodStockRequest.supplier_hospital_id == hospital.id,
        )
        .with_for_update()
    )
    if request is None:
        raise ApiError("Request not found.", 404, "not_found")
    if request.status != StockRequestStatus.PENDING:
        raise ApiError("This request is already closed.", 409, "request_closed")
    return request


def approve_stock_request(hospital: Hospital, request_id) -> BloodStockRequest:
    from ..notifications.service import notify_user

    if hospital.status != HospitalStatus.APPROVED:
        raise ApiError(
            "Only an approved hospital can approve blood requests.", 403, "hospital_not_approved"
        )
    request = _supplier_request(hospital, request_id)

    supplier_stock = _stock_row(hospital.id, request.blood_group, lock=True)
    available = supplier_stock.units if supplier_stock else 0
    if available < request.units:
        raise ApiError(
            f"Only {available} unit(s) of {request.blood_group} are available now.",
            409,
            "insufficient_stock",
            {"units": f"Only {available} unit(s) available."},
        )
    supplier_stock.units = available - request.units

    requester_stock = _stock_row(request.requester_hospital_id, request.blood_group, lock=True)
    if requester_stock is None:
        db.session.add(
            HospitalBloodStock(
                hospital_id=request.requester_hospital_id,
                blood_group=request.blood_group,
                units=request.units,
            )
        )
    else:
        requester_stock.units = requester_stock.units + request.units

    request.status = StockRequestStatus.APPROVED
    request.responded_at = clock_now()
    requester = db.session.get(Hospital, request.requester_hospital_id)
    if requester is not None and requester.user_id:
        notify_user(
            requester.user_id,
            "Blood request approved",
            f"{hospital.name or 'The hospital'} approved {request.units} unit(s) of {request.blood_group}.",
        )
    db.session.commit()
    return request


def reject_stock_request(hospital: Hospital, request_id) -> BloodStockRequest:
    from ..notifications.service import notify_user

    if hospital.status != HospitalStatus.APPROVED:
        raise ApiError(
            "Only an approved hospital can reject blood requests.", 403, "hospital_not_approved"
        )
    request = _supplier_request(hospital, request_id)
    request.status = StockRequestStatus.REJECTED
    request.responded_at = clock_now()
    requester = db.session.get(Hospital, request.requester_hospital_id)
    if requester is not None and requester.user_id:
        notify_user(
            requester.user_id,
            "Blood request rejected",
            f"{hospital.name or 'The hospital'} rejected your request for {request.units} unit(s) of {request.blood_group}.",
        )
    db.session.commit()
    return request


def cancel_stock_request(hospital: Hospital, request_id) -> BloodStockRequest:
    """The requesting hospital withdraws its own pending request."""
    from ..notifications.service import notify_user

    request = db.session.scalar(
        sa.select(BloodStockRequest)
        .where(
            BloodStockRequest.id == request_id,
            BloodStockRequest.requester_hospital_id == hospital.id,
        )
        .with_for_update()
    )
    if request is None:
        raise ApiError("Request not found.", 404, "not_found")
    if request.status != StockRequestStatus.PENDING:
        raise ApiError("This request is already closed.", 409, "request_closed")

    request.status = StockRequestStatus.CANCELLED
    request.responded_at = clock_now()
    supplier = db.session.get(Hospital, request.supplier_hospital_id)
    if supplier is not None and supplier.user_id:
        notify_user(
            supplier.user_id,
            "Blood request cancelled",
            f"{hospital.name or 'A hospital'} cancelled its request for {request.units} unit(s) of {request.blood_group}.",
        )
    db.session.commit()
    return request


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
