"""Hospital records, documents and verification history (Phase 3)."""

import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from ..extensions import db
from .enums import DocumentType, HospitalStatus, StockRequestStatus, enum_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Hospital(db.Model):
    __tablename__ = "hospitals"
    __table_args__ = (
        sa.CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_hospital_lat"),
        sa.CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_hospital_lon"),
        sa.Index("ix_hospitals_status", "status"),
    )

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    name = db.Column(db.String(160), nullable=True)
    address = db.Column(db.String(300), nullable=True)
    phone = db.Column(db.String(20), nullable=True)
    contact_email = db.Column(db.String(254), nullable=True)
    representative_name = db.Column(db.String(120), nullable=True)

    latitude = db.Column(db.Numeric(9, 4), nullable=True)
    longitude = db.Column(db.Numeric(9, 4), nullable=True)
    arrival_instructions = db.Column(db.Text, nullable=True)
    # Where the blood bank sits inside the hospital (shown before a visit is set).
    blood_bank_floor = db.Column(db.String(40), nullable=True)
    blood_bank_room = db.Column(db.String(40), nullable=True)
    blood_bank_bed = db.Column(db.String(40), nullable=True)
    # Donation timing: days and opening/closing time (24-hour HH:MM).
    donation_days = db.Column(db.String(100), nullable=True)
    donation_open_time = db.Column(db.String(5), nullable=True)
    donation_close_time = db.Column(db.String(5), nullable=True)

    status = db.Column(
        enum_column(HospitalStatus, "hospital_status"),
        nullable=False,
        default=HospitalStatus.PENDING,
        server_default=HospitalStatus.PENDING.value,
    )
    submitted_at = db.Column(db.DateTime(timezone=True), nullable=True)
    reviewed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    reviewed_by = db.Column(UUID(as_uuid=True), db.ForeignKey("users.id"), nullable=True)
    rejection_reason = db.Column(db.Text, nullable=True)
    suspension_reason = db.Column(db.Text, nullable=True)
    suspended_at = db.Column(db.DateTime(timezone=True), nullable=True)

    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=utcnow
    )

    # reviewed_by also points at users, so the owning account is named here.
    user = db.relationship(
        "User",
        foreign_keys=[user_id],
        backref=db.backref("hospital", uselist=False),
    )

    @property
    def is_approved(self) -> bool:
        return self.status == HospitalStatus.APPROVED

    @property
    def is_complete(self) -> bool:
        return all(
            [
                self.name,
                self.address,
                self.phone,
                self.contact_email,
                self.representative_name,
                self.latitude is not None,
                self.longitude is not None,
            ]
        )

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "name": self.name,
            "address": self.address,
            "phone": self.phone,
            "contact_email": self.contact_email,
            "representative_name": self.representative_name,
            "latitude": float(self.latitude) if self.latitude is not None else None,
            "longitude": float(self.longitude) if self.longitude is not None else None,
            "arrival_instructions": self.arrival_instructions,
            "blood_bank_floor": self.blood_bank_floor,
            "blood_bank_room": self.blood_bank_room,
            "blood_bank_bed": self.blood_bank_bed,
            "donation_days": self.donation_days,
            "donation_open_time": self.donation_open_time,
            "donation_close_time": self.donation_close_time,
            "status": self.status.value,
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
            "rejection_reason": self.rejection_reason,
            "suspension_reason": self.suspension_reason,
            "is_complete": self.is_complete,
        }


class HospitalDocument(db.Model):
    __tablename__ = "hospital_documents"

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    hospital_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("hospitals.id", ondelete="CASCADE"),
        nullable=False,
    )
    doc_type = db.Column(enum_column(DocumentType, "hospital_document_type"), nullable=False)
    stored_filename = db.Column(db.String(80), nullable=False, unique=True)
    original_name = db.Column(db.String(200), nullable=True)
    content_type = db.Column(db.String(80), nullable=True)
    size_bytes = db.Column(db.Integer, nullable=False)
    uploaded_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "doc_type": self.doc_type.value,
            "original_name": self.original_name,
            "size_bytes": self.size_bytes,
            "uploaded_at": self.uploaded_at.isoformat() if self.uploaded_at else None,
        }


class HospitalVerification(db.Model):
    """Admin decision history for one hospital."""

    __tablename__ = "hospital_verifications"
    __table_args__ = (sa.Index("ix_hospital_verifications_hospital", "hospital_id"),)

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    hospital_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("hospitals.id", ondelete="CASCADE"),
        nullable=False,
    )
    status = db.Column(enum_column(HospitalStatus, "verification_status"), nullable=False)
    reason = db.Column(db.Text, nullable=True)
    actor_id = db.Column(UUID(as_uuid=True), db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )


class HospitalBloodStock(db.Model):
    """Units of each blood group available in a hospital's blood bank."""

    __tablename__ = "hospital_blood_stock"
    __table_args__ = (
        sa.UniqueConstraint("hospital_id", "blood_group", name="uq_hospital_blood_stock_group"),
        sa.CheckConstraint("units >= 0", name="ck_hospital_blood_stock_units"),
    )

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    hospital_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("hospitals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    blood_group = db.Column(db.String(4), nullable=False)
    units = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=utcnow
    )


class BloodStockRequest(db.Model):
    """A hospital asks another hospital's blood bank for units of a group.

    A request starts PENDING. The supplying hospital must approve or reject it.
    Approval moves the units between the recorded stock of the two hospitals.
    """

    __tablename__ = "blood_stock_requests"
    __table_args__ = (
        sa.Index("ix_stock_requests_supplier", "supplier_hospital_id", "created_at"),
        sa.Index("ix_stock_requests_requester", "requester_hospital_id", "created_at"),
        sa.CheckConstraint("units > 0", name="ck_blood_stock_request_units"),
    )

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    requester_hospital_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("hospitals.id", ondelete="CASCADE"),
        nullable=False,
    )
    supplier_hospital_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("hospitals.id", ondelete="CASCADE"),
        nullable=False,
    )
    blood_group = db.Column(db.String(4), nullable=False)
    units = db.Column(db.Integer, nullable=False)
    status = db.Column(
        enum_column(StockRequestStatus, "blood_stock_request_status"),
        nullable=False,
        default=StockRequestStatus.PENDING,
        server_default=StockRequestStatus.PENDING.value,
    )
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
    responded_at = db.Column(db.DateTime(timezone=True), nullable=True)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=utcnow
    )

    requester = db.relationship("Hospital", foreign_keys=[requester_hospital_id])
    supplier = db.relationship("Hospital", foreign_keys=[supplier_hospital_id])

    def to_dict(self) -> dict:
        def _hospital(row, include_contact: bool) -> dict | None:
            if row is None:
                return None
            data = {
                "id": str(row.id),
                "name": row.name,
                "address": row.address,
                "blood_bank_floor": row.blood_bank_floor,
                "blood_bank_room": row.blood_bank_room,
                "blood_bank_bed": row.blood_bank_bed,
            }
            if include_contact:
                data["phone"] = row.phone
            return data

        return {
            "id": str(self.id),
            "status": self.status.value,
            "blood_group": self.blood_group,
            "units": self.units,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "responded_at": self.responded_at.isoformat() if self.responded_at else None,
            "requester": _hospital(self.requester, include_contact=True),
            "supplier": _hospital(self.supplier, include_contact=True),
        }
