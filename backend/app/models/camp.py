"""Donation camps and registrations (Phase 4)."""

import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from ..extensions import db
from .enums import CampStatus, CampRegistrationStatus, enum_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DonationCamp(db.Model):
    __tablename__ = "donation_camps"
    __table_args__ = (
        sa.Index("ix_donation_camps_status_start", "status", "starts_at"),
        sa.Index("ix_donation_camps_hospital", "hospital_id", "starts_at"),
    )

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    hospital_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True
    )
    created_by_user_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=True)
    venue = db.Column(db.String(200), nullable=False)
    address = db.Column(db.String(300), nullable=True)
    latitude = db.Column(sa.Numeric(9, 4), nullable=True)
    longitude = db.Column(sa.Numeric(9, 4), nullable=True)
    starts_at = db.Column(db.DateTime(timezone=True), nullable=False)
    ends_at = db.Column(db.DateTime(timezone=True), nullable=False)
    contact_name = db.Column(db.String(120), nullable=True)
    contact_phone = db.Column(db.String(20), nullable=True)
    contact_email = db.Column(db.String(254), nullable=True)
    capacity = db.Column(db.Integer, nullable=True)
    status = db.Column(
        enum_column(CampStatus, "donation_camp_status"),
        nullable=False,
        default=CampStatus.UPCOMING,
        server_default=CampStatus.UPCOMING.value,
    )
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=utcnow
    )

    hospital = db.relationship("Hospital")
    registrations = db.relationship("CampRegistration", backref="camp", cascade="all, delete-orphan")

    def effective_status(self, now=None) -> str:
        from ..common.clock import now as clock_now

        if self.status == CampStatus.CANCELLED:
            return CampStatus.CANCELLED.value
        moment = now or clock_now()
        if moment < self.starts_at:
            return CampStatus.UPCOMING.value
        if moment <= self.ends_at:
            return CampStatus.ONGOING.value
        return CampStatus.COMPLETED.value

    def to_dict(self, now=None) -> dict:
        registered = sum(1 for row in self.registrations if row.status == CampRegistrationStatus.REGISTERED)
        return {
            "id": str(self.id),
            "title": self.title,
            "description": self.description,
            "venue": self.venue,
            "address": self.address,
            "latitude": float(self.latitude) if self.latitude is not None else None,
            "longitude": float(self.longitude) if self.longitude is not None else None,
            "starts_at": self.starts_at.isoformat() if self.starts_at else None,
            "ends_at": self.ends_at.isoformat() if self.ends_at else None,
            "contact_name": self.contact_name,
            "contact_phone": self.contact_phone,
            "contact_email": self.contact_email,
            "capacity": self.capacity,
            "registered_count": registered,
            "status": self.effective_status(now),
            "stored_status": self.status.value,
            "hospital": {
                "id": str(self.hospital_id) if self.hospital_id else None,
                "name": self.hospital.name if self.hospital else None,
                "address": self.hospital.address if self.hospital else None,
                "phone": self.hospital.phone if self.hospital else None,
            },
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class CampRegistration(db.Model):
    __tablename__ = "camp_registrations"
    __table_args__ = (
        sa.UniqueConstraint("camp_id", "donor_id", name="uq_camp_registration"),
        sa.Index("ix_camp_registrations_donor", "donor_id", "created_at"),
    )

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    camp_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("donation_camps.id", ondelete="CASCADE"), nullable=False
    )
    donor_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("donor_profiles.id", ondelete="CASCADE"), nullable=False
    )
    status = db.Column(
        enum_column(CampRegistrationStatus, "camp_registration_status"),
        nullable=False,
        default=CampRegistrationStatus.REGISTERED,
        server_default=CampRegistrationStatus.REGISTERED.value,
    )
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=utcnow
    )

    donor = db.relationship("DonorProfile")
