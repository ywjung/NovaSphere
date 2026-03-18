from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app  # noqa: E402


def _login(client: TestClient, username: str = "admin", password: str = "admin1234!"):
    response = client.post("/login", data={"username": username, "password": password}, follow_redirects=False)
    assert response.status_code == 303
    csrf_token = client.cookies.get("itam_csrf")
    assert csrf_token
    client.headers.update({"X-CSRF-Token": csrf_token, "Origin": "http://testserver"})


def test_default_asset_field_definitions_are_seeded_and_exposed():
    with TestClient(app) as client:
        _login(client)

        response = client.get("/api/v1/asset-field-definitions")
        assert response.status_code == 200
        payload = {item["field_key"]: item for item in response.json()}

        assert "asset_tag" in payload
        assert payload["asset_tag"]["storage_kind"] == "column"
        assert payload["asset_tag"]["column_name"] == "asset_tag"
        assert payload["asset_tag"]["is_required"] is True
        assert payload["asset_tag"]["is_unique"] is True
        assert any(alias["alias"] == "관리번호" for alias in payload["asset_tag"]["aliases"])

        assert payload["status"]["options_source"] == "asset_statuses"
        assert payload["ownership_name"]["options_source"] == "custom_reference_items"

        layout = client.get("/api/v1/assets/field-layout")
        assert layout.status_code == 200
        layout_keys = [item["field_key"] for item in layout.json()]
        assert "asset_tag" in layout_keys
        assert "name" in layout_keys


def test_custom_asset_field_definition_can_be_managed_step_by_step():
    with TestClient(app) as client:
        _login(client)
        suffix = uuid4().hex[:8]
        field_key = f"rack_slot_{suffix}"

        create_response = client.post(
            "/api/v1/asset-field-definitions",
            json={
                "field_key": field_key,
                "label": "RACK 슬롯",
                "description": "랙 위치 정보",
                "section_key": "infra",
                "data_type": "text",
                "input_type": "text",
                "storage_kind": "meta",
                "is_searchable": True,
                "is_filterable": True,
            },
        )
        assert create_response.status_code == 200
        created = create_response.json()
        assert created["field_key"] == field_key
        assert created["meta_key"] == field_key
        assert created["is_system"] is False

        update_response = client.patch(
            f"/api/v1/asset-field-definitions/{created['id']}",
            json={
                "label": "RACK 슬롯 위치",
                "is_list_column": True,
                "is_active": False,
            },
        )
        assert update_response.status_code == 200
        updated = update_response.json()
        assert updated["label"] == "RACK 슬롯 위치"
        assert updated["is_list_column"] is True
        assert updated["is_active"] is False

        list_response = client.get("/api/v1/asset-field-definitions")
        assert list_response.status_code == 200
        ids = [item["id"] for item in list_response.json()]
        reordered_ids = [created["id"], *[item_id for item_id in ids if item_id != created["id"]]]

        reorder_response = client.post("/api/v1/asset-field-definitions/reorder", json={"ids": reordered_ids})
        assert reorder_response.status_code == 204

        after_reorder = client.get("/api/v1/asset-field-definitions")
        assert after_reorder.status_code == 200
        assert after_reorder.json()[0]["id"] == created["id"]

        layout_response = client.get("/api/v1/assets/field-layout")
        assert layout_response.status_code == 200
        assert all(item["field_key"] != field_key for item in layout_response.json())


def test_asset_field_definition_rejects_unknown_column_storage_target():
    with TestClient(app) as client:
        _login(client)
        suffix = uuid4().hex[:8]

        response = client.post(
            "/api/v1/asset-field-definitions",
            json={
                "field_key": f"bad_column_{suffix}",
                "label": "잘못된 컬럼",
                "storage_kind": "column",
                "column_name": "does_not_exist",
            },
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "지원하지 않는 자산 컬럼입니다."
