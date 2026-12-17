"""Role-based access control tests."""

from app.models import Role


def test_donor_reaches_donor_area_only(client, login):
    login(email="role-donor@example.com", role=Role.DONOR)

    assert client.get("/api/access/donor").status_code == 200
    assert client.get("/api/access/hospital").status_code == 403
    assert client.get("/api/access/admin").status_code == 403


def test_hospital_reaches_hospital_area_only(client, login):
    login(email="role-hospital@example.com", role=Role.HOSPITAL)

    assert client.get("/api/access/hospital").status_code == 200
    assert client.get("/api/access/donor").status_code == 403
    assert client.get("/api/access/admin").status_code == 403


def test_admin_reaches_admin_area_only(client, login):
    login(email="role-admin@example.com", role=Role.ADMIN)

    assert client.get("/api/access/admin").status_code == 200
    assert client.get("/api/access/donor").status_code == 403
    assert client.get("/api/access/hospital").status_code == 403


def test_anonymous_user_is_sent_to_login(client):
    for path in ("/api/access/donor", "/api/access/hospital", "/api/access/admin"):
        response = client.get(path)
        assert response.status_code == 401
        assert response.get_json()["code"] == "not_authenticated"


def test_forbidden_response_has_a_clear_code(client, login):
    login(email="forbidden@example.com", role=Role.DONOR)
    response = client.get("/api/access/admin")
    assert response.status_code == 403
    assert response.get_json()["code"] == "forbidden"


def test_there_is_no_endpoint_that_lists_all_users(client, login):
    """BloodConnect never exposes a donor directory."""
    login(email="directory@example.com", role=Role.ADMIN)
    for path in ("/api/users", "/api/donors", "/api/admin/users"):
        assert client.get(path).status_code == 404
