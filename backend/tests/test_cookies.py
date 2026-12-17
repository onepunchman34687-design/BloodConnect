"""Cookie deployment tests.

The project assumes that the frontend and the backend are served from the same
site. In that case a Lax cookie is right. A cross-site deployment needs
SameSite=None together with Secure. The configuration must refuse the unsafe
combination instead of writing it silently.
"""

import pytest
from flask import Flask

from app import _validate_config
from app.config import DevelopmentConfig, ProductionConfig
from conftest import STRONG_PASSWORD


def _app_from(config_class):
    app = Flask(__name__)
    app.config.from_object(config_class)
    # Keep these validation tests independent of a developer's .env file.
    app.config["SECRET_KEY"] = "bc-cookie-9f3a7c2e4b6d8a1f0c5e7d9b2a4f6c8e"
    app.config["SQLALCHEMY_DATABASE_URI"] = (
        "postgresql+psycopg://bloodconnect:test-only@127.0.0.1:5432/bloodconnect_test"
    )
    return app


def test_samesite_none_without_secure_is_refused(monkeypatch):
    app = _app_from(DevelopmentConfig)
    app.config["SESSION_COOKIE_SAMESITE"] = "None"
    app.config["SESSION_COOKIE_SECURE"] = False

    with pytest.raises(RuntimeError, match="SameSite=None"):
        _validate_config(app)


def test_production_refuses_an_insecure_cookie():
    app = _app_from(ProductionConfig)
    app.config["SESSION_COOKIE_SECURE"] = False

    with pytest.raises(RuntimeError, match="SESSION_COOKIE_SECURE"):
        _validate_config(app)


def test_same_site_cookie_has_no_secure_flag_in_local_development(app, client):
    client.get("/api/auth/csrf")
    header = next(
        h for h in client.get("/api/auth/csrf").headers.getlist("Set-Cookie")
        if h.startswith("bc_session=")
    ).lower()
    assert "samesite=lax" in header
    assert "secure" not in header
    assert "httponly" in header


def test_secure_cookie_flag_is_added_for_https(app, client, monkeypatch):
    monkeypatch.setitem(app.config, "SESSION_COOKIE_SECURE", True)

    response = client.get("/api/auth/csrf")
    header = next(
        h for h in response.headers.getlist("Set-Cookie") if h.startswith("bc_session=")
    ).lower()
    assert "secure" in header
    assert "httponly" in header


def test_cross_site_cookie_uses_none_and_secure(app, client, monkeypatch):
    monkeypatch.setitem(app.config, "SESSION_COOKIE_SECURE", True)
    monkeypatch.setitem(app.config, "SESSION_COOKIE_SAMESITE", "None")

    response = client.get("/api/auth/csrf")
    header = next(
        h for h in response.headers.getlist("Set-Cookie") if h.startswith("bc_session=")
    ).lower()
    assert "samesite=none" in header
    assert "secure" in header


def test_session_lifetime_is_applied(app, client, login):
    from datetime import datetime, timezone

    login(email="lifetime@example.com", password=STRONG_PASSWORD)
    with app.app_context():
        import sqlalchemy as sa

        from app.extensions import db

        expiry = db.session.scalar(sa.text("SELECT max(expiry) FROM sessions"))
    assert expiry is not None
    remaining = (expiry - datetime.now(timezone.utc).replace(tzinfo=None)).total_seconds()
    # SESSION_LIFETIME_MINUTES defaults to 60 in the test configuration.
    assert 55 * 60 < remaining <= 61 * 60
