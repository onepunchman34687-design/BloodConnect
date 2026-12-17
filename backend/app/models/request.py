"""Blood requests, mobilisation rounds, donor matches and donor responses."""

import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from ..extensions import db
from .enums import (
    BloodGroup,
    Component,
    RequestStatus,
    ResponseState,
    RoundEndReason,
    RoundStatus,
    Urgency,
    enum_column,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BloodRequest(db.Model):
    __tablename__ = "blood_requests"
    __table_args__ = (
        sa.CheckConstraint("units_required > 0", name="ck_requests_units"),
        sa.CheckConstraint("acceptance_target > 0", name="ck_requests_target"),
        sa.CheckConstraint("current_wave_number >= 0", name="ck_requests_wave"),
        sa.Index("ix_requests_status_wave", "status", "next_wave_at"),
        sa.Index("ix_requests_hospital", "hospital_id", "created_at"),
        # One active request per patient reference per hospital. Final statuses
        # are left out, so a hospital can raise a new request later.
        sa.Index(
            "uq_requests_active_patient",
            "hospital_id",
            "patient_reference",
            unique=True,
            postgresql_where=sa.text(
                "status NOT IN ('FULFILLED', 'CANCELLED', 'EXPIRED')"
            ),
        ),
    )

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    hospital_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False
    )
    patient_reference = db.Column(db.String(60), nullable=False)
    blood_group = db.Column(enum_column(BloodGroup, "request_blood_group"), nullable=False)
    component = db.Column(enum_column(Component, "blood_component"), nullable=False)
    units_required = db.Column(db.Integer, nullable=False)
    acceptance_target = db.Column(db.Integer, nullable=False)
    target_history = db.Column(JSONB, nullable=False, server_default=sa.text("'[]'::jsonb"))
    urgency = db.Column(enum_column(Urgency, "request_urgency"), nullable=False)
    required_by = db.Column(db.DateTime(timezone=True), nullable=False)

    requisition_stored_name = db.Column(db.String(80), nullable=True)
    requisition_original_name = db.Column(db.String(200), nullable=True)

    status = db.Column(
        enum_column(RequestStatus, "request_status"),
        nullable=False,
        default=RequestStatus.OPEN,
        server_default=RequestStatus.OPEN.value,
    )

    # Scheduling fields, read by the scheduler process.
    next_wave_at = db.Column(db.DateTime(timezone=True), nullable=True)
    round_started_at = db.Column(db.DateTime(timezone=True), nullable=True)
    round_deadline_at = db.Column(db.DateTime(timezone=True), nullable=True)
    last_wave_at = db.Column(db.DateTime(timezone=True), nullable=True)
    current_radius_km = db.Column(sa.Integer, nullable=False, default=5, server_default="5")
    current_wave_number = db.Column(sa.Integer, nullable=False, default=0, server_default="0")
    # A request points at its current round, and a round points back at its
    # request. use_alter breaks that cycle for schema creation and drop_all.
    current_round_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey(
            "mobilisation_rounds.id",
            name="fk_requests_current_round",
            use_alter=True,
        ),
        nullable=True,
    )

    cancellation_reason = db.Column(db.Text, nullable=True)
    fulfilled_at = db.Column(db.DateTime(timezone=True), nullable=True)

    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=utcnow
    )

    hospital = db.relationship("Hospital")

    @property
    def is_final(self) -> bool:
        return self.status in {
            RequestStatus.FULFILLED,
            RequestStatus.CANCELLED,
            RequestStatus.EXPIRED,
        }

    def to_dict(self, include_hospital: bool = True) -> dict:
        data = {
            "id": str(self.id),
            "patient_reference": self.patient_reference,
            "blood_group": self.blood_group.value,
            "component": self.component.value,
            "units_required": self.units_required,
            "acceptance_target": self.acceptance_target,
            "urgency": self.urgency.value,
            "required_by": self.required_by.isoformat(),
            "status": self.status.value,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "round_started_at": (
                self.round_started_at.isoformat() if self.round_started_at else None
            ),
            "round_deadline_at": (
                self.round_deadline_at.isoformat() if self.round_deadline_at else None
            ),
            "current_wave_number": self.current_wave_number,
            "current_radius_km": self.current_radius_km,
            "cancellation_reason": self.cancellation_reason,
        }
        if include_hospital:
            data["hospital"] = {
                "id": str(self.hospital.id) if self.hospital else None,
                "name": self.hospital.name if self.hospital else None,
                "address": self.hospital.address if self.hospital else None,
                "phone": self.hospital.phone if self.hospital else None,
                "arrival_instructions": self.hospital.arrival_instructions if self.hospital else None,
                "blood_bank_floor": self.hospital.blood_bank_floor if self.hospital else None,
                "blood_bank_room": self.hospital.blood_bank_room if self.hospital else None,
                "blood_bank_bed": self.hospital.blood_bank_bed if self.hospital else None,
                "donation_days": self.hospital.donation_days if self.hospital else None,
                "donation_open_time": self.hospital.donation_open_time if self.hospital else None,
                "donation_close_time": self.hospital.donation_close_time if self.hospital else None,
            }
        return data


class MobilisationRound(db.Model):
    __tablename__ = "mobilisation_rounds"
    __table_args__ = (
        sa.UniqueConstraint("request_id", "round_number", name="uq_round_number"),
        sa.Index("ix_rounds_request", "request_id"),
    )

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    request_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("blood_requests.id", ondelete="CASCADE"), nullable=False
    )
    round_number = db.Column(db.Integer, nullable=False)
    started_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    deadline_at = db.Column(db.DateTime(timezone=True), nullable=False)
    status = db.Column(
        enum_column(RoundStatus, "round_status"),
        nullable=False,
        default=RoundStatus.RUNNING,
        server_default=RoundStatus.RUNNING.value,
    )
    ended_at = db.Column(db.DateTime(timezone=True), nullable=True)
    end_reason = db.Column(enum_column(RoundEndReason, "round_end_reason"), nullable=True)

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "round_number": self.round_number,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "deadline_at": self.deadline_at.isoformat() if self.deadline_at else None,
            "status": self.status.value,
            "end_reason": self.end_reason.value if self.end_reason else None,
        }


class DonorMatch(db.Model):
    __tablename__ = "donor_matches"
    __table_args__ = (
        sa.UniqueConstraint("request_id", "donor_id", name="uq_match_request_donor"),
        sa.Index("ix_matches_round", "round_id"),
    )

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    request_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("blood_requests.id", ondelete="CASCADE"), nullable=False
    )
    round_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("mobilisation_rounds.id", ondelete="CASCADE"),
        nullable=False,
    )
    donor_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("donor_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    distance_km = db.Column(sa.Numeric(6, 2), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )


class DonorResponse(db.Model):
    __tablename__ = "donor_responses"
    __table_args__ = (
        sa.UniqueConstraint("request_id", "donor_id", name="uq_response_request_donor"),
        sa.Index("ix_responses_state", "request_id", "state"),
    )

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    request_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("blood_requests.id", ondelete="CASCADE"), nullable=False
    )
    donor_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("donor_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    round_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("mobilisation_rounds.id"), nullable=True
    )
    state = db.Column(enum_column(ResponseState, "response_state"), nullable=False)
    notified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    responded_at = db.Column(db.DateTime(timezone=True), nullable=True)
    contacted_at = db.Column(db.DateTime(timezone=True), nullable=True)
    arrived_at = db.Column(db.DateTime(timezone=True), nullable=True)
    outcome_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=utcnow
    )

    donor = db.relationship("DonorProfile")

    def to_hospital_dict(self, reveal_contact: bool) -> dict:
        profile = self.donor
        data = {
            "donor_id": str(self.donor_id),
            "state": self.state.value,
            "responded_at": self.responded_at.isoformat() if self.responded_at else None,
            "arrived_at": self.arrived_at.isoformat() if self.arrived_at else None,
            "outcome_at": self.outcome_at.isoformat() if self.outcome_at else None,
        }
        if reveal_contact:
            data["full_name"] = profile.full_name if profile else None
            data["phone"] = profile.phone if profile else None
        return data


class RequestEvent(db.Model):
    __tablename__ = "request_events"
    __table_args__ = (sa.Index("ix_request_events_request", "request_id", "created_at"),)

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    request_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("blood_requests.id", ondelete="CASCADE"), nullable=False
    )
    event_type = db.Column(db.String(60), nullable=False)
    old_status = db.Column(db.String(40), nullable=True)
    new_status = db.Column(db.String(40), nullable=True)
    actor_user_id = db.Column(UUID(as_uuid=True), db.ForeignKey("users.id"), nullable=True)
    detail = db.Column(JSONB, nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
