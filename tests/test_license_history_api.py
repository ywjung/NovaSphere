from fastapi.testclient import TestClient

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


def test_license_history_records_audit_metadata_for_create_update_and_memo():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)

        create_response = client.post(
            "/api/v1/licenses",
            json={
                "software_name": "pytest-license-audit",
                "license_key": "LIC-PYTEST-AUDIT-001",
                "seats_total": 20,
                "seats_used": 3,
                "vendor_name": "pytest vendor",
                "notes": "initial note",
            },
            headers={"X-Request-ID": "req-license-create"},
        )
        assert create_response.status_code == 200
        license_id = create_response.json()["id"]

        update_response = client.patch(
            f"/api/v1/licenses/{license_id}",
            json={"vendor_name": "pytest vendor updated"},
            headers={"X-Request-ID": "req-license-update"},
        )
        assert update_response.status_code == 200

        memo_response = client.patch(
            f"/api/v1/licenses/{license_id}/memo",
            json={"notes": "memo updated by pytest"},
            headers={"X-Request-ID": "req-license-memo"},
        )
        assert memo_response.status_code == 200

        history_response = client.get(f"/api/v1/licenses/{license_id}/history")
        assert history_response.status_code == 200
        history = history_response.json()

        assert [row["event_type"] for row in history[:3]] == ["memo_update", "update", "create"]

        memo_row, update_row, create_row = history[:3]

        assert memo_row["changed_by"] == "admin"
        assert memo_row["source"] == f"/api/v1/licenses/{license_id}/memo"
        assert memo_row["comment"] == "라이선스 메모 수정"
        assert memo_row["request_id"] == "req-license-memo"
        assert memo_row["changed_summary"] == "메모 수정"
        assert memo_row["changes"]["notes"]["to"] == "memo updated by pytest"

        assert update_row["changed_by"] == "admin"
        assert update_row["source"] == f"/api/v1/licenses/{license_id}"
        assert update_row["comment"] is None
        assert update_row["request_id"] == "req-license-update"
        assert update_row["changes"]["vendor_name"]["to"] == "pytest vendor updated"

        assert create_row["changed_by"] == "admin"
        assert create_row["source"] == "/api/v1/licenses"
        assert create_row["comment"] == "라이선스 등록"
        assert create_row["request_id"] == "req-license-create"
        assert create_row["changed_summary"] == "라이선스 등록"
        assert create_row["changes"] == {}
