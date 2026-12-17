"""Awareness campaigns (Phase 4)."""

import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from ..extensions import db
from .enums import CampaignStatus, enum_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AwarenessCampaign(db.Model):
    __tablename__ = "awareness_campaigns"
    __table_args__ = (sa.Index("ix_awareness_campaigns_status_start", "status", "starts_at"),)

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(60), nullable=False, default="awareness", server_default="awareness")
    starts_at = db.Column(db.DateTime(timezone=True), nullable=True)
    ends_at = db.Column(db.DateTime(timezone=True), nullable=True)
    status = db.Column(
        enum_column(CampaignStatus, "awareness_campaign_status"),
        nullable=False,
        default=CampaignStatus.DRAFT,
        server_default=CampaignStatus.DRAFT.value,
    )
    created_by_user_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    hospital_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True
    )
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=utcnow
    )

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "title": self.title,
            "body": self.body,
            "category": self.category,
            "starts_at": self.starts_at.isoformat() if self.starts_at else None,
            "ends_at": self.ends_at.isoformat() if self.ends_at else None,
            "status": self.status.value,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
