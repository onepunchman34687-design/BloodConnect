"""Audit trail: contact access, donation outcomes and administrator actions."""

import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from ..extensions import db
from .enums import DonationOutcomeType, enum_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ContactAccessLog(db.Model):
    """One row each time a hospital user reveals a donor's phone number."""

    __tablename__ = "contact_access_logs"
    __table_args__ = (sa.Index("ix_contact_access_request", "request_id", "created_at"),)

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    request_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("blood_requests.id", ondelete="CASCADE"), nullable=False
    )
    hospital_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False
    )
    hospital_user_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    donor_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("donor_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    action = db.Column(db.String(40), nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )


class DonationOutcome(db.Model):
    __tablename__ = "donation_outcomes"
    __table_args__ = (sa.Index("ix_outcomes_request", "request_id", "created_at"),)

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    request_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("blood_requests.id", ondelete="CASCADE"), nullable=False
    )
    donor_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("donor_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    outcome = db.Column(enum_column(DonationOutcomeType, "donation_outcome_type"), nullable=False)
    notes = db.Column(db.Text, nullable=True)
    recorded_by = db.Column(UUID(as_uuid=True), db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )


class AuditLog(db.Model):
    __tablename__ = "audit_logs"
    __table_args__ = (sa.Index("ix_audit_logs_actor", "actor_user_id", "created_at"),)

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_user_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action = db.Column(db.String(80), nullable=False)
    target_type = db.Column(db.String(40), nullable=True)
    target_id = db.Column(UUID(as_uuid=True), nullable=True)
    detail = db.Column(JSONB, nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "actor_user_id": str(self.actor_user_id) if self.actor_user_id else None,
            "action": self.action,
            "target_type": self.target_type,
            "target_id": str(self.target_id) if self.target_id else None,
            "detail": self.detail,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
