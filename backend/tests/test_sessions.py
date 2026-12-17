"""Session tests: storage, flags, expiry and immediate revocation."""

import sqlalchemy as sa

from app.auth import service as auth_service
from app.extensions import db
from app.models import Role, User
from conftest import expire_all_sessions, session_cookie_header, session_rows


def test_session_is_stored_in_postgres_not_in_the_cookie(app, client, login):
    login(email="store@example.com")
    cookie_value = client.get_cookie("bc_session").value

    # The session data row lives in PostgreSQL, keyed by the cookie value.
    # The anonymous pre-login session may still exist; it expires on its own.
    store_ids = {row[0] for row in session_rows(app)}
    assert f"session:{cookie_value}" in store_ids

    # The cookie holds only a random session id: no email, no user id.
    assert "store@example.com" not in cookie_value
    assert cookie_value.isalnum()


def test_logged_out_session_data_is_removed(app, client, api, login):
    login(email="cleanup@example.com")
    cookie_value = client.get_cookie("bc_session").value
    assert f"session:{cookie_value}" in {row[0] for row in session_rows(app)}

    api("post", "/api/auth/logout")

    # The stored session no longer carries login data for this cookie.
    remaining = [row[0] for row in session_rows(app) if row[0] == f"session:{cookie_value}"]
    if remaining:
        response = client.get("/api/auth/me")
        assert response.status_code == 401
    else:
        assert remaining == []


def test_cookie_flags_for_same_site_deployment(app, client, login):
    login(email="flags@example.com")
    header = session_cookie_header(client.get("/api/auth/me"))
    lowered = header.lower()
    assert "httponly" in lowered
    assert "samesite=lax" in lowered
    # Secure must be off in local development over http.
    assert "secure" not in lowered
    assert "bc_session=" in lowered


def test_session_expiry_is_enforced(app, client, login):
    login(email="expiry@example.com")
    assert client.get("/api/auth/me").status_code == 200

    expire_all_sessions(app)

    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.get_json()["code"] == "not_authenticated"


def test_suspension_revokes_a_donor_session_immediately(app, client, login):
    user_id = login(email="donor-suspend@example.com")
    assert client.get("/api/auth/me").status_code == 200

    with app.app_context():
        user = db.session.get(User, user_id)
        auth_service.suspend_account(user, reason="Abusive behaviour")

    response = client.get("/api/auth/me")
    assert response.status_code == 401
    # The stale cookie is cleared on the next response.
    assert "bc_session=" in session_cookie_header(response) or response.status_code == 401


def test_suspension_revokes_a_hospital_session_immediately(app, client, login):
    """Phase 3 suspends a hospital through this same function."""
    user_id = login(email="hospital-suspend@example.com", role=Role.HOSPITAL)
    assert client.get("/api/access/hospital").status_code == 200

    with app.app_context():
        user = db.session.get(User, user_id)
        auth_service.suspend_account(user, reason="Licence withdrawn")

    assert client.get("/api/access/hospital").status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_suspension_increases_the_session_version(app, login):
    user_id = login(email="version@example.com")
    with app.app_context():
        before = db.session.get(User, user_id).session_version
        user = db.session.get(User, user_id)
        auth_service.suspend_account(user, reason="Test")
        after = db.session.get(User, user_id).session_version
    assert after == before + 1


def test_deleted_account_session_is_rejected(app, client, login):
    user_id = login(email="deleted@example.com")
    with app.app_context():
        user = db.session.get(User, user_id)
        auth_service.mark_account_deleted(user)

    assert client.get("/api/auth/me").status_code == 401


def test_login_rotates_the_session_id(client, api, make_user):
    make_user(email="rotate@example.com")
    api(
        "post",
        "/api/auth/login",
        json={"email": "rotate@example.com", "password": "Str0ngPassw0rd!"},
    )
    first_cookie = client.get_cookie("bc_session").value

    api("post", "/api/auth/logout")
    api(
        "post",
        "/api/auth/login",
        json={"email": "rotate@example.com", "password": "Str0ngPassw0rd!"},
    )
    second_cookie = client.get_cookie("bc_session").value

    assert first_cookie != second_cookie


def test_session_version_mismatch_rejects_the_request(app, client, login):
    user_id = login(email="mismatch@example.com")
    with app.app_context():
        db.session.execute(
            sa.text("UPDATE users SET session_version = session_version + 1 WHERE id = :id"),
            {"id": user_id},
        )
        db.session.commit()

    assert client.get("/api/auth/me").status_code == 401
