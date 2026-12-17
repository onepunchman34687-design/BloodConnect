"""Application factory.

``create_app`` builds a Flask app, binds the extensions, registers the
blueprints and checks the configuration. Tests call it with "testing", the
development server calls it with "development".

No business rule lives here. Business rules live in services (for example
``app.auth.service``) so they can be tested without HTTP.
"""

import logging
import os
from urllib.parse import urlsplit

import sqlalchemy as sa
from flask import Flask, jsonify, request
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from .common.errors import register_error_handlers
from .config import get_config
from .extensions import cors, csrf, db, limiter, migrate, server_session

log = logging.getLogger(__name__)

_WEAK_SECRET_MARKERS = ("replace-with", "changeme", "change-me", "example", "test-secret")
_WEAK_INTEGRATION_KEYS = {"dev-smartqueue-key", "test-integration-key", "changeme", "change-me"}
_SHARED_RATE_LIMIT_SCHEMES = {"redis", "rediss", "memcached", "mongodb"}


def _database_url(uri: str):
    try:
        return make_url(uri)
    except ArgumentError:
        raise RuntimeError("SQLALCHEMY_DATABASE_URI is not a valid database URL.") from None


def _validate_secret(secret: str) -> None:
    lowered = secret.lower()
    weak = (
        len(secret) < 32
        or any(marker in lowered for marker in _WEAK_SECRET_MARKERS)
        or len(set(secret)) < 8
    )
    if weak:
        raise RuntimeError(
            "SECRET_KEY must be a random value of at least 32 characters "
            "and must not be a placeholder. "
            'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(48))"'
        )


def _validate_integration_settings(app: Flask) -> None:
    """Check credentials only for integrations that are switched on."""
    smartqueue_url = str(app.config.get("SMARTQUEUE_URL") or "").strip()
    if smartqueue_url:
        key = str(app.config.get("SMARTQUEUE_API_KEY") or "").strip()
        if len(key) < 16 or key.lower() in _WEAK_INTEGRATION_KEYS:
            raise RuntimeError(
                "SMARTQUEUE_URL is set, so SMARTQUEUE_API_KEY must be a strong "
                "random key of at least 16 characters. Leave SMARTQUEUE_URL empty "
                "to disable SmartQueue."
            )

    integration_key = str(app.config.get("INTEGRATION_API_KEY") or "").strip()
    if integration_key and (
        len(integration_key) < 16 or integration_key.lower() in _WEAK_INTEGRATION_KEYS
    ):
        raise RuntimeError(
            "INTEGRATION_API_KEY must be a strong random key of at least 16 characters, "
            "or empty to disable the SmartQueue donor integration."
        )

    smtp_host = str(app.config.get("SMTP_HOST") or "").strip()
    if smtp_host:
        try:
            smtp_port = int(app.config.get("SMTP_PORT", 587))
        except (TypeError, ValueError):
            smtp_port = 0
        if not 1 <= smtp_port <= 65535:
            raise RuntimeError("SMTP_PORT must be between 1 and 65535.")
        if "@" not in str(app.config.get("SMTP_FROM") or ""):
            raise RuntimeError(
                "SMTP_HOST is set, so SMTP_FROM must be a valid sender address."
            )
        if app.config.get("SMTP_USER") and not app.config.get("SMTP_PASSWORD"):
            raise RuntimeError(
                "SMTP_USER is set, so SMTP_PASSWORD is required."
            )

    vapid_public = str(app.config.get("VAPID_PUBLIC_KEY") or "").strip()
    vapid_private = str(app.config.get("VAPID_PRIVATE_KEY") or "").strip()
    if bool(vapid_public) != bool(vapid_private):
        raise RuntimeError(
            "Web push needs both VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY, or neither."
        )
    if vapid_private:
        if not vapid_private.lstrip().startswith("-----BEGIN") and not os.path.isfile(
            vapid_private
        ):
            raise RuntimeError(
                "VAPID_PRIVATE_KEY must be a PEM file that exists, or PEM text."
            )
        subject = str(app.config.get("VAPID_SUBJECT") or "").strip()
        if not (subject.startswith("mailto:") or subject.startswith("https://")):
            raise RuntimeError(
                "VAPID_SUBJECT must be a contact mailto: or https: address when web push is enabled."
            )


def _validate_config(app: Flask) -> None:
    """Stop at start-up instead of failing silently later."""
    _validate_secret(str(app.config.get("SECRET_KEY") or ""))

    uri = str(app.config.get("SQLALCHEMY_DATABASE_URI") or "").strip()
    if not uri:
        if app.config.get("TESTING"):
            raise RuntimeError(
                "No test database configured. Set TEST_DATABASE_URL to an isolated "
                "PostgreSQL database whose name contains 'test'."
            )
        raise RuntimeError(
            "No database configured. Set DATABASE_URL (and TEST_DATABASE_URL for tests)."
        )

    parsed = _database_url(uri)
    if parsed.get_backend_name() != "postgresql":
        raise RuntimeError("The database must be PostgreSQL (postgresql+psycopg://...).")

    if app.config.get("TESTING"):
        database_name = (parsed.database or "").lower()
        if "test" not in database_name:
            raise RuntimeError(
                "The test database name must contain 'test'. "
                "This guard stops tests from wiping a real database."
            )
        configured_app_uri = str(os.environ.get("DATABASE_URL") or "").strip()
        if configured_app_uri:
            try:
                app_db = make_url(configured_app_uri).database or ""
            except ArgumentError:
                app_db = ""
            if app_db and app_db == (parsed.database or ""):
                raise RuntimeError(
                    "TEST_DATABASE_URL must not point at the development/production database."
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

        if "CHANGE_ME" in uri.upper() or (parsed.password and str(parsed.password) in {"change-me", "changeme"}):
            raise RuntimeError("DATABASE_URL still contains a placeholder password.")

        origin = str(app.config.get("FRONTEND_ORIGIN") or "").strip()
        origin_parts = urlsplit(origin)
        if origin_parts.scheme != "https" or not origin_parts.netloc or "*" in origin:
            raise RuntimeError(
                "FRONTEND_ORIGIN must be an explicit https:// origin in production."
            )

        rate_limit_uri = str(app.config.get("RATELIMIT_STORAGE_URI") or "").strip()
        rate_scheme = urlsplit(rate_limit_uri).scheme.lower()
        if rate_scheme not in _SHARED_RATE_LIMIT_SCHEMES:
            raise RuntimeError(
                "Production rate limiting needs a shared storage URI such as "
                "redis://host:6379/0 so limits apply across workers. "
                "Set RATELIMIT_STORAGE_URI to a shared backend."
            )

        if str(app.config.get("MATCHING_MODE", "disabled")).strip().lower() != "disabled":
            raise RuntimeError(
                "MATCHING_MODE must be disabled in production until a qualified "
                "blood-bank medical officer reviews and approves matching rules."
            )

        try:
            max_attempts = int(app.config.get("DELIVERY_MAX_ATTEMPTS", 3))
        except (TypeError, ValueError):
            max_attempts = 0
        if not 1 <= max_attempts <= 10:
            raise RuntimeError("DELIVERY_MAX_ATTEMPTS must be between 1 and 10.")

        _validate_integration_settings(app)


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
