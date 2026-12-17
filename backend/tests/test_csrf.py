"""CSRF tests: every write needs a token bound to the session."""

from conftest import STRONG_PASSWORD


def test_login_without_csrf_token_is_rejected(client, make_user):
    make_user(email="nocsrf@example.com")
    response = client.post(
        "/api/auth/login",
        json={"email": "nocsrf@example.com", "password": STRONG_PASSWORD},
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "csrf_failed"


def test_register_without_csrf_token_is_rejected(client):
    response = client.post(
        "/api/auth/register",
        json={"email": "nocsrf2@example.com", "password": STRONG_PASSWORD, "role": "donor"},
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "csrf_failed"


def test_logout_without_csrf_token_is_rejected(client, login):
    login(email="logout-csrf@example.com")
    response = client.post("/api/auth/logout")
    assert response.status_code == 400
    assert response.get_json()["code"] == "csrf_failed"
    # The session is still alive because the request was refused.
    assert client.get("/api/auth/me").status_code == 200


def test_csrf_token_from_another_session_is_rejected(client, api, make_user):
    """A token is bound to one session, so it cannot be reused elsewhere."""
    make_user(email="cross@example.com")

    foreign_token = api("get", "/api/auth/csrf").get_json()["csrf_token"]

    attacker = client.application.test_client()
    attacker.get("/api/auth/csrf")
    response = attacker.post(
        "/api/auth/login",
        json={"email": "cross@example.com", "password": STRONG_PASSWORD},
        headers={"X-CSRFToken": foreign_token},
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "csrf_failed"


def test_valid_csrf_token_allows_the_write(client, api, make_user):
    make_user(email="good-csrf@example.com")
    response = api(
        "post",
        "/api/auth/login",
        json={"email": "good-csrf@example.com", "password": STRONG_PASSWORD},
    )
    assert response.status_code == 200
