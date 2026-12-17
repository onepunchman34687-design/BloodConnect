"""Login, registration and session helpers.

Two rules shape this module:

1. The browser never receives a password hash or an internal detail.
2. A session only works while the account is active *and* the session version
   still matches the account. Changing the version revokes every older session
   at once. This is how suspension and account deletion take effect
   immediately, on the server.
"""

import uuid
from datetime import datetime, timezone

from flask import current_app, session
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy.exc import IntegrityError

from ..common.errors import ApiError
from ..common.validation import validate_email, validate_password
from ..extensions import db
from ..models import Role, User, UserStatus

_hasher = PasswordHasher()

# Verified when the email does not exist, so that the response time does not
# show whether an account exists.
_DUMMY_HASH = _hasher.hash("bloodconnect-dummy-password-value")

# Only donors and hospitals may create their own account. Administrators are
# created with the protected CLI command.
SELF_REGISTER_ROLES = {Role.DONOR, Role.HOSPITAL}


def parse_role(value: str) -> Role:
    """Convert a submitted role into a Role, allowing only self-registration."""
    try:
        role = Role(str(value).strip().upper())
    except ValueError:
        raise ApiError(
            "Choose donor or hospital.",
            400,
            "invalid_input",
            {"role": "Choose donor or hospital."},
        ) from None
    if role not in SELF_REGISTER_ROLES:
        raise ApiError("Choose donor or hospital.", 400, "invalid_role")
    return role


def register_user(email: str, password: str, role_value: str) -> User:
    """Create an account. Does not log the user in."""
    email = validate_email(email)
    validate_password(password)
    role = parse_role(role_value)

    existing = db.session.scalar(
        db.select(User).where(db.func.lower(User.email) == email)
    )
    if existing is not None:
        raise ApiError(
            "An account with this email already exists.",
            409,
            "email_taken",
            {"email": "An account with this email already exists."},
        )

    user = User(email=email, role=role, status=UserStatus.ACTIVE)
    user.set_password(password)
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        # The unique index wins when two signups race for the same email.
        db.session.rollback()
        raise ApiError(
            "An account with this email already exists.", 409, "email_taken"
        ) from None
    return user


def authenticate(email: str, password: str) -> User:
    """Check the credentials and return the account.

    Raises ApiError for a wrong password, an unknown email, a suspended account
    or a deleted account.
    """
    email = email.strip().lower()
    user = db.session.scalar(db.select(User).where(db.func.lower(User.email) == email))

    if user is None:
        # Spend the same time as a real check, then fail with the same message.
        try:
            _hasher.verify(_DUMMY_HASH, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            pass
        raise ApiError(
            "Email or password is incorrect.", 401, "invalid_credentials"
        )

    if not user.check_password(password):
        raise ApiError(
            "Email or password is incorrect.", 401, "invalid_credentials"
        )

    if user.status == UserStatus.SUSPENDED:
        raise ApiError(
            "This account is suspended. Contact the BloodConnect team.", 403, "account_suspended"
        )
    if user.status == UserStatus.DELETED:
        raise ApiError(
            "Email or password is incorrect.", 401, "invalid_credentials"
        )

    # A newer hash setting is available, so upgrade the stored hash now.
    if user.password_needs_rehash():
        user.set_password(password)

    user.last_login_at = datetime.now(timezone.utc)
    db.session.commit()
    return user


def start_session(user: User) -> None:
    """Replace any old session data and start a fresh authenticated session.

    The session id is rotated so a previously known id cannot be reused
    (session fixation).
    """
    session.clear()
    try:
        session.sid = uuid.uuid4().hex + uuid.uuid4().hex
    except (AttributeError, RuntimeError):  # pragma: no cover - storage detail
        pass
    session.permanent = True
    session["user_id"] = str(user.id)
    session["session_version"] = user.session_version
    session["role"] = user.role.value


def login(email: str, password: str) -> User:
    user = authenticate(email, password)
    start_session(user)
    return user


def end_session() -> None:
    session.clear()


def suspend_account(user: User, reason: str, actor_id: str | None = None) -> User:
    """Suspend an account and revoke every active session immediately.

    Phase 3 reuses this function when a hospital is suspended, so the same
    behaviour is tested here.
    """
    if not reason or not reason.strip():
        raise ApiError("A suspension reason is required.", 400, "invalid_input")

    user.status = UserStatus.SUSPENDED
    user.suspended_at = datetime.now(timezone.utc)
    user.suspension_reason = reason.strip()
    user.revoke_sessions()
    db.session.commit()
    current_app.logger.warning(
        "Account suspended: user=%s actor=%s reason=%s",
        user.id,
        actor_id or "cli",
        user.suspension_reason,
    )
    return user


def reactivate_account(user: User) -> User:
    """Return a suspended account to active. Old sessions stay revoked."""
    user.status = UserStatus.ACTIVE
    user.suspended_at = None
    user.suspension_reason = None
    user.revoke_sessions()
    db.session.commit()
    return user


DELETED_PASSWORD_MARKER = "!deleted-account"


def mark_account_deleted(user: User, *, commit: bool = True) -> User:
    """Deactivate an account and revoke its sessions immediately.

    The stored password verifier is replaced with a value that cannot match
    any password. Callers that anonymise related rows can pass ``commit=False``
    so the whole deletion is one transaction.
    """
    user.status = UserStatus.DELETED
    user.password_hash = DELETED_PASSWORD_MARKER
    user.last_login_at = None
    user.suspension_reason = None
    user.suspended_at = None
    user.revoke_sessions()
    if commit:
        db.session.commit()
    return user
