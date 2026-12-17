"""Donor profile and consent records (Phase 2).

One profile per donor account. Location is stored already rounded to about
1 km, so an exact home address cannot exist in the database.
"""

import uuid
from datetime import date, datetime, timezone

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from ..extensions import db
from .enums import BloodGroup, ConsentStatus, DonationSource, enum_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DonorProfile(db.Model):
    __tablename__ = "donor_profiles"
    __table_args__ = (
        sa.CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_donor_lat"),
        sa.CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_donor_lon"),
        sa.CheckConstraint(
            "date_of_birth < (CURRENT_DATE - INTERVAL '18 years')", name="ck_donor_age"
        ),
        sa.Index("ix_donor_profiles_blood_group", "blood_group"),
    )

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    full_name = db.Column(db.String(120), nullable=True)
    phone = db.Column(db.String(20), nullable=True)
    email = db.Column(db.String(254), nullable=True)          # copy for alerts
    blood_group = db.Column(enum_column(BloodGroup, "blood_group"), nullable=True)
    date_of_birth = db.Column(db.Date, nullable=True)

    # Rounded to about 1 km. No street or building is ever stored.
    latitude = db.Column(db.Numeric(9, 4), nullable=True)
    longitude = db.Column(db.Numeric(9, 4), nullable=True)
    location_label = db.Column(db.String(120), nullable=True)

    is_available = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    alerts_enabled = db.Column(db.Boolean, nullable=False, default=False, server_default="false")

    last_donation_date = db.Column(db.Date, nullable=True)
    donation_source = db.Column(
        enum_column(DonationSource, "donation_source"),
        nullable=False,
        default=DonationSource.UNKNOWN,
        server_default=DonationSource.UNKNOWN.value,
    )

    consent_status = db.Column(
        enum_column(ConsentStatus, "consent_status"),
        nullable=False,
        default=ConsentStatus.WITHDRAWN,
        server_default=ConsentStatus.WITHDRAWN.value,
    )
    consent_at = db.Column(db.DateTime(timezone=True), nullable=True)
    consent_version = db.Column(db.String(20), nullable=True)

    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=utcnow
    )

    user = db.relationship("User", backref=db.backref("donor_profile", uselist=False))

    @property
    def has_consent(self) -> bool:
        return self.consent_status == ConsentStatus.GRANTED

    @property
    def age(self) -> int | None:
        if self.date_of_birth is None:
            return None
        today = date.today()
        return (
            today.year
            - self.date_of_birth.year
            - ((today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day))
        )

    def to_dict(self) -> dict:
        return {
            "full_name": self.full_name,
            "phone": self.phone,
            "email": self.email,
            "blood_group": self.blood_group.value if self.blood_group else None,
            "date_of_birth": self.date_of_birth.isoformat() if self.date_of_birth else None,
            "age": self.age,
            "location_label": self.location_label,
            "latitude": float(self.latitude) if self.latitude is not None else None,
            "longitude": float(self.longitude) if self.longitude is not None else None,
            "is_available": self.is_available,
            "alerts_enabled": self.alerts_enabled,
            "last_donation_date": (
                self.last_donation_date.isoformat() if self.last_donation_date else None
            ),
            "donation_source": self.donation_source.value,
            "consent_status": self.consent_status.value,
            "consent_at": self.consent_at.isoformat() if self.consent_at else None,
            "consent_version": self.consent_version,
        }


class ConsentRecord(db.Model):
    """One row per consent change. The newest row is the current state."""

    __tablename__ = "consent_records"
    __table_args__ = (sa.Index("ix_consent_records_donor", "donor_id", "created_at"),)

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    donor_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("donor_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    status = db.Column(enum_column(ConsentStatus, "consent_event_status"), nullable=False)
    version = db.Column(db.String(20), nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
