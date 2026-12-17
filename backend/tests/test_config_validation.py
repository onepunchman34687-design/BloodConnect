"""Production and testing configuration validation."""

import pytest
from flask import Flask

from app import _validate_config
from app.config import ProductionConfig, TestingConfig


def _production_app(**overrides):
    config = {
        "ENV_NAME": "production",
        "TESTING": False,
        "SECRET_KEY": "bc-prod-7f3a9c2e4b6d8a1f0c5e7d9b2a4f6c8e1d3b",
        "SQLALCHEMY_DATABASE_URI": (
            "postgresql+psycopg://bloodconnect:very-long-db-password@db.example/bloodconnect"
        ),
        "SESSION_COOKIE_SECURE": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "FRONTEND_ORIGIN": "https://bloodconnect.example",
        "RATELIMIT_STORAGE_URI": "redis://redis.internal:6379/0",
        "MATCHING_MODE": "disabled",
        "DELIVERY_MAX_ATTEMPTS": 3,
        "SMARTQUEUE_URL": "",
        "SMARTQUEUE_API_KEY": "",
        "INTEGRATION_API_KEY": "",
        "SMTP_HOST": "",
        "SMTP_PORT": 587,
        "SMTP_USER": "",
        "SMTP_PASSWORD": "",
        "SMTP_FROM": "no-reply@bloodconnect.example",
        "VAPID_PUBLIC_KEY": "",
        "VAPID_PRIVATE_KEY": "",
        "VAPID_SUBJECT": "mailto:admin@bloodconnect.example",
    }
    config.update(overrides)
    app = Flask(__name__)
    app.config.update(config)
    return app


def test_valid_production_config_with_optional_integrations_disabled():
    app = _production_app()
    _validate_config(app)


def test_valid_production_config_with_enabled_integrations():
    app = _production_app(
        SMTP_HOST="smtp.example",
        SMTP_USER="mailer",
        SMTP_PASSWORD="strong-smtp-password",
        SMTP_FROM="no-reply@bloodconnect.example",
        VAPID_PUBLIC_KEY="public-key-material",
        VAPID_PRIVATE_KEY="-----BEGIN PRIVATE KEY-----\nnot-a-real-key\n-----END PRIVATE KEY-----\n",
        VAPID_SUBJECT="mailto:alerts@bloodconnect.example",
        SMARTQUEUE_URL="https://smartqueue.example",
        SMARTQUEUE_API_KEY="smartqueue-9f3a7c2e4b6d8a1f",
        INTEGRATION_API_KEY="integration-8a1f0c5e7d9b2a4f",
    )
    _validate_config(app)


@pytest.mark.parametrize(
    "overrides, match",
    [
        ({"SECRET_KEY": "short"}, "SECRET_KEY"),
        ({"SECRET_KEY": "replace-with-a-long-random-value"}, "SECRET_KEY"),
        ({"SECRET_KEY": "a" * 64}, "SECRET_KEY"),
        ({"SQLALCHEMY_DATABASE_URI": ""}, "No database configured"),
        (
            {"SQLALCHEMY_DATABASE_URI": "postgresql+psycopg://u:p@db/bloodconnect?x=CHANGE_ME"},
            "placeholder",
        ),
        ({"SESSION_COOKIE_SECURE": False}, "SESSION_COOKIE_SECURE"),
        ({"FRONTEND_ORIGIN": "http://bloodconnect.example"}, "FRONTEND_ORIGIN"),
        ({"RATELIMIT_STORAGE_URI": "memory://"}, "RATELIMIT_STORAGE_URI"),
        ({"MATCHING_MODE": "demo"}, "MATCHING_MODE"),
        ({"SMARTQUEUE_URL": "https://smartqueue.example"}, "SMARTQUEUE_API_KEY"),
        ({"SMARTQUEUE_URL": "https://smartqueue.example", "SMARTQUEUE_API_KEY": "dev-smartqueue-key"}, "SMARTQUEUE_API_KEY"),
        ({"INTEGRATION_API_KEY": "changeme"}, "INTEGRATION_API_KEY"),
        ({"SMTP_HOST": "smtp.example", "SMTP_USER": "mailer", "SMTP_PASSWORD": ""}, "SMTP_PASSWORD"),
        ({"VAPID_PUBLIC_KEY": "only-public"}, "VAPID_PUBLIC_KEY"),
        ({"DELIVERY_MAX_ATTEMPTS": 11}, "DELIVERY_MAX_ATTEMPTS"),
    ],
)
def test_invalid_production_config_is_refused(overrides, match):
    app = _production_app(**overrides)
    with pytest.raises(RuntimeError, match=match):
        _validate_config(app)


def test_testing_config_does_not_use_the_testing_secret_in_production():
    assert TestingConfig.SECRET_KEY
    assert TestingConfig.SECRET_KEY != ProductionConfig.SECRET_KEY


def test_testing_validation_needs_no_development_secret_or_database(monkeypatch):
    app = Flask(__name__)
    app.config.from_object(TestingConfig)
    app.config["SQLALCHEMY_DATABASE_URI"] = (
        "postgresql+psycopg://bloodconnect:pw@127.0.0.1:5432/bloodconnect_test"
    )
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    _validate_config(app)


def test_testing_requires_a_dedicated_test_database(monkeypatch):
    app = Flask(__name__)
    app.config.from_object(TestingConfig)
    app.config["SQLALCHEMY_DATABASE_URI"] = ""
    # Even with a development database configured, tests still need their own.
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://bloodconnect:pw@127.0.0.1:5432/bloodconnect",
    )
    with pytest.raises(RuntimeError, match="TEST_DATABASE_URL"):
        _validate_config(app)


def test_testing_database_must_be_postgresql():
    app = Flask(__name__)
    app.config.from_object(TestingConfig)
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///bloodconnect_test.db"
    with pytest.raises(RuntimeError, match="PostgreSQL"):
        _validate_config(app)


def test_testing_database_name_must_contain_test():
    app = Flask(__name__)
    app.config.from_object(TestingConfig)
    app.config["SQLALCHEMY_DATABASE_URI"] = (
        "postgresql+psycopg://bloodconnect:pw@127.0.0.1:5432/bloodconnect"
    )
    with pytest.raises(RuntimeError, match="contain 'test'"):
        _validate_config(app)


def test_testing_database_cannot_match_the_app_database(monkeypatch):
    app = Flask(__name__)
    app.config.from_object(TestingConfig)
    app.config["SQLALCHEMY_DATABASE_URI"] = (
        "postgresql+psycopg://bloodconnect:pw@127.0.0.1:5432/bloodconnect_test"
    )
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://bloodconnect:pw@127.0.0.1:5432/bloodconnect_test",
    )
    with pytest.raises(RuntimeError, match="must not point"):
        _validate_config(app)
