from fastapi.testclient import TestClient
from uuid import uuid4

from app import models
from app.database import SessionLocal
from app.main import app  # noqa: E402


def _login(client: TestClient, username: str = "admin", password: str = "admin1234!"):
    response = client.post("/login", data={"username": username, "password": password}, follow_redirects=False)
    assert response.status_code == 303
    csrf_token = client.cookies.get("itam_csrf")
    assert csrf_token
    client.headers.update({"X-CSRF-Token": csrf_token, "Origin": "http://testserver"})


def test_seeded_reference_metadata_is_persisted_for_asset_statuses_and_stock_types():
    with TestClient(app) as client:
        _login(client)

        seed_response = client.post("/api/v1/references/seed-from-sample")
        assert seed_response.status_code == 200

        asset_statuses_response = client.get("/api/v1/asset-statuses")
        assert asset_statuses_response.status_code == 200
        asset_statuses = {row["name"]: row for row in asset_statuses_response.json()}
        assert asset_statuses["재고"]["system_key"] == "in_stock"
        assert asset_statuses["재고"]["badge_tone"] == "success"
        assert asset_statuses["할당됨"]["system_key"] == "assigned"
        assert asset_statuses["할당됨"]["badge_tone"] == "info"
        assert asset_statuses["유지보수"]["system_key"] == "maintenance"
        assert asset_statuses["유지보수"]["badge_tone"] == "warning"
        assert asset_statuses["폐기"]["system_key"] == "disposed"
        assert asset_statuses["폐기"]["badge_tone"] == "danger"

        stock_types_response = client.get("/api/v1/stock-types")
        assert stock_types_response.status_code == 200
        stock_types = {row["name"]: row for row in stock_types_response.json()}
        assert stock_types["재고"]["system_key"] == "in_stock"
        assert stock_types["사용중"]["system_key"] == "assigned"
        assert stock_types["수리중"]["system_key"] == "maintenance"
        assert stock_types["폐기 예정"]["system_key"] == "disposed"


def test_asset_status_system_keys_drive_assign_checkin_and_dashboard_summary():
    with TestClient(app) as client:
        _login(client)
        suffix = uuid4().hex[:8]

        with SessionLocal() as db:
            db.query(models.Assignment).delete()
            db.query(models.AssetHistory).delete()
            db.query(models.Asset).delete()
            db.query(models.AssetStatusRef).delete()
            db.query(models.AssetTypeRef).delete()
            db.commit()

        asset_type_response = client.post("/api/v1/asset-types", json={"name": f"장비-{suffix}"})
        assert asset_type_response.status_code == 200
        asset_type_name = asset_type_response.json()["name"]

        in_stock_response = client.post(
            "/api/v1/asset-statuses",
            json={"name": f"보관중-{suffix}", "system_key": "in_stock", "badge_tone": "success"},
        )
        assert in_stock_response.status_code == 200
        in_stock_name = in_stock_response.json()["name"]

        assigned_response = client.post(
            "/api/v1/asset-statuses",
            json={"name": f"운영중-{suffix}", "system_key": "assigned", "badge_tone": "info"},
        )
        assert assigned_response.status_code == 200
        assigned_name = assigned_response.json()["name"]

        create_asset = client.post(
            "/api/v1/assets",
            json={"asset_tag": f"meta-status-{suffix}", "name": "system-key-test", "asset_type": asset_type_name, "status": in_stock_name},
        )
        assert create_asset.status_code == 200
        asset_id = create_asset.json()["id"]

        baseline_summary = client.get("/api/v1/dashboard/summary")
        assert baseline_summary.status_code == 200
        baseline_payload = baseline_summary.json()
        assert baseline_payload["in_stock_assets"] == 1
        assert baseline_payload["assigned_assets"] == 0

        assign_response = client.post(f"/api/v1/assets/{asset_id}/assign", json={"assignee_name": "담당자"})
        assert assign_response.status_code == 200

        asset_after_assign = client.get(f"/api/v1/assets/{asset_id}")
        assert asset_after_assign.status_code == 200
        assert asset_after_assign.json()["status"] == assigned_name

        summary_after_assign = client.get("/api/v1/dashboard/summary")
        assert summary_after_assign.status_code == 200
        summary_after_assign_payload = summary_after_assign.json()
        assert summary_after_assign_payload["assigned_assets"] == 1
        assert summary_after_assign_payload["in_stock_assets"] == 0

        monitor_response = client.get("/api/v1/dashboard/monitor")
        assert monitor_response.status_code == 200
        status_distribution = {row["label"]: row for row in monitor_response.json()["status_distribution"]}
        assert status_distribution[in_stock_name]["tone"] == "success"
        assert status_distribution[assigned_name]["tone"] == "info"

        checkin_response = client.post(f"/api/v1/assets/{asset_id}/checkin")
        assert checkin_response.status_code == 200

        asset_after_checkin = client.get(f"/api/v1/assets/{asset_id}")
        assert asset_after_checkin.status_code == 200
        assert asset_after_checkin.json()["status"] == in_stock_name

        reseed_response = client.post("/api/v1/references/seed-from-sample")
        assert reseed_response.status_code == 200


def test_reference_metadata_can_be_updated_via_patch():
    with TestClient(app) as client:
        _login(client)
        suffix = uuid4().hex[:8]

        stock_type_response = client.post("/api/v1/stock-types", json={"name": f"예비-{suffix}"})
        assert stock_type_response.status_code == 200
        stock_type_id = stock_type_response.json()["id"]

        updated_stock_type = client.patch(f"/api/v1/stock-types/{stock_type_id}", json={"system_key": "maintenance"})
        assert updated_stock_type.status_code == 200
        assert updated_stock_type.json()["system_key"] == "maintenance"

        asset_status_response = client.post("/api/v1/asset-statuses", json={"name": f"점검대기-{suffix}"})
        assert asset_status_response.status_code == 200
        asset_status_id = asset_status_response.json()["id"]

        updated_asset_status = client.patch(
            f"/api/v1/asset-statuses/{asset_status_id}",
            json={"system_key": "maintenance", "badge_tone": "warning"},
        )
        assert updated_asset_status.status_code == 200
        payload = updated_asset_status.json()
        assert payload["system_key"] == "maintenance"
        assert payload["badge_tone"] == "warning"


def test_custom_reference_items_track_usage_reorder_and_delete_guards():
    with TestClient(app) as client:
        _login(client)
        suffix = uuid4().hex[:8]

        create_tab = client.post("/api/v1/custom-reference-tabs", json={"name": f"삭제검증-{suffix}"})
        assert create_tab.status_code == 200
        tab_id = create_tab.json()["id"]

        first_item = client.post(
            f"/api/v1/custom-reference-tabs/{tab_id}/items",
            json={"name": f"자가-{suffix}", "description": "owned"},
        )
        assert first_item.status_code == 200
        first_item_id = first_item.json()["id"]

        second_item = client.post(
            f"/api/v1/custom-reference-tabs/{tab_id}/items",
            json={"name": f"임대-{suffix}", "description": "leased"},
        )
        assert second_item.status_code == 200
        second_item_id = second_item.json()["id"]

        reorder = client.post(
            f"/api/v1/custom-reference-tabs/{tab_id}/items/reorder",
            json={"ids": [second_item_id, first_item_id]},
        )
        assert reorder.status_code == 204

        ordered_items = client.get(f"/api/v1/custom-reference-tabs/{tab_id}/items")
        assert ordered_items.status_code == 200
        ordered_payload = ordered_items.json()
        assert [item["id"] for item in ordered_payload] == [second_item_id, first_item_id]

        usage_tab_response = client.post("/api/v1/custom-reference-tabs", json={"name": "소유권"})
        if usage_tab_response.status_code == 200:
            usage_tab_id = usage_tab_response.json()["id"]
        else:
            assert usage_tab_response.status_code == 400
            existing_tabs = client.get("/api/v1/custom-reference-tabs")
            assert existing_tabs.status_code == 200
            usage_tab_id = next(item["id"] for item in existing_tabs.json() if item["name"] == "소유권")

        usage_item = client.post(
            f"/api/v1/custom-reference-tabs/{usage_tab_id}/items",
            json={"name": f"자가-{suffix}", "description": "owned"},
        )
        assert usage_item.status_code == 200
        usage_item_id = usage_item.json()["id"]

        asset_response = client.post(
            "/api/v1/assets",
            json={
                "asset_tag": f"custom-ref-{suffix}",
                "name": f"custom-ref-asset-{suffix}",
                "asset_meta": {"자산소유권": f"자가-{suffix}"},
            },
        )
        assert asset_response.status_code == 200

        usage_items = client.get(f"/api/v1/custom-reference-tabs/{usage_tab_id}/items")
        assert usage_items.status_code == 200
        usage_by_name = {item["name"]: item["usage_count"] for item in usage_items.json()}
        assert usage_by_name[f"자가-{suffix}"] == 1

        delete_used_item = client.delete(f"/api/v1/custom-reference-tabs/{usage_tab_id}/items/{usage_item_id}")
        assert delete_used_item.status_code == 400
        assert "사용중인 기준정보입니다." in delete_used_item.json()["detail"]

        delete_unused_item = client.delete(f"/api/v1/custom-reference-tabs/{tab_id}/items/{second_item_id}")
        assert delete_unused_item.status_code == 204

        delete_tab = client.delete(f"/api/v1/custom-reference-tabs/{tab_id}")
        assert delete_tab.status_code == 400
        assert "기준정보가 남아있어 삭제할 수 없습니다." in delete_tab.json()["detail"]


def test_reference_tab_labels_and_group_order_can_be_customized():
    with TestClient(app) as client:
        _login(client)
        suffix = uuid4().hex[:8]

        baseline_labels_response = client.get("/api/v1/reference-tabs/labels")
        assert baseline_labels_response.status_code == 200
        baseline_label = baseline_labels_response.json()["labels"]["asset-status"]

        create_tab = client.post("/api/v1/custom-reference-tabs", json={"name": f"운영메모-{suffix}"})
        assert create_tab.status_code == 200
        custom_tab_id = create_tab.json()["id"]

        patch_label = client.patch(
            "/api/v1/reference-tabs/labels/asset-status",
            json={"label": f"운영상태-{suffix}"},
        )
        assert patch_label.status_code == 200
        assert patch_label.json()["labels"]["asset-status"] == f"운영상태-{suffix}"

        patch_tab_order = client.patch(
            "/api/v1/reference-tabs/order",
            json={"order": ["stock-type", "asset-status"]},
        )
        assert patch_tab_order.status_code == 200
        assert patch_tab_order.json()["order"][:2] == ["stock-type", "asset-status"]

        patch_group_order = client.patch(
            "/api/v1/reference-groups/order",
            json={"order": [f"custom:{custom_tab_id}", "default:stock-type", "default:asset-status"]},
        )
        assert patch_group_order.status_code == 200
        assert patch_group_order.json()["order"][:3] == [
            f"custom:{custom_tab_id}",
            "default:stock-type",
            "default:asset-status",
        ]

        reset_label = client.delete("/api/v1/reference-tabs/labels/asset-status")
        assert reset_label.status_code == 200
        assert reset_label.json()["labels"]["asset-status"] == baseline_label


def test_reference_catalog_returns_labels_order_and_custom_items_in_one_response():
    with TestClient(app) as client:
        _login(client)
        suffix = uuid4().hex[:8]

        create_tab = client.post("/api/v1/custom-reference-tabs", json={"name": f"운영분류-{suffix}"})
        assert create_tab.status_code == 200
        custom_tab = create_tab.json()

        create_item = client.post(
            f"/api/v1/custom-reference-tabs/{custom_tab['id']}/items",
            json={"name": f"핵심-{suffix}", "description": "critical"},
        )
        assert create_item.status_code == 200

        patch_label = client.patch(
            "/api/v1/reference-tabs/labels/asset-status",
            json={"label": f"운영상태-{suffix}"},
        )
        assert patch_label.status_code == 200

        patch_tab_order = client.patch(
            "/api/v1/reference-tabs/order",
            json={"order": ["stock-type", "asset-status"]},
        )
        assert patch_tab_order.status_code == 200

        patch_group_order = client.patch(
            "/api/v1/reference-groups/order",
            json={"order": [f"custom:{custom_tab['id']}", "default:stock-type", "default:asset-status"]},
        )
        assert patch_group_order.status_code == 200

        catalog_response = client.get("/api/v1/reference-catalog")
        assert catalog_response.status_code == 200
        payload = catalog_response.json()

        assert payload["labels"]["asset-status"] == f"운영상태-{suffix}"
        assert payload["tab_order"][:2] == ["stock-type", "asset-status"]
        assert payload["group_order"][:3] == [
            f"custom:{custom_tab['id']}",
            "default:stock-type",
            "default:asset-status",
        ]
        assert isinstance(payload["categories"], list)
        assert isinstance(payload["asset_statuses"], list)
        custom_bundle = next(row for row in payload["custom_tabs"] if row["id"] == custom_tab["id"])
        assert custom_bundle["name"] == f"운영분류-{suffix}"
        assert custom_bundle["item_count"] == 1
        assert len(custom_bundle["items"]) == 1
        assert custom_bundle["items"][0]["name"] == f"핵심-{suffix}"


def test_reference_groups_catalog_supports_hiding_and_restoring_empty_default_group():
    with TestClient(app) as client:
        _login(client)

        catalog_response = client.get("/api/v1/reference-groups")
        assert catalog_response.status_code == 200
        catalog = catalog_response.json()

        blocked_default = next(row for row in catalog if row["kind"] == "default" and int(row["item_count"]) > 0)

        blocked_delete = client.delete(f"/api/v1/reference-tabs/{blocked_default['key']}")
        assert blocked_delete.status_code == 400
        assert "기준정보가 없어야 삭제할 수 있습니다." in blocked_delete.json()["detail"]

        with SessionLocal() as db:
            hidden_row = db.query(models.AppSetting).filter(models.AppSetting.setting_key == "reference_tab_hidden").first()
            if hidden_row:
                hidden_row.setting_value = '["category"]'
            else:
                db.add(models.AppSetting(setting_key="reference_tab_hidden", setting_value='["category"]'))
            db.commit()

        catalog_after_hide = client.get("/api/v1/reference-groups")
        assert catalog_after_hide.status_code == 200
        hidden_group = next(row for row in catalog_after_hide.json() if row["kind"] == "default" and row["key"] == "category")
        assert hidden_group["is_visible"] is False

        restore_response = client.post("/api/v1/reference-tabs/category/restore")
        assert restore_response.status_code == 200
        assert "category" in restore_response.json()["order"]

        catalog_after_restore = client.get("/api/v1/reference-groups")
        assert catalog_after_restore.status_code == 200
        restored_row = next(row for row in catalog_after_restore.json() if row["kind"] == "default" and row["key"] == "category")
        assert restored_row["is_visible"] is True
