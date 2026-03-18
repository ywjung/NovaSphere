from fastapi.testclient import TestClient
from uuid import uuid4

from app.main import app  # noqa: E402


def _login(client: TestClient, username: str = "admin", password: str = "admin1234!"):
    response = client.post("/login", data={"username": username, "password": password}, follow_redirects=False)
    assert response.status_code == 303
    csrf_token = client.cookies.get("itam_csrf")
    assert csrf_token
    client.headers.update({"X-CSRF-Token": csrf_token, "Origin": "http://testserver"})


def _seed_reference_data(client: TestClient):
    response = client.post("/api/v1/references/seed-from-sample")
    assert response.status_code == 200


def _create_license(client: TestClient, software_name: str, license_key: str, **extra):
    payload = {"software_name": software_name, "license_key": license_key, "seats_total": 10, "seats_used": 1, **extra}
    response = client.post("/api/v1/licenses", json=payload)
    assert response.status_code == 200
    return response.json()


def test_license_create_trims_required_fields_and_rejects_blank_values():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]

        create_response = client.post(
            "/api/v1/licenses",
            json={
                "software_name": f"  pytest-license-{suffix}  ",
                "license_key": f"  LIC-{suffix}  ",
                "seats_total": 12,
                "seats_used": 2,
            },
        )
        assert create_response.status_code == 200
        created = create_response.json()
        assert created["software_name"] == f"pytest-license-{suffix}"
        assert created["license_key"] == f"LIC-{suffix}"

        blank_response = client.post(
            "/api/v1/licenses",
            json={"software_name": "   ", "license_key": "   ", "seats_total": 1, "seats_used": 0},
        )
        assert blank_response.status_code == 400
        assert blank_response.json()["detail"] == "소프트웨어명은 비워둘 수 없습니다."


def test_license_update_trims_required_fields():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        created = _create_license(client, f"license-before-{suffix}", f"LIC-BEFORE-{suffix}")

        update_response = client.patch(
            f"/api/v1/licenses/{created['id']}",
            json={"software_name": f"  license-after-{suffix}  ", "license_key": f"  LIC-AFTER-{suffix}  "},
        )
        assert update_response.status_code == 200
        updated = update_response.json()
        assert updated["software_name"] == f"license-after-{suffix}"
        assert updated["license_key"] == f"LIC-AFTER-{suffix}"

