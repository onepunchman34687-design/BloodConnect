"""Application factory.

``create_app`` builds a Flask app, binds the extensions, registers the
blueprints and checks the configuration. Tests call it with "testing", the
development server calls it with "development".

No business rule lives here. Business rules live in services (for example
``app.auth.service``) so they can be tested without HTTP.
"""

import logging
import os

import sqlalchemy as sa
from flask import Flask, jsonify, request

from .common.errors import register_error_handlers
from .config import get_config
from .extensions import cors, csrf, db, limiter, migrate, server_session

log = logging.getLogger(__name__)


def _validate_config(app: Flask) -> None:
    """Stop at start-up instead of failing silently later."""
    secret = app.config.get("SECRET_KEY") or ""
    if len(secret) < 32 or secret.startswith("replace-with"):
        raise RuntimeError(
            "SECRET_KEY must be a random value of at least 32 characters. "
            'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(48))"'
        )

    uri = app.config.get("SQLALCHEMY_DATABASE_URI") or ""
    if not uri:
        raise RuntimeError(
            "No database configured. Set DATABASE_URL (and TEST_DATABASE_URL for tests)."
        )

    if app.config.get("TESTING"):
        if uri and "test" not in uri.rsplit("/", 1)[-1].lower():
            raise RuntimeError(
                "The test database name must contain 'test'. "
                "This guard stops tests from wiping a real database."
            )

    samesite = str(app.config.get("SESSION_COOKIE_SAMESITE", "Lax"))
    if samesite.lower() not in {"lax", "strict", "none"}:
        raise RuntimeError("SESSION_COOKIE_SAMESITE must be Lax, Strict or None.")
    if samesite.lower() == "none" and not app.config.get("SESSION_COOKIE_SECURE"):
        raise RuntimeError(
            "SameSite=None needs a Secure cookie. Set SESSION_COOKIE_SECURE=true "
            "and serve the site over HTTPS."
        )

    if app.config.get("ENV_NAME") == "production":
        if not app.config.get("SESSION_COOKIE_SECURE"):
            raise RuntimeError("SESSION_COOKIE_SECURE must be true in production.")
        if str(app.config.get("RATELIMIT_STORAGE_URI", "")).startswith("memory://"):
            log.warning(
                "Rate limiting uses in-memory storage. Each worker keeps its own "
                "counts. Use a shared storage for multi-worker production."
            )


def _register_security_headers(app: Flask) -> None:
    @app.after_request
    def _add_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response


def _register_health(app: Flask) -> None:
    @app.get("/api/health")
    def health():
        try:
            db.session.execute(sa.select(1))
        except Exception:  # pragma: no cover - only on a broken database
            log.exception("Health check failed")
            return (
                jsonify(status="degraded", database="unavailable"),
                503,
            )
        return jsonify(status="ok", database="ok")


def create_app(config_name: str | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(get_config(config_name))
    _validate_config(app)

    # --- Extensions ---
    db.init_app(app)

    # Import models so Flask-Migrate knows every table.
    from . import models  # noqa: F401

    migrate.init_app(app, db)
    csrf.init_app(app)
    limiter.init_app(app)

    cors.init_app(
        app,
        resources={
            r"/api/*": {
                "origins": [app.config["FRONTEND_ORIGIN"]],
                "supports_credentials": True,
                "allow_headers": ["Content-Type", "X-CSRFToken", "X-CSRF-Token"],
                "methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                "max_age": 600,
            }
        },
    )

    # Sessions are stored in PostgreSQL through Flask-Session. The SQLAlchemy
    # instance must be attached before the session interface starts.
    app.config["SESSION_SQLALCHEMY"] = db
    server_session.init_app(app)

    # --- Private upload folder (documents never sit under a public path) ---
    os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)

    # --- Blueprints ---
    from .admin import admin_bp
    from .auth import auth_bp
    from .awareness import awareness_bp
    from .community import community_bp
    from .auth.access_routes import access_bp
    from .donor import donor_bp
    from .hospital import hospital_bp
    from .integrations.routes import integration_bp
    from .notifications import notifications_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(access_bp)
    app.register_blueprint(awareness_bp)
    app.register_blueprint(community_bp)
    app.register_blueprint(donor_bp)
    app.register_blueprint(hospital_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(integration_bp)

    # --- Cross-cutting behaviour ---
    register_error_handlers(app)
    _register_security_headers(app)
    _register_health(app)

    from .cli import register_cli

    register_cli(app)

    return app
