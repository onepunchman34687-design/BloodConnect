"""Authentication endpoints under /api/auth."""

from flask import current_app, g, jsonify
from flask_wtf.csrf import generate_csrf

from ..common.validation import require_json_body, require_string
from ..extensions import limiter
from . import auth_bp
from . import service
from .decorators import load_current_user, login_required


@auth_bp.before_app_request
def _load_user_before_request():
    load_current_user()


@auth_bp.get("/csrf")
@limiter.limit(lambda: current_app.config["CSRF_TOKEN_RATE_LIMIT"])
def csrf_token():
    """Return a CSRF token for the current session.

    A session cookie is created here if the browser has none. That is normal:
    the token must be bound to a session so the server can compare it.
    """
    return jsonify(csrf_token=generate_csrf())


@auth_bp.post("/register")
@limiter.limit(lambda: current_app.config["REGISTER_RATE_LIMIT"])
def register():
    data = require_json_body()
    email = require_string(data, "email", "Email")
    password = require_string(data, "password", "Password")
    role = require_string(data, "role", "Account type")

    user = service.register_user(email, password, role)

    # Registration never logs the person in and never enables donor alerts.
    return (
        jsonify(
            message="Account created. Please log in.",
            user=user.to_public_dict(),
        ),
        201,
    )


@auth_bp.post("/login")
@limiter.limit(lambda: current_app.config["LOGIN_RATE_LIMIT"])
def login():
    data = require_json_body()
    email = require_string(data, "email", "Email")
    password = require_string(data, "password", "Password")

    user = service.login(email, password)
    return jsonify(message="Logged in.", user=user.to_public_dict())


@auth_bp.post("/logout")
@login_required
def logout():
    service.end_session()
    return jsonify(message="You have been logged out.")


@auth_bp.get("/me")
@login_required
def me():
    return jsonify(user=g.user.to_public_dict())
