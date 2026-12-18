"""Hospital package: details, documents, verification state and requests."""

from flask import Blueprint

from ..auth.decorators import blueprint_role_guard
from ..models import Role

hospital_bp = Blueprint("hospital", __name__, url_prefix="/api/hospital")
# The administrator account also works as the hospital and supplier desk.
blueprint_role_guard(hospital_bp, Role.HOSPITAL, Role.ADMIN)

from . import routes  # noqa: E402,F401
