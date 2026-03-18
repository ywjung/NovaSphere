from uuid import uuid4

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


def _create_asset(client: TestClient, asset_tag: str, name: str):
    response = client.post("/api/v1/assets", json={"asset_tag": asset_tag, "name": name})
    assert response.status_code == 200
    return response.json()


def test_asset_history_records_actor_source_and_assignment_events():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)

        suffix = uuid4().hex[:8]
        created = _create_asset(client, f"pytest-history-{suffix}", f"pytest-history-asset-{suffix}")
        asset_id = created["id"]
        request_id = f"req-{suffix}"

        update_response = client.patch(
            f"/api/v1/assets/{asset_id}",
            headers={"X-Request-ID": request_id},
            json={"name": f"pytest-history-asset-updated-{suffix}"},
        )
        assert update_response.status_code == 200

        memo_response = client.patch(
            f"/api/v1/assets/{asset_id}/memo",
            json={"notes": "운영 메모"},
        )
        assert memo_response.status_code == 200

        assign_response = client.post(
            f"/api/v1/assets/{asset_id}/assign",
            json={
                "assignee_name": "홍길동",
                "assignee_email": "hong@example.com",
                "department": "IT운영",
                "purpose": "운영 배치",
            },
        )
        assert assign_response.status_code == 200

        checkin_response = client.post(f"/api/v1/assets/{asset_id}/checkin")
        assert checkin_response.status_code == 200

        history_response = client.get(f"/api/v1/assets/{asset_id}/history")
        assert history_response.status_code == 200
        history = history_response.json()

        assert {row["event_type"] for row in history} >= {"update", "memo_update", "assign", "checkin"}

        update_row = next(row for row in history if row["event_type"] == "update")
        assert update_row["changed_by"] == "admin"
        assert update_row["source"] == f"/api/v1/assets/{asset_id}"
        assert update_row["request_id"] == request_id
        assert update_row["changes"]["name"]["to"] == f"pytest-history-asset-updated-{suffix}"

        memo_row = next(row for row in history if row["event_type"] == "memo_update")
        assert memo_row["changed_by"] == "admin"
        assert memo_row["source"] == f"/api/v1/assets/{asset_id}/memo"
        assert memo_row["comment"] == "자산 메모 수정"

        assign_row = next(row for row in history if row["event_type"] == "assign")
        assert assign_row["changed_by"] == "admin"
        assert assign_row["source"] == f"/api/v1/assets/{asset_id}/assign"
        assert assign_row["comment"] == "홍길동 / IT운영 / 운영 배치"
        assert assign_row["changes"]["assignee_name"]["to"] == "홍길동"
        assert assign_row["changes"]["status"]["from"] == created["status"]
        assert assign_row["changes"]["status"]["to"] in {"운영", "할당됨"}

        checkin_row = next(row for row in history if row["event_type"] == "checkin")
        assert checkin_row["changed_by"] == "admin"
        assert checkin_row["source"] == f"/api/v1/assets/{asset_id}/checkin"
        assert checkin_row["changes"]["status"]["to"] in {"재고", "유휴"}
        assert checkin_row["changes"]["checkin_at"]["to"] is not None
