"""Community features: camps, campaigns, directory and sharing."""

from flask import Blueprint

community_bp = Blueprint("community", __name__, url_prefix="/api/community")

from . import routes  # noqa: E402,F401
