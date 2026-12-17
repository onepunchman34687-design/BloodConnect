"""Public awareness content endpoints."""

from flask import Blueprint

awareness_bp = Blueprint("awareness", __name__, url_prefix="/api/awareness")

from . import routes  # noqa: E402,F401