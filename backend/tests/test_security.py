"""Security behaviour tests: headers, safe errors, CORS, health."""

import json


def test_api_responses_are_not_cached(client):
    response = client.get("/api/health")
    assert response.headers["Cache-Control"] == "no-store"


def test_security_headers_are_present(client):
    response = client.get("/api/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"


def test_health_reports_database_status(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "database": "ok"}


def test_unknown_route_returns_json_without_internals(client):
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    body = response.get_data(as_text=True)
    payload = json.loads(body)
    assert "error" in payload
    assert "Traceback" not in body
    assert "sqlalchemy" not in body.lower()


def test_cors_allows_only_the_configured_frontend_origin(app, client):
    allowed = app.config["FRONTEND_ORIGIN"]

    preflight = client.options(
        "/api/auth/login",
        headers={
            "Origin": allowed,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type, X-CSRFToken",
        },
    )
    assert preflight.headers.get("Access-Control-Allow-Origin") == allowed
    assert preflight.headers.get("Access-Control-Allow-Credentials") == "true"

    blocked = client.options(
        "/api/auth/login",
        headers={
            "Origin": "https://attacker.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert blocked.headers.get("Access-Control-Allow-Origin") is None


def test_no_wildcard_cors_origin(client):
    response = client.get("/api/health", headers={"Origin": "https://attacker.example"})
    assert response.headers.get("Access-Control-Allow-Origin") != "*"
