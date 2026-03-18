from datetime import date, timedelta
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


def _create_asset(client: TestClient, asset_tag: str, name: str, **extra):
    payload = {"asset_tag": asset_tag, "name": name, **extra}
    response = client.post("/api/v1/assets", json=payload)
    assert response.status_code == 200
    return response.json()


def test_dashboard_monitor_uses_full_asset_set_for_recent_assets():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)

        baseline = client.get("/api/v1/dashboard/monitor")
        assert baseline.status_code == 200
        baseline_payload = baseline.json()
        baseline_total = baseline_payload["summary"]["total_assets"]
        baseline_recent = baseline_payload["operational_insights"]["recent_assets_30d"]

        suffix = uuid4().hex[:8]
        created_tags: list[str] = []
        for i in range(205):
            asset_tag = f"pytest-dash-{suffix}-{i + 1:03d}"
            created_tags.append(asset_tag)
            _create_asset(
                client,
                asset_tag,
                f"pytest-dash-asset-{i + 1:03d}",
                asset_meta={"고정자산번호": f"FA-{suffix}-{i + 1:03d}"} if i >= 200 else None,
            )

        monitor_response = client.get("/api/v1/dashboard/monitor")
        assert monitor_response.status_code == 200
        payload = monitor_response.json()

        assert payload["summary"]["total_assets"] == baseline_total + 205
        assert payload["operational_insights"]["recent_assets_30d"] == baseline_recent + 205
        assert len(payload["recent_assets"]) == 10
        assert payload["recent_assets"][0]["asset_tag"] == created_tags[-1]
        assert payload["recent_assets"][0]["fixed_asset_number"] == f"FA-{suffix}-205"


def test_dashboard_monitor_reports_exact_due_counts_and_server_side_risk_ranking():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)

        baseline = client.get("/api/v1/dashboard/monitor")
        assert baseline.status_code == 200
        baseline_payload = baseline.json()
        baseline_overdue = baseline_payload["risk_metrics"]["overdue_due_items"]

        suffix = uuid4().hex[:8]
        overdue_date = date.today() - timedelta(days=400)
        expired_warranty = date.today() - timedelta(days=300)
        stale_purchase = date.today() - timedelta(days=365 * 6)
        special_name = f"pytest-risk-special-{suffix}"

        _create_asset(
            client,
            f"pytest-risk-{suffix}-special",
            special_name,
            contract_end_date=overdue_date.isoformat(),
            warranty_expiry=expired_warranty.isoformat(),
            purchase_date=stale_purchase.isoformat(),
        )
        for i in range(14):
            _create_asset(
                client,
                f"pytest-risk-{suffix}-{i + 1:02d}",
                f"pytest-risk-asset-{suffix}-{i + 1:02d}",
                contract_end_date=overdue_date.isoformat(),
            )

        monitor_response = client.get("/api/v1/dashboard/monitor")
        assert monitor_response.status_code == 200
        payload = monitor_response.json()

        assert payload["risk_metrics"]["overdue_due_items"] == baseline_overdue + 16
        preview_names = [item["name"] for item in payload["due_soon"] if suffix in item["name"]]
        assert len(preview_names) == 12
        assert payload["risky_assets"][0]["name"] == special_name
        assert "계약종료 경과" in payload["risky_assets"][0]["reason"]


def test_dashboard_monitor_does_not_treat_vendor_as_ownership():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)

        baseline = client.get("/api/v1/dashboard/monitor")
        assert baseline.status_code == 200
        baseline_payload = baseline.json()
        baseline_missing_ownership = baseline_payload["risk_metrics"]["missing_ownership"]

        suffix = uuid4().hex[:8]
        vendor_response = client.post("/api/v1/vendors", json={"name": f"pytest-dash-vendor-{suffix}"})
        assert vendor_response.status_code == 200
        vendor_id = vendor_response.json()["id"]

        _create_asset(
            client,
            f"pytest-dash-vendor-only-{suffix}",
            f"pytest-dash-vendor-only-asset-{suffix}",
            vendor_id=vendor_id,
        )

        monitor_response = client.get("/api/v1/dashboard/monitor")
        assert monitor_response.status_code == 200
        payload = monitor_response.json()

        assert payload["risk_metrics"]["missing_ownership"] == baseline_missing_ownership + 1


def test_dashboard_risk_weights_patch_accepts_partial_updates():
    with TestClient(app) as client:
        _login(client)

        baseline = client.get("/api/v1/dashboard/risk-weights")
        assert baseline.status_code == 200
        baseline_payload = baseline.json()

        patch_response = client.patch(
            "/api/v1/dashboard/risk-weights",
            json={"missing_model": 99, "missing_serial": 77},
        )
        assert patch_response.status_code == 200
        payload = patch_response.json()

        assert payload["missing_model"] == 99
        assert payload["missing_serial"] == 77
        assert payload["contract_overdue"] == baseline_payload["contract_overdue"]
        assert payload["missing_location"] == baseline_payload["missing_location"]

        read_back = client.get("/api/v1/dashboard/risk-weights")
        assert read_back.status_code == 200
        assert read_back.json() == payload
