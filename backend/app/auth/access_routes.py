"""Role access checks.

These three endpoints exist to prove role-based access control from the
browser and in the automated tests. They return no donor or hospital data.
Phase 2 and later phases replace them with real dashboards.
"""

from flask import Blueprint, jsonify

from ..models import Role
from .decorators import login_required, role_required

access_bp = Blueprint("access", __name__, url_prefix="/api/access")


@access_bp.get("/donor")
@login_required
@role_required(Role.DONOR)
def donor_area():
    return jsonify(role="DONOR", message="Donor access confirmed.")


@access_bp.get("/hospital")
@login_required
@role_required(Role.HOSPITAL)
def hospital_area():
    return jsonify(role="HOSPITAL", message="Hospital access confirmed.")


@access_bp.get("/admin")
@login_required
@role_required(Role.ADMIN)
def admin_area():
    return jsonify(role="ADMIN", message="Administrator access confirmed.")
