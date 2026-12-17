"""Authentication package: blueprint, service and access decorators."""

from flask import Blueprint

# All authentication endpoints live under /api/auth.
auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

# Imported after the blueprint exists so routes can import it back.
from . import routes  # noqa: E402,F401
