"""Authentication tests: registration, login, logout, password handling."""

import sqlalchemy as sa

from app.extensions import db
from app.models import Role, User, UserStatus
from conftest import STRONG_PASSWORD


def test_register_donor_returns_201_and_no_password(api):
    response = api(
        "post",
        "/api/auth/register",
        json={
            "email": "Donor@Example.com",
            "password": STRONG_PASSWORD,
            "role": "donor",
        },
    )
    assert response.status_code == 201
    body = response.get_json()
    assert body["user"]["role"] == "DONOR"
    assert body["user"]["email"] == "donor@example.com"
    raw = response.get_data(as_text=True)
    assert "password" not in raw
    assert "argon2" not in raw


def test_register_does_not_log_the_user_in(api, client):
    api(
        "post",
        "/api/auth/register",
        json={"email": "new@example.com", "password": STRONG_PASSWORD, "role": "donor"},
    )
    response = client.get("/api/auth/me")
    assert response.status_code == 401


def test_register_duplicate_email_is_case_insensitive(api):
    first = api(
        "post",
        "/api/auth/register",
        json={"email": "dup@example.com", "password": STRONG_PASSWORD, "role": "donor"},
    )
    assert first.status_code == 201

    second = api(
        "post",
        "/api/auth/register",
        json={"email": "DUP@Example.com", "password": STRONG_PASSWORD, "role": "donor"},
    )
    assert second.status_code == 409
    assert second.get_json()["code"] == "email_taken"


def test_register_rejects_weak_password(api):
    response = api(
        "post",
        "/api/auth/register",
        json={"email": "weak@example.com", "password": "short", "role": "donor"},
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "weak_password"


def test_register_rejects_bad_email(api):
    response = api(
        "post",
        "/api/auth/register",
        json={"email": "not-an-email", "password": STRONG_PASSWORD, "role": "donor"},
    )
    assert response.status_code == 400


def test_register_cannot_create_admin(api):
    response = api(
        "post",
        "/api/auth/register",
        json={"email": "sneaky@example.com", "password": STRONG_PASSWORD, "role": "admin"},
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "invalid_role"


def test_password_is_hashed_with_argon2(app, make_user):
    make_user(email="hash@example.com")
    with app.app_context():
        stored = db.session.scalar(sa.text("SELECT password_hash FROM users"))
    assert stored.startswith("$argon2")
    assert STRONG_PASSWORD not in stored


def test_login_and_me(api, client, make_user):
    make_user(email="login@example.com")

    response = api(
        "post",
        "/api/auth/login",
        json={"email": "Login@Example.com", "password": STRONG_PASSWORD},
    )
    assert response.status_code == 200
    assert response.get_json()["user"]["email"] == "login@example.com"

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.get_json()["user"]["role"] == "DONOR"


def test_login_with_wrong_password_is_generic(api, make_user):
    make_user(email="wrong@example.com")
    response = api(
        "post",
        "/api/auth/login",
        json={"email": "wrong@example.com", "password": "Wr0ngPassw0rd!"},
    )
    assert response.status_code == 401
    assert response.get_json()["error"] == "Email or password is incorrect."


def test_login_with_unknown_email_uses_the_same_message(api):
    response = api(
        "post",
        "/api/auth/login",
        json={"email": "ghost@example.com", "password": STRONG_PASSWORD},
    )
    assert response.status_code == 401
    assert response.get_json()["error"] == "Email or password is incorrect."


def test_suspended_account_cannot_log_in(api, make_user):
    make_user(email="suspended@example.com", status=UserStatus.SUSPENDED)
    response = api(
        "post",
        "/api/auth/login",
        json={"email": "suspended@example.com", "password": STRONG_PASSWORD},
    )
    assert response.status_code == 403
    assert response.get_json()["code"] == "account_suspended"


def test_logout_ends_the_session(api, client, login):
    login(email="bye@example.com")
    assert client.get("/api/auth/me").status_code == 200

    response = api("post", "/api/auth/logout")
    assert response.status_code == 200

    assert client.get("/api/auth/me").status_code == 401


def test_me_requires_login(client):
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.get_json()["code"] == "not_authenticated"


def test_register_requires_a_json_body(api):
    response = api("post", "/api/auth/register", json=None)
    assert response.status_code == 400
