"""User account model (Phase 1).

One row per login account. Donor and hospital details arrive in later phases
in their own tables; this table only holds what is needed to authenticate and
authorise a person.

Session revocation: ``session_version`` is copied into the session when a user
logs in. Every request compares the two values. When the version changes,
older sessions stop working immediately, even though their cookie still
exists.
"""

import enum
import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy.dialects.postgresql import UUID

from ..extensions import db

_hasher = PasswordHasher()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(str, enum.Enum):
    DONOR = "DONOR"
    HOSPITAL = "HOSPITAL"
    ADMIN = "ADMIN"


class UserStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    DELETED = "DELETED"


class User(db.Model):
    __tablename__ = "users"
    __table_args__ = (
        # Emails are compared in lower case, so the uniqueness rule must be too.
        sa.Index("uq_users_email_lower", sa.text("lower(email)"), unique=True),
        sa.CheckConstraint("char_length(email) <= 254", name="ck_users_email_length"),
        sa.CheckConstraint("session_version >= 1", name="ck_users_session_version"),
    )

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = db.Column(db.String(254), nullable=False)
    password_hash = db.Column(db.Text, nullable=False)
    role = db.Column(sa.Enum(Role, name="user_role"), nullable=False)
    status = db.Column(
        sa.Enum(UserStatus, name="user_status"),
        nullable=False,
        default=UserStatus.ACTIVE,
        server_default=UserStatus.ACTIVE.value,
    )

    # Bumped on suspension, account deletion and "log out everywhere".
    session_version = db.Column(
        db.Integer, nullable=False, default=1, server_default="1"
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
    last_login_at = db.Column(db.DateTime(timezone=True), nullable=True)
    suspended_at = db.Column(db.DateTime(timezone=True), nullable=True)
    suspension_reason = db.Column(db.Text, nullable=True)

    # --- Password handling -------------------------------------------------
    def set_password(self, password: str) -> None:
        self.password_hash = _hasher.hash(password)

    def check_password(self, password: str) -> bool:
        try:
            return _hasher.verify(self.password_hash, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    def password_needs_rehash(self) -> bool:
        try:
            return _hasher.check_needs_rehash(self.password_hash)
        except InvalidHashError:
            return True

    # --- State helpers -----------------------------------------------------
    @property
    def is_active(self) -> bool:
        return self.status == UserStatus.ACTIVE

    def revoke_sessions(self) -> None:
        """Invalidate every existing session for this account."""
        self.session_version = (self.session_version or 1) + 1

    def to_public_dict(self) -> dict:
        """Safe representation for the browser. Never includes the password."""
        return {
            "id": str(self.id),
            "email": self.email,
            "role": self.role.value,
            "status": self.status.value,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_login_at": (
                self.last_login_at.isoformat() if self.last_login_at else None
            ),
        }

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<User {self.email} {self.role.value}>"
