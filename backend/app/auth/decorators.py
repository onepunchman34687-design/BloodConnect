"""Access control decorators.

The server is the only place where permissions are decided. The frontend hides
buttons for convenience, but every request is checked here.

A request is allowed when:
* a valid, active session exists (``login_required``), and
* the account role is in the allowed list (``role_required``).
"""

from functools import wraps

from flask import g, session

from ..common.errors import ApiError
from ..extensions import db
from ..models import Role, User


def load_current_user() -> None:
    """Load the logged-in account for this request, or clear a stale session.

    The session is rejected when:
    * the account no longer exists,
    * the account is not active (suspended or deleted), or
    * the session version no longer matches (sessions were revoked).
    """
    g.user = None
    user_id = session.get("user_id")
    if not user_id:
        return

    user = db.session.get(User, user_id)
    if user is None or not user.is_active:
        session.clear()
        return

    if session.get("session_version") != user.session_version:
        session.clear()
        return

    g.user = user


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.get("user") is None:
            raise ApiError("Please log in to continue.", 401, "not_authenticated")
        return view(*args, **kwargs)

    return wrapper


def blueprint_role_guard(blueprint, *roles: Role) -> None:
    """Protect every route of a blueprint with one login and role check.

    Used by the donor, hospital and administrator blueprints, so a new route in
    those files can never be added without the check. Pass more than one role
    when the area is shared (the hospital workspace also serves administrators).
    """

    @blueprint.before_request
    def _guard():
        user = g.get("user")
        if user is None:
            raise ApiError("Please log in to continue.", 401, "not_authenticated")
        if user.role not in roles:
            raise ApiError("You do not have permission to do that.", 403, "forbidden")


def blueprint_login_guard(blueprint) -> None:
    """Protect every route of a blueprint with a login check only."""

    @blueprint.before_request
    def _guard():
        if g.get("user") is None:
            raise ApiError("Please log in to continue.", 401, "not_authenticated")


def role_required(*roles: Role):
    allowed = {role.value if isinstance(role, Role) else str(role) for role in roles}

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = g.get("user")
            if user is None:
                raise ApiError("Please log in to continue.", 401, "not_authenticated")
            if user.role.value not in allowed:
                raise ApiError(
                    "You do not have permission to do that.", 403, "forbidden"
                )
            return view(*args, **kwargs)

        return wrapper

    return decorator
