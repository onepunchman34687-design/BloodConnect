"""Notification subscriptions, in-app notifications and delivery records.

Delivery is at-least-once: a crash after the provider accepts a message but
before PostgreSQL records SENT can send the same message again. The unique
constraint on (request, donor, channel, purpose) stops duplicate *records*.
"""

import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from ..extensions import db
from .enums import Channel, DeliveryPurpose, DeliveryStatus, enum_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class NotificationSubscription(db.Model):
    __tablename__ = "notification_subscriptions"
    __table_args__ = (sa.Index("ix_subscriptions_donor", "donor_id", "active"),)

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    donor_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("donor_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    endpoint = db.Column(db.String(500), nullable=False, unique=True)
    p256dh = db.Column(db.String(200), nullable=False)
    auth = db.Column(db.String(100), nullable=False)
    user_agent = db.Column(db.String(200), nullable=True)
    active = db.Column(db.Boolean, nullable=False, default=True, server_default="true")
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )


class Notification(db.Model):
    """The in-app inbox. One row per delivery, enforced by delivery_id."""

    __tablename__ = "notifications"
    __table_args__ = (sa.Index("ix_notifications_user", "user_id", "read_at", "created_at"),)

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    request_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("blood_requests.id", ondelete="CASCADE"), nullable=True
    )
    delivery_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("notification_deliveries.id", ondelete="CASCADE"),
        nullable=True,
        unique=True,
    )
    title = db.Column(db.String(140), nullable=False)
    body = db.Column(db.Text, nullable=False)
    read_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "request_id": str(self.request_id) if self.request_id else None,
            "title": self.title,
            "body": self.body,
            "read_at": self.read_at.isoformat() if self.read_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class NotificationDelivery(db.Model):
    __tablename__ = "notification_deliveries"
    __table_args__ = (
        sa.UniqueConstraint(
            "request_id", "donor_id", "channel", "purpose", name="uq_delivery_target"
        ),
        sa.Index("ix_deliveries_status", "status", "next_retry_at"),
        sa.Index("ix_deliveries_donor", "donor_id", "created_at"),
    )

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    request_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("blood_requests.id", ondelete="CASCADE"), nullable=False
    )
    round_id = db.Column(UUID(as_uuid=True), db.ForeignKey("mobilisation_rounds.id"), nullable=True)
    donor_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("donor_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    channel = db.Column(enum_column(Channel, "notification_channel"), nullable=False)
    purpose = db.Column(
        enum_column(DeliveryPurpose, "delivery_purpose"),
        nullable=False,
        default=DeliveryPurpose.MOBILISATION,
        server_default=DeliveryPurpose.MOBILISATION.value,
    )
    status = db.Column(
        enum_column(DeliveryStatus, "delivery_status"),
        nullable=False,
        default=DeliveryStatus.PENDING,
        server_default=DeliveryStatus.PENDING.value,
    )
    attempts = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    idempotency_key = db.Column(db.String(140), nullable=False, unique=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
    processing_at = db.Column(db.DateTime(timezone=True), nullable=True)
    sent_at = db.Column(db.DateTime(timezone=True), nullable=True)
    last_error = db.Column(db.Text, nullable=True)
    next_retry_at = db.Column(db.DateTime(timezone=True), nullable=True)
