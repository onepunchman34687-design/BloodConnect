"""Administrator package: hospital review, suspensions, audit log."""

from flask import Blueprint

from ..auth.decorators import blueprint_role_guard
from ..models import Role

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")
blueprint_role_guard(admin_bp, Role.ADMIN)

from . import routes  # noqa: E402,F401
