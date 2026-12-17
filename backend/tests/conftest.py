"""Shared test fixtures.

Tests always run against a separate PostgreSQL database (TEST_DATABASE_URL).
The database name must contain "test"; create_app refuses to run otherwise, so
a test run can never wipe a real database.
"""

import os
import re
from datetime import datetime, timedelta, timezone
from io import BytesIO
from types import SimpleNamespace

import pytest
import sqlalchemy as sa

from app import create_app
from app.auth import service as auth_service
from app.common import clock as app_clock
from app.extensions import db
from app.models import (
    BloodRequest,
    DonorProfile,
    Hospital,
    Role,
    User,
    UserStatus,
)
from app.scheduler.jobs import run_once

STRONG_PASSWORD = "Str0ngPassw0rd!"

# Small valid PDFs for tests. Upload validation checks header, startxref and EOF.
SAMPLE_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\nstartxref\n0\n%%EOF\n"
SAMPLE_REQUISITION_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\nstartxref\n0\n%%EOF\n"


def _create_session_table(app) -> None:
    """Ensure the Flask-Session table exists.

    The real application creates this table with an Alembic migration.
    Flask-Session also creates it if it is missing, so tests do not depend on
    migration state.
    """
    interface = app.session_interface
    table = getattr(interface, "sql_session_model", None)
    if table is not None:
        with app.app_context():
            table.__table__.create(bind=db.engine, checkfirst=True)


@pytest.fixture(scope="session")
def app():
    application = create_app("testing")
    with application.app_context():
        db.drop_all()
        db.create_all()
        _create_session_table(application)
    yield application
    with application.app_context():
        db.drop_all()


@pytest.fixture(autouse=True)
def clean_database(app):
    """Empty every table after each test."""
    yield
    with app.app_context():
        db.session.rollback()
        # Break the request/round link first: the two tables point at each other.
        db.session.execute(sa.text("UPDATE blood_requests SET current_round_id = NULL"))
        db.session.commit()
        for table in reversed(db.metadata.sorted_tables):
            db.session.execute(table.delete())
        db.session.execute(sa.text("DELETE FROM sessions"))
        db.session.commit()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def csrf(client):
    """Return a CSRF token bound to the client's current session."""

    def _token() -> str:
        response = client.get("/api/auth/csrf")
        assert response.status_code == 200, response.get_data(as_text=True)
        return response.get_json()["csrf_token"]

    return _token


@pytest.fixture
def api(client, csrf):
    """Call the API as JSON, adding the CSRF header on write requests."""

    def _call(method: str, url: str, json=None, with_token: bool = True, headers=None):
        request_headers = dict(headers or {})
        if with_token and method.upper() not in {"GET", "HEAD", "OPTIONS"}:
            request_headers["X-CSRFToken"] = csrf()
        return client.open(url, method=method.upper(), json=json, headers=request_headers)

    return _call


@pytest.fixture
def make_user(app):
    """Create an account directly in the database."""

    def _make(
        email: str = "user@example.com",
        password: str = STRONG_PASSWORD,
        role: Role = Role.DONOR,
        status: UserStatus = UserStatus.ACTIVE,
    ) -> str:
        with app.app_context():
            user = User(email=email.lower(), role=role, status=status)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            return str(user.id)

    return _make


@pytest.fixture
def login(api, client, make_user):
    """Create an account and log the test client in."""

    def _login(
        email: str = "user@example.com",
        role: Role = Role.DONOR,
        password: str = STRONG_PASSWORD,
    ) -> str:
        user_id = make_user(email=email, password=password, role=role)
        response = api(
            "post", "/api/auth/login", json={"email": email, "password": password}
        )
        assert response.status_code == 200, response.get_data(as_text=True)
        return user_id

    return _login


def expire_all_sessions(app) -> None:
    """Move every stored session expiry into the past."""
    with app.app_context():
        db.session.execute(
            sa.text("UPDATE sessions SET expiry = :when"),
            {"when": datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)},
        )
        db.session.commit()


def session_rows(app):
    with app.app_context():
        return db.session.execute(
            sa.text("SELECT session_id, expiry FROM sessions")
        ).all()


def session_cookie_header(response) -> str:
    """Return the Set-Cookie header for the session cookie."""
    for header in response.headers.getlist("Set-Cookie"):
        if header.startswith("bc_session="):
            return header
    return ""


# --- Phase 2-6 fixtures ------------------------------------------------------

FIXED_NOW = datetime(2026, 6, 1, 9, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def frozen_clock(app):
    """Freeze the application clock so no test waits for a real interval."""
    app_clock.set_test_clock(app, FIXED_NOW)
    yield FIXED_NOW
    app_clock.clear_test_clock(app)


@pytest.fixture(autouse=True)
def demo_rules(app):
    """Use the labelled DEMO rule set. The production set is empty on purpose."""
    app.config["MATCHING_MODE"] = "demo"
    yield
    app.config["MATCHING_MODE"] = "disabled"


@pytest.fixture
def api_factory(app):
    """A separate client with its own cookie jar, for multi-user tests."""

    def _factory():
        test_client = app.test_client()

        def call(method, url, json=None, data=None, content_type=None):
            headers = {}
            if method.upper() not in {"GET", "HEAD", "OPTIONS"}:
                token = test_client.get("/api/auth/csrf").get_json()["csrf_token"]
                headers["X-CSRFToken"] = token
            if data is not None:
                return test_client.open(
                    url, method=method.upper(), data=data,
                    content_type=content_type, headers=headers,
                )
            return test_client.open(url, method=method.upper(), json=json, headers=headers)

        return call

    return _factory


@pytest.fixture
def login_client(api_factory, make_user):
    """Create an account and return an API callable logged in as that account."""

    def _login(email: str, role: Role, password: str = STRONG_PASSWORD) -> callable:
        make_user(email=email, password=password, role=role)
        call = api_factory()
        response = call("post", "/api/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.get_data(as_text=True)
        return call

    return _login


@pytest.fixture
def lookup(app):
    """Small database helper for ids and counts."""

    def _scalar(model, **filters):
        with app.app_context():
            query = sa.select(model)
            for key, value in filters.items():
                query = query.where(getattr(model, key) == value)
            return db.session.scalar(query)

    def _count(model, **filters) -> int:
        with app.app_context():
            query = sa.select(sa.func.count()).select_from(model)
            for key, value in filters.items():
                query = query.where(getattr(model, key) == value)
            return int(db.session.scalar(query) or 0)

    return SimpleNamespace(get=_scalar, count=_count)


@pytest.fixture
def donor(login_client, app):
    """Create a donor through the public API, with a complete profile."""

    def _make(
        email: str = "donor1@example.com",
        blood_group: str = "O+",
        latitude: float = 12.9716,
        longitude: float = 77.5946,
        consent: bool = True,
        available: bool = True,
        alerts: bool = True,
        last_donation: str | None = None,
        date_of_birth: str = "1995-05-05",
        full_name: str = "Asha Rao",
    ):
        call = login_client(email, Role.DONOR)
        response = call("put", "/api/donor/profile", json={
            "full_name": full_name,
            "phone": "9876543210",
            "blood_group": blood_group,
            "date_of_birth": date_of_birth,
            "latitude": latitude,
            "longitude": longitude,
            "location_label": "Indiranagar, Bengaluru",
        })
        assert response.status_code == 200, response.get_data(as_text=True)

        if last_donation:
            response = call("put", "/api/donor/donation-history",
                            json={"last_donation_date": last_donation})
            assert response.status_code == 200, response.get_data(as_text=True)
        if consent:
            response = call("post", "/api/donor/consent", json={"accepted": True})
            assert response.status_code == 200, response.get_data(as_text=True)
        if available:
            response = call("patch", "/api/donor/availability", json={"is_available": True})
            assert response.status_code == 200, response.get_data(as_text=True)
        if alerts:
            response = call("patch", "/api/donor/alerts", json={"alerts_enabled": True})
            assert response.status_code == 200, response.get_data(as_text=True)

        with app.app_context():
            profile = db.session.scalar(
                sa.select(DonorProfile).where(
                    DonorProfile.user_id == sa.select(User.id).where(User.email == email).scalar_subquery()
                )
            )
            user_id = str(profile.user_id)
            profile_id = str(profile.id)

        return SimpleNamespace(
            call=call, email=email, profile_id=profile_id, user_id=user_id
        )

    return _make


HOSPITAL_DETAILS = {
    "name": "City General Hospital",
    "address": "12 MG Road, Bengaluru 560001",
    "representative_name": "Dr Meera Nair",
    "phone": "+91 80 1234 5678",
    "contact_email": "bloodbank@citygeneral.example",
    "latitude": 12.9611,
    "longitude": 77.5940,
    "arrival_instructions": "Ask for the blood bank on the second floor.",
}


@pytest.fixture
def admin(login_client):
    return login_client("admin@bloodconnect.local", Role.ADMIN)


@pytest.fixture
def hospital(login_client, admin, app):
    """Create a hospital, upload a licence, submit it and (by default) approve it."""

    def _make(email: str = "hospital1@example.com", approved: bool = True, **overrides):
        call = login_client(email, Role.HOSPITAL)
        details = {**HOSPITAL_DETAILS, **overrides}

        response = call("put", "/api/hospital/profile", json=details)
        assert response.status_code == 200, response.get_data(as_text=True)

        response = call(
            "post",
            "/api/hospital/documents",
            data={"doc_type": "LICENCE", "file": (BytesIO(SAMPLE_PDF), "licence.pdf")},
            content_type="multipart/form-data",
        )
        assert response.status_code == 201, response.get_data(as_text=True)

        response = call("post", "/api/hospital/submit-verification")
        assert response.status_code == 200, response.get_data(as_text=True)

        with app.app_context():
            row = db.session.scalar(
                sa.select(Hospital).where(
                    Hospital.user_id == sa.select(User.id).where(User.email == email).scalar_subquery()
                )
            )
            hospital_id = str(row.id)
            user_id = str(row.user_id)

        if approved:
            response = admin("post", f"/api/admin/hospitals/{hospital_id}/approve")
            assert response.status_code == 200, response.get_data(as_text=True)

        return SimpleNamespace(
            call=call, email=email, hospital_id=hospital_id, user_id=user_id
        )

    return _make


@pytest.fixture
def make_request(app):
    """Create a blood request (with a requisition slip) and optionally start a round."""

    def _make(
        hospital_row,
        target: int = 1,
        urgency: str = "URGENT",
        blood_group: str = "O+",
        component: str = "WHOLE_BLOOD",
        patient_reference: str | None = None,
        required_in_hours: int = 6,
        start_round: bool = True,
        units: int = 2,
    ):
        required_by = FIXED_NOW + timedelta(hours=required_in_hours)
        data = {
            "patient_reference": patient_reference or f"P-{uuid4().hex[:6]}",
            "blood_group": blood_group,
            "component": component,
            "urgency": urgency,
            "units_required": str(units),
            "acceptance_target": str(target),
            "required_by": required_by.isoformat(),
            "requisition": (BytesIO(SAMPLE_REQUISITION_PDF), "requisition.pdf"),
        }
        response = hospital_row.call(
            "post", "/api/hospital/requests", data=data, content_type="multipart/form-data"
        )
        assert response.status_code == 201, response.get_data(as_text=True)
        request_id = response.get_json()["request"]["id"]

        if start_round:
            response = hospital_row.call("post", f"/api/hospital/requests/{request_id}/rounds")
            assert response.status_code == 201, response.get_data(as_text=True)

        return request_id

    return _make


@pytest.fixture
def poll(app):
    """Run one scheduler poll inside an application context."""

    def _poll():
        with app.app_context():
            return run_once()

    return _poll


@pytest.fixture
def tick(app):
    """Move the frozen application clock forward."""

    def _tick(**kwargs):
        return app_clock.advance(app, **kwargs)

    return _tick


def uuid4():
    import uuid

    return uuid.uuid4()
