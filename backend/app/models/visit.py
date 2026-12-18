"""Donation visits: a donor asks to give blood at a hospital.

The donor picks an approved hospital. The hospital sets the time and the place.
A donor has at most one open visit per hospital.
"""

import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from ..extensions import db
from .enums import VisitStatus, enum_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DonationVisit(db.Model):
    __tablename__ = "donation_visits"
    __table_args__ = (
        sa.Index("ix_visits_donor", "donor_id", "created_at"),
        sa.Index("ix_visits_hospital", "hospital_id", "created_at"),
        sa.Index(
            "uq_visits_open",
            "donor_id",
            "hospital_id",
            unique=True,
            postgresql_where=sa.text("status IN ('REQUESTED', 'SCHEDULED')"),
        ),
    )

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    donor_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("donor_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    hospital_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False
    )
    status = db.Column(
        enum_column(VisitStatus, "visit_status"),
        nullable=False,
        default=VisitStatus.REQUESTED,
        server_default=VisitStatus.REQUESTED.value,
    )
    requested_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
    scheduled_at = db.Column(db.DateTime(timezone=True), nullable=True)
    place = db.Column(db.String(200), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    # Queue token from SmartQueue, set when the visit is scheduled (optional).
    queue_token = db.Column(db.String(20), nullable=True)
    completed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    cancelled_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=utcnow
    )

    donor = db.relationship("DonorProfile")
    hospital = db.relationship("Hospital")

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "status": self.status.value,
            "requested_at": self.requested_at.isoformat() if self.requested_at else None,
            "scheduled_at": self.scheduled_at.isoformat() if self.scheduled_at else None,
            "place": self.place,
            "notes": self.notes,
            "queue_token": self.queue_token,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "hospital": {
                "id": str(self.hospital_id),
                "name": self.hospital.name if self.hospital else None,
                "address": self.hospital.address if self.hospital else None,
                "phone": self.hospital.phone if self.hospital else None,
                "arrival_instructions": (
                    self.hospital.arrival_instructions if self.hospital else None
                ),
                "blood_bank_floor": self.hospital.blood_bank_floor if self.hospital else None,
                "blood_bank_room": self.hospital.blood_bank_room if self.hospital else None,
                "blood_bank_bed": self.hospital.blood_bank_bed if self.hospital else None,
                "donation_days": self.hospital.donation_days if self.hospital else None,
                "donation_open_time": self.hospital.donation_open_time if self.hospital else None,
                "donation_close_time": self.hospital.donation_close_time if self.hospital else None,
            },
        }

    def to_hospital_dict(self, reveal_contact: bool = True) -> dict:
        donor = self.donor
        return {
            **self.to_dict(),
            "donor": {
                "full_name": donor.full_name if donor and reveal_contact else None,
                "phone": donor.phone if donor and reveal_contact else None,
                "blood_group": (
                    donor.blood_group.value if donor and donor.blood_group else None
                ),
                "last_donation_date": (
                    donor.last_donation_date.isoformat()
                    if donor and donor.last_donation_date
                    else None
                ),
            },
        }
