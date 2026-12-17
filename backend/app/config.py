"""Application configuration.

Every value comes from environment variables (see ``.env.example`` in the
project root). No secret is written into this file.

A small helper layer converts environment strings into the types Flask wants
and fails loudly when a required value is missing.
"""

import os
from datetime import timedelta

from dotenv import load_dotenv

# The .env file lives in the bloodconnect/ folder, one level above backend/.
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer, got {raw!r}") from exc


def _path_or_pem(value: str) -> str:
    """The VAPID private key is either a PEM string or a file path."""
    if not value.strip():
        return ""
    if value.lstrip().startswith("-----BEGIN"):
        return value
    return value if os.path.isabs(value) else os.path.join(BASE_DIR, value)


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


class BaseConfig:
    """Settings shared by every environment.

    Importing this module must not require secrets or a database URL. The
    testing configuration supplies its own values, and create_app() validates
    the final configuration for the selected environment.
    """

    ENV_NAME = _env("FLASK_ENV", "development") or "development"

    # --- Core ---
    # Validated at start-up in app._validate_config().
    SECRET_KEY = _env("SECRET_KEY")
    JSON_SORT_KEYS = False

    # --- Database ---
    SQLALCHEMY_DATABASE_URI = _env("DATABASE_URL")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,   # drop dead connections instead of failing a request
        "pool_recycle": 280,
    }

    # --- Sessions: server side, stored in PostgreSQL ---
    SESSION_TYPE = "sqlalchemy"
    SESSION_SQLALCHEMY_TABLE = "sessions"
    SESSION_PERMANENT = True
    PERMANENT_SESSION_LIFETIME = timedelta(
        minutes=_env_int("SESSION_LIFETIME_MINUTES", 60)
    )
    SESSION_COOKIE_NAME = "bc_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = _env_flag("SESSION_COOKIE_SECURE", False)
    SESSION_COOKIE_SAMESITE = os.environ.get("SESSION_COOKIE_SAMESITE", "Lax")
    SESSION_COOKIE_PATH = "/"

    # --- CSRF: token kept in the session, sent back in a header ---
    WTF_CSRF_ENABLED = True
    WTF_CSRF_HEADERS = ["X-CSRFToken", "X-CSRF-Token"]
    WTF_CSRF_TIME_LIMIT = None   # the token lives as long as the session
    WTF_CSRF_SSL_STRICT = False

    # --- CORS: one named frontend origin, credentials allowed ---
    FRONTEND_ORIGIN = os.environ.get("FRONTEND_ORIGIN", "http://127.0.0.1:5173")

    # --- Rate limiting ---
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True
    RATELIMIT_ENABLED = True
    LOGIN_RATE_LIMIT = os.environ.get("LOGIN_RATE_LIMIT", "10 per minute")
    REGISTER_RATE_LIMIT = os.environ.get("REGISTER_RATE_LIMIT", "20 per hour")
    CSRF_TOKEN_RATE_LIMIT = os.environ.get("CSRF_TOKEN_RATE_LIMIT", "120 per minute")

    # --- Password policy ---
    PASSWORD_MIN_LENGTH = _env_int("PASSWORD_MIN_LENGTH", 10)
    PASSWORD_MAX_LENGTH = 128

    # --- Files (hospital licences, requisition slips) ---
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    UPLOAD_DIR = os.environ.get(
        "UPLOAD_DIR", os.path.join(BASE_DIR, "backend", "var", "uploads")
    )
    ALLOWED_DOCUMENT_TYPES = {"pdf", "png", "jpg", "jpeg"}

    # --- Matching ---
    # "disabled": no automatic alerts (default, safest).
    # "demo": synthetic rules for tests and the offline demonstration, labelled
    #         DEMO/TEST ONLY. Never medically approved. Never for real use.
    MATCHING_MODE = os.environ.get("MATCHING_MODE", "disabled")
    CONSENT_VERSION = os.environ.get("CONSENT_VERSION", "1.0")

    # --- Scheduler (separate process) ---
    SCHEDULER_POLL_SECONDS = _env_int("SCHEDULER_POLL_SECONDS", 10)
    DELIVERY_PROCESSING_TIMEOUT_SECONDS = _env_int("DELIVERY_PROCESSING_TIMEOUT_SECONDS", 120)
    DELIVERY_MAX_ATTEMPTS = _env_int("DELIVERY_MAX_ATTEMPTS", 3)

    # --- SmartQueue link (optional) ---
    # Empty URL turns the link off. A SmartQueue outage never blocks a visit.
    SMARTQUEUE_URL = _env("SMARTQUEUE_URL").rstrip("/")
    SMARTQUEUE_API_KEY = _env("SMARTQUEUE_API_KEY")
    SMARTQUEUE_TIMEOUT_SECONDS = _env_int("SMARTQUEUE_TIMEOUT_SECONDS", 3)
    SMARTQUEUE_MAX_ATTEMPTS = _env_int("SMARTQUEUE_MAX_ATTEMPTS", 2)
    # Key that SmartQueue sends to /api/integration (donor side). Empty = off.
    INTEGRATION_API_KEY = _env("INTEGRATION_API_KEY", "dev-smartqueue-key")

    # --- Email (optional in development) ---
    SMTP_HOST = _env("SMTP_HOST")
    SMTP_PORT = _env_int("SMTP_PORT", 587)
    SMTP_USER = _env("SMTP_USER")
    SMTP_PASSWORD = _env("SMTP_PASSWORD")
    SMTP_FROM = _env("SMTP_FROM", "no-reply@bloodconnect.local")
    SMTP_USE_TLS = _env_flag("SMTP_USE_TLS", True)

    # --- Web push (optional; needs VAPID keys) ---
    VAPID_PUBLIC_KEY = _env("VAPID_PUBLIC_KEY")
    VAPID_PRIVATE_KEY = _path_or_pem(_env("VAPID_PRIVATE_KEY"))
    VAPID_SUBJECT = _env("VAPID_SUBJECT", "mailto:admin@bloodconnect.local")


class DevelopmentConfig(BaseConfig):
    ENV_NAME = "development"
    DEBUG = True


class TestingConfig(BaseConfig):
    """Tests always run against their own database.

    Tests do not read the development or production SECRET_KEY or DATABASE_URL.
    A dedicated TEST_DATABASE_URL is still required; create_app() refuses to
    start when it is missing, or when its database name does not contain
    'test'. This keeps a test run away from real data.
    """

    ENV_NAME = "testing"
    TESTING = True
    DEBUG = False
    # A fixed, non-secret value for tests only. Production validation rejects it.
    SECRET_KEY = "bloodconnect-testing-only-secret-key-not-for-production-use"
    SQLALCHEMY_DATABASE_URI = _env("TEST_DATABASE_URL")
    SESSION_COOKIE_SECURE = False
    RATELIMIT_ENABLED = False   # rate limits must not make tests flaky
    # Tests never call a real external service; tests stub those calls.
    SMARTQUEUE_URL = ""
    SMARTQUEUE_API_KEY = ""
    SMTP_HOST = ""
    SMTP_USER = ""
    SMTP_PASSWORD = ""
    VAPID_PUBLIC_KEY = ""
    VAPID_PRIVATE_KEY = ""
    INTEGRATION_API_KEY = "test-integration-key"


class ProductionConfig(BaseConfig):
    ENV_NAME = "production"
    DEBUG = False
    TESTING = False
    SESSION_COOKIE_SECURE = True   # HTTPS is mandatory in production
    PREFERRED_URL_SCHEME = "https"
    # Production must set the key explicitly; empty turns the SmartQueue donor API off.
    INTEGRATION_API_KEY = _env("INTEGRATION_API_KEY")


CONFIGS = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(name: str | None = None):
    name = (name or os.environ.get("FLASK_ENV") or "development").strip().lower()
    if name == "test":
        name = "testing"
    if name not in CONFIGS:
        raise RuntimeError(
            f"Unknown FLASK_ENV {name!r}. Use one of: {', '.join(CONFIGS)}."
        )
    return CONFIGS[name]
