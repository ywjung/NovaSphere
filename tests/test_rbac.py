import os
from pathlib import Path

from fastapi.testclient import TestClient


DB_PATH = Path(__file__).resolve().parent / "test_rbac.db"
if DB_PATH.exists():
    DB_PATH.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{DB_PATH}"
os.environ["APP_ENV"] = "test"
os.environ["AUTH_USERNAME"] = "admin"
os.environ["AUTH_PASSWORD"] = "admin1234!"
os.environ["AUTH_SECRET_KEY"] = "test-secret-key-for-local-tests-only-123456"

from app.main import app  # noqa: E402


def _login(client: TestClient, username: str, password: str):
    response = client.post("/login", data={"username": username, "password": password}, follow_redirects=False)
    assert response.status_code == 303


def test_read_only_user_cannot_write_category():
    with TestClient(app) as client:
        _login(client, "admin", "admin1234!")
        create_user = client.post(
            "/api/v1/admin/users",
            json={"username": "viewer1", "password": "viewerpass1", "role": "user", "is_active": True},
        )
        assert create_user.status_code == 200

        client.get("/logout", follow_redirects=False)
        _login(client, "viewer1", "viewerpass1")

        read_resp = client.get("/api/v1/categories")
        assert read_resp.status_code == 200

        write_resp = client.post("/api/v1/categories", json={"name": "Blocked Category", "description": "no-write"})
        assert write_resp.status_code == 403


def test_asset_manager_can_write_category():
    with TestClient(app) as client:
        _login(client, "admin", "admin1234!")
        create_user = client.post(
            "/api/v1/admin/users",
            json={"username": "manager1", "password": "managerpass1", "role": "asset_manager", "is_active": True},
        )
        assert create_user.status_code == 200

        client.get("/logout", follow_redirects=False)
        _login(client, "manager1", "managerpass1")

        write_resp = client.post("/api/v1/categories", json={"name": "Writable Category", "description": "ok"})
        assert write_resp.status_code == 200
