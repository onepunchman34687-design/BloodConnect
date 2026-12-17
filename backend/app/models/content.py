"""Educational and awareness content managed by administrators (Phase 3)."""

import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from ..extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EducationalArticle(db.Model):
    """A piece of educational or awareness content.

    Public visitors can read published articles. Only administrators may create,
    edit, publish or remove them.
    """

    __tablename__ = "educational_articles"
    __table_args__ = (
        sa.UniqueConstraint("slug", name="uq_educational_articles_slug"),
        sa.Index("ix_educational_articles_category", "category", "is_published"),
    )

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug = db.Column(db.String(120), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(60), nullable=False, default="awareness", server_default="awareness")
    summary = db.Column(db.String(300), nullable=True)
    body = db.Column(db.Text, nullable=False)
    is_published = db.Column(db.Boolean, nullable=False, default=True, server_default="true")
    author_user_id = db.Column(
        UUID(as_uuid=True), db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
        onupdate=utcnow,
    )

    def to_dict(self, include_body: bool = True) -> dict:
        data = {
            "id": str(self.id),
            "slug": self.slug,
            "title": self.title,
            "category": self.category,
            "summary": self.summary,
            "is_published": bool(self.is_published),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_body:
            data["body"] = self.body
        return data