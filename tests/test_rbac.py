from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import models
from app.config import settings
from app.main import app  # noqa: E402
from app.main import _ensure_default_admin_user, engine  # noqa: E402


def _login(client: TestClient, username: str, password: str):
    response = client.post("/login", data={"username": username, "password": password}, follow_redirects=False)
    assert response.status_code == 303
    csrf_token = client.cookies.get("itam_csrf")
    assert csrf_token
    client.headers.update({"X-CSRF-Token": csrf_token, "Origin": "http://testserver"})


def test_read_only_user_cannot_write_category():
    with TestClient(app) as client:
        _login(client, "admin", "admin1234!")
        suffix = uuid4().hex[:8]
        username = f"viewer-{suffix}"
        create_user = client.post(
            "/api/v1/admin/users",
            json={"username": username, "password": "viewerpass1", "role": "user", "is_active": True},
        )
        assert create_user.status_code == 200

        client.get("/logout", follow_redirects=False)
        _login(client, username, "viewerpass1")

        read_resp = client.get("/api/v1/categories")
        assert read_resp.status_code == 200

        write_resp = client.post(
            "/api/v1/categories",
            json={"name": f"Blocked Category {suffix}", "description": "no-write"},
        )
        assert write_resp.status_code == 403


def test_asset_manager_can_write_category():
    with TestClient(app) as client:
        _login(client, "admin", "admin1234!")
        suffix = uuid4().hex[:8]
        username = f"manager-{suffix}"
        create_user = client.post(
            "/api/v1/admin/users",
            json={"username": username, "password": "managerpass1", "role": "asset_manager", "is_active": True},
        )
        assert create_user.status_code == 200

        client.get("/logout", follow_redirects=False)
        _login(client, username, "managerpass1")

        write_resp = client.post(
            "/api/v1/categories",
            json={"name": f"Writable Category {suffix}", "description": "ok"},
        )
        assert write_resp.status_code == 200


def test_write_without_csrf_header_is_rejected():
    with TestClient(app) as client:
        _login(client, "admin", "admin1234!")
        client.headers.pop("X-CSRF-Token", None)
        response = client.post(
            "/api/v1/categories",
            json={"name": f"No CSRF {uuid4().hex[:8]}", "description": "blocked"},
        )
        assert response.status_code == 403


def test_write_with_mismatched_origin_is_rejected():
    with TestClient(app) as client:
        _login(client, "admin", "admin1234!")
        client.headers.update({"Origin": "http://evil.example.com"})

        response = client.post(
            "/api/v1/categories",
            json={"name": f"Bad Origin {uuid4().hex[:8]}", "description": "blocked"},
        )

        assert response.status_code == 403
        assert response.json()["detail"] == "허용되지 않은 요청 출처입니다. 동일 출처에서 다시 시도해주세요."


def test_stale_csrf_token_after_touch_is_rejected():
    with TestClient(app) as client:
        _login(client, "admin", "admin1234!")
        original_csrf = client.cookies.get("itam_csrf")
        assert original_csrf

        touch = client.post("/api/v1/auth/touch")
        assert touch.status_code == 200
        rotated_csrf = client.cookies.get("itam_csrf")
        assert rotated_csrf
        assert rotated_csrf != original_csrf

        client.headers.update({"X-CSRF-Token": original_csrf, "Origin": "http://testserver"})
        response = client.post(
            "/api/v1/categories",
            json={"name": f"Stale CSRF {uuid4().hex[:8]}", "description": "blocked"},
        )

        assert response.status_code == 403
        assert response.json()["detail"] == "CSRF 검증에 실패했습니다. 새로고침 후 다시 시도해주세요."


def test_health_response_has_security_headers():
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.headers.get("x-content-type-options") == "nosniff"
        assert response.headers.get("x-frame-options") == "DENY"
        assert response.headers.get("content-security-policy") is not None


def test_login_lockout_after_repeated_failures():
    with TestClient(app) as client:
        username = f"missing-{uuid4().hex[:8]}"
        for attempt in range(settings.login_max_attempts):
            response = client.post(
                "/login",
                data={"username": username, "password": "wrong-pass"},
                follow_redirects=False,
            )
            assert response.status_code == 303
            location = response.headers.get("location") or ""
            if attempt < settings.login_max_attempts - 1:
                assert "error=1" in location
            else:
                assert "error=locked" in location
                assert "retry_after=" in location


def test_login_success_redirects_to_safe_next_path():
    with TestClient(app) as client:
        response = client.post(
            "/login",
            data={"username": "admin", "password": "admin1234!", "next": "/app/assets?page=2"},
            follow_redirects=False,
        )

        assert response.status_code == 303
        assert response.headers.get("location") == "/app/assets?page=2"


def test_login_ignores_external_next_path():
    with TestClient(app) as client:
        response = client.post(
            "/login",
            data={"username": "admin", "password": "admin1234!", "next": "https://evil.example.com/pwn"},
            follow_redirects=False,
        )

        assert response.status_code == 303
        assert response.headers.get("location") == "/app"


def test_admin_user_list_exposes_management_flags():
    with TestClient(app) as client:
        _login(client, "admin", "admin1234!")

        response = client.get("/api/v1/admin/users")

        assert response.status_code == 200
        current_admin = next(row for row in response.json() if row["username"] == "admin")
        assert current_admin["is_current_user"] is True
        assert current_admin["can_change_role"] is False
        assert current_admin["can_toggle_active"] is False
        assert current_admin["can_reset_password"] is False
        assert current_admin["can_delete"] is False
        assert "현재 로그인한 계정" in (current_admin["management_note"] or "")


def test_admin_cannot_change_own_role_active_or_password_via_admin_api():
    with TestClient(app) as client:
        _login(client, "admin", "admin1234!")

        me = client.get("/api/v1/auth/me")
        assert me.status_code == 200
        user_list = client.get("/api/v1/admin/users")
        assert user_list.status_code == 200
        admin_row = next(row for row in user_list.json() if row["username"] == me.json()["username"])
        admin_id = admin_row["id"]

        role_response = client.patch(f"/api/v1/admin/users/{admin_id}", json={"role": "user"})
        assert role_response.status_code == 400
        assert role_response.json()["detail"] == "현재 로그인한 계정은 권한 또는 활성 상태를 변경할 수 없습니다."

        active_response = client.patch(f"/api/v1/admin/users/{admin_id}", json={"is_active": False})
        assert active_response.status_code == 400
        assert active_response.json()["detail"] == "현재 로그인한 계정은 권한 또는 활성 상태를 변경할 수 없습니다."

        password_response = client.patch(f"/api/v1/admin/users/{admin_id}", json={"password": "AnotherPass123!"})
        assert password_response.status_code == 400
        assert password_response.json()["detail"] == "현재 로그인한 계정의 비밀번호는 내 정보에서 변경해주세요."


def test_admin_create_user_rejects_username_with_whitespace():
    with TestClient(app) as client:
        _login(client, "admin", "admin1234!")

        response = client.post(
            "/api/v1/admin/users",
            json={"username": "bad user", "password": "whitespace1", "role": "user", "is_active": True},
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "아이디에는 공백을 포함할 수 없습니다."


def test_auth_me_profile_update_trims_display_name():
    with TestClient(app) as client:
        _login(client, "admin", "admin1234!")
        suffix = uuid4().hex[:8]
        username = f"profile-{suffix}"
        create_user = client.post(
            "/api/v1/admin/users",
            json={"username": username, "password": "profilepass1", "role": "user", "is_active": True},
        )
        assert create_user.status_code == 200
        user_id = create_user.json()["id"]

        client.get("/logout", follow_redirects=False)
        _login(client, username, "profilepass1")

        me_before = client.get("/api/v1/auth/me")
        assert me_before.status_code == 200
        assert me_before.json()["created_at"]
        assert me_before.json()["is_default_admin"] is False

        update_response = client.patch("/api/v1/auth/me", json={"display_name": "  Profile Owner  "})
        assert update_response.status_code == 200
        updated_payload = update_response.json()
        assert updated_payload["display_name"] == "Profile Owner"
        assert updated_payload["username"] == username

        clear_response = client.patch("/api/v1/auth/me", json={"display_name": "   "})
        assert clear_response.status_code == 200
        assert clear_response.json()["display_name"] is None

        client.get("/logout", follow_redirects=False)
        _login(client, "admin", "admin1234!")
        delete_user = client.delete(f"/api/v1/admin/users/{user_id}")
        assert delete_user.status_code == 204


def test_default_admin_is_not_forced_back_to_admin_or_active():
    with Session(bind=engine) as db:
        user = db.query(models.AppUser).filter(models.AppUser.username == settings.auth_username).first()
        assert user is not None
        original_role = user.role
        original_active = user.is_active
        user.role = "user"
        user.is_active = False
        db.commit()
    try:
        _ensure_default_admin_user()
        with Session(bind=engine) as verify:
            same_user = verify.query(models.AppUser).filter(models.AppUser.username == settings.auth_username).first()
            assert same_user is not None
            assert same_user.role == "user"
            assert same_user.is_active is False
    finally:
        with Session(bind=engine) as restore:
            target = restore.query(models.AppUser).filter(models.AppUser.username == settings.auth_username).first()
            assert target is not None
            target.role = original_role
            target.is_active = original_active
            restore.commit()


def test_auth_session_password_change_and_admin_user_crud_flow():
    with TestClient(app) as client:
        _login(client, "admin", "admin1234!")
        suffix = uuid4().hex[:8]
        temp_admin_username = f"flow-admin-{suffix}"
        temp_admin_password = f"TempOld-{suffix}!"
        temp_admin_new_password = f"TempNew-{suffix}!"

        create_temp_admin = client.post(
            "/api/v1/admin/users",
            json={
                "username": temp_admin_username,
                "password": temp_admin_password,
                "display_name": "Flow Admin",
                "role": "admin",
                "is_active": True,
            },
        )
        assert create_temp_admin.status_code == 200
        temp_admin_id = create_temp_admin.json()["id"]

        admin_list = client.get("/api/v1/admin/users")
        assert admin_list.status_code == 200
        assert any(row["username"] == temp_admin_username for row in admin_list.json())

        client.get("/logout", follow_redirects=False)
        _login(client, temp_admin_username, temp_admin_password)

        me_response = client.get("/api/v1/auth/me")
        assert me_response.status_code == 200
        me_payload = me_response.json()
        assert me_payload["username"] == temp_admin_username
        assert me_payload["role"] == "admin"

        touch_response = client.post("/api/v1/auth/touch")
        assert touch_response.status_code == 200
        touch_payload = touch_response.json()
        assert touch_payload["username"] == temp_admin_username
        assert touch_payload["session_expires_in_seconds"] == touch_payload["session_ttl_seconds"]
        csrf_token = client.cookies.get("itam_csrf")
        assert csrf_token
        client.headers.update({"X-CSRF-Token": csrf_token, "Origin": "http://testserver"})

        change_password = client.post(
            "/api/v1/auth/change-password",
            json={"current_password": temp_admin_password, "new_password": temp_admin_new_password},
        )
        assert change_password.status_code == 204

        client.get("/logout", follow_redirects=False)
        old_login = client.post(
            "/login",
            data={"username": temp_admin_username, "password": temp_admin_password},
            follow_redirects=False,
        )
        assert old_login.status_code == 303
        old_login_location = old_login.headers.get("location") or ""
        assert "error=1" in old_login_location
        assert f"username={temp_admin_username}" in old_login_location

        _login(client, temp_admin_username, temp_admin_new_password)
        managed_username = f"flow-user-{suffix}"
        create_user = client.post(
            "/api/v1/admin/users",
            json={"username": managed_username, "password": "Managed123!", "role": "user", "is_active": True},
        )
        assert create_user.status_code == 200
        managed_user_id = create_user.json()["id"]

        update_user = client.patch(
            f"/api/v1/admin/users/{managed_user_id}",
            json={
                "display_name": "Managed User",
                "role": "asset_manager",
                "is_active": False,
                "password": "Managed456!",
            },
        )
        assert update_user.status_code == 200
        updated_payload = update_user.json()
        assert updated_payload["display_name"] == "Managed User"
        assert updated_payload["role"] == "asset_manager"
        assert updated_payload["is_active"] is False

        delete_user = client.delete(f"/api/v1/admin/users/{managed_user_id}")
        assert delete_user.status_code == 204

        remaining_users = client.get("/api/v1/admin/users")
        assert remaining_users.status_code == 200
        assert all(row["username"] != managed_username for row in remaining_users.json())

        client.get("/logout", follow_redirects=False)
        _login(client, "admin", "admin1234!")
        delete_temp_admin = client.delete(f"/api/v1/admin/users/{temp_admin_id}")
        assert delete_temp_admin.status_code == 204
