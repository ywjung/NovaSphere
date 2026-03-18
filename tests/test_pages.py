from fastapi.testclient import TestClient

from app.main import app  # noqa: E402


def _login(client: TestClient, username: str = "admin", password: str = "admin1234!"):
    response = client.post("/login", data={"username": username, "password": password}, follow_redirects=False)
    assert response.status_code == 303


def test_public_help_page_is_available_without_login():
    with TestClient(app) as client:
        response = client.get("/help")

        assert response.status_code == 200
        assert "NovaSphere Help Center" in response.text
        assert '/static/favicon.svg?v=20260318c' in response.text
        assert "/app/help" in response.text
        assert "최근 반영된 운영 변경" in response.text


def test_favicon_route_serves_program_icon_svg():
    with TestClient(app) as client:
        response = client.get("/favicon.ico")

        assert response.status_code == 200
        assert "image/svg+xml" in response.headers["content-type"]
        assert "NovaSphere Asset Suite Program Icon" in response.text


def test_public_pages_allow_configured_font_sources_via_csp():
    with TestClient(app) as client:
        response = client.get("/landing")

        assert response.status_code == 200
        csp = response.headers["content-security-policy"]
        assert "https://fonts.googleapis.com" in csp
        assert "https://fonts.gstatic.com" in csp


def test_app_help_page_requires_login():
    with TestClient(app) as client:
        response = client.get("/app/help", follow_redirects=False)

        assert response.status_code == 303
        assert response.headers["location"] == "/login"


def test_app_help_page_is_available_after_login():
    with TestClient(app) as client:
        _login(client)

        response = client.get("/app/help")

        assert response.status_code == 200
        assert "NovaSphere Asset Suite" in response.text
        assert "도움말" in response.text
        assert "자산 필드 정의 기반" in response.text


def test_dashboard_page_exposes_clickable_view_switch_buttons_after_login():
    with TestClient(app) as client:
        _login(client)

        response = client.get("/app/dashboard")

        assert response.status_code == 200
        assert 'data-dashboard-view="all"' in response.text
        assert 'data-dashboard-view="overview"' in response.text
        assert 'data-dashboard-view="operations"' in response.text
        assert 'data-dashboard-view="risk"' in response.text
        assert 'type="button" class="ghost active" data-dashboard-view="all"' in response.text
        assert '/static/console.js?v=20260318b' in response.text


def test_reference_page_exposes_system_key_controls_after_login():
    with TestClient(app) as client:
        _login(client)

        response = client.get("/app/reference")

        assert response.status_code == 200
        assert 'aria-label="상태 의미"' in response.text
        assert 'aria-label="상태 색상"' in response.text
        assert 'aria-label="재고 형태 의미"' in response.text
