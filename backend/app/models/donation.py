"""Self-reported and hospital-verified donation records (Phase 3)."""

import uuid
from datetime import date, datetime, timezone

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from ..extensions import db
from .enums import Component, DonationSource, enum_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DonationRecord(db.Model):
    """One recorded donation for a donor.

    A record is either self-reported by the donor or created by a hospital
    when a donation is completed. Only the hospital-created records are marked
    verified. A donor may edit or remove only their own self-reported records.
    """

    __tablename__ = "donation_records"
    __table_args__ = (
        sa.CheckConstraint(
            "donated_on <= CURRENT_DATE", name="ck_donation_records_date"
        ),
        sa.Index("ix_donation_records_donor_date", "donor_id", "donated_on"),
    )

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    donor_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("donor_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    donated_on = db.Column(db.Date, nullable=False)
    component = db.Column(enum_column(Component, "donation_record_component"), nullable=False)
    hospital_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("hospitals.id", ondelete="SET NULL"),
        nullable=True,
    )
    hospital_name = db.Column(db.String(160), nullable=True)
    verified = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    source = db.Column(
        enum_column(DonationSource, "donation_record_source"),
        nullable=False,
        default=DonationSource.DONOR,
        server_default=DonationSource.DONOR.value,
    )
    verified_by_user_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
        onupdate=utcnow,
    )

    donor = db.relationship("DonorProfile")
    hospital = db.relationship("Hospital")

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "donated_on": self.donated_on.isoformat() if self.donated_on else None,
            "component": self.component.value if self.component else None,
            "hospital_id": str(self.hospital_id) if self.hospital_id else None,
            "hospital_name": self.hospital_name
            or (self.hospital.name if self.hospital else None),
            "verified": bool(self.verified),
            "source": self.source.value if self.source else None,
            "verified_at": self.verified_at.isoformat() if self.verified_at else None,
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }