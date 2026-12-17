"""Notifications package: durable delivery, inbox and push subscriptions."""

from flask import Blueprint

from ..auth.decorators import blueprint_login_guard

notifications_bp = Blueprint("notifications", __name__, url_prefix="/api/notifications")

from . import service  # noqa: E402,F401
from .routes import register_routes  # noqa: E402

register_routes(notifications_bp)
blueprint_login_guard(notifications_bp)
