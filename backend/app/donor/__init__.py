"""Donor package: profile, consent, responses and account controls."""

from flask import Blueprint

from ..auth.decorators import blueprint_role_guard
from ..models import Role

donor_bp = Blueprint("donor", __name__, url_prefix="/api/donor")
blueprint_role_guard(donor_bp, Role.DONOR)

from . import routes  # noqa: E402,F401
