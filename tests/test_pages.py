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
        assert "운영 시작부터 보안 절차까지" in response.text
        assert "preview_token" in response.text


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


def test_landing_page_probes_auth_state_without_reading_session_cookie():
    with TestClient(app) as client:
        response = client.get("/landing")

        assert response.status_code == 200
        assert "landingAuthLink" in response.text
        assert "landingCtaAuthLink" in response.text
        assert "fetch('/api/v1/auth/me'" in response.text
        assert "itam_session=" not in response.text


def test_app_help_page_requires_login():
    with TestClient(app) as client:
        response = client.get("/app/help", follow_redirects=False)

        assert response.status_code == 303
        assert response.headers["location"] == "/login?next=%2Fapp%2Fhelp"


def test_app_help_page_is_available_after_login():
    with TestClient(app) as client:
        _login(client)

        response = client.get("/app/help")

        assert response.status_code == 200
        assert "NovaSphere Asset Suite" in response.text
        assert "도움말" in response.text
        assert "Operations Playbook" in response.text
        assert "preview_token" in response.text
        assert "로그인, 내 정보, 사용자 관리" in response.text


def test_login_page_preserves_error_username_and_next_context():
    with TestClient(app) as client:
        response = client.get("/login?error=locked&username=ops-user&next=%2Fapp%2Fassets&retry_after=42")

        assert response.status_code == 200
        assert 'value="ops-user"' in response.text
        assert 'name="next" value="/app/assets"' in response.text
        assert "42초 후 다시 시도해주세요." in response.text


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
        assert '/static/console.js?v=20260319k' in response.text


def test_reference_page_exposes_system_key_controls_after_login():
    with TestClient(app) as client:
        _login(client)

        response = client.get("/app/reference")

        assert response.status_code == 200
        assert 'aria-label="상태 의미"' in response.text
        assert 'aria-label="상태 색상"' in response.text
        assert 'aria-label="재고 형태 의미"' in response.text
        assert "/static/console.reference.js?v=20260319c" in response.text


def test_asset_create_page_mentions_dynamic_field_definitions_after_login():
    with TestClient(app) as client:
        _login(client)

        response = client.get("/app/assets/new")

        assert response.status_code == 200
        assert "추가 정의 필드" in response.text
        assert 'id="assetDynamicFieldSections"' in response.text
        assert "/static/console.assets.js?v=20260319d" in response.text
        assert "/static/console.css?v=20260319k" in response.text


def test_asset_list_page_mentions_broader_search_and_latest_asset_script_after_login():
    with TestClient(app) as client:
        _login(client)

        response = client.get("/app/assets")

        assert response.status_code == 200
        assert "검색어 (자산번호/관리번호/자산명/시리얼/모델/위치/업무그룹/수량기준/벤더)" in response.text
        assert "/static/console.assets.js?v=20260319d" in response.text


def test_reference_groups_page_mentions_restore_flow_after_login():
    with TestClient(app) as client:
        _login(client)

        response = client.get("/app/reference-groups")

        assert response.status_code == 200
        assert "숨김, 복구하고 순서를 관리합니다." in response.text
        assert "기본 그룹은 비었을 때만 숨길 수 있고 나중에 복구할 수 있습니다." in response.text
        assert "/static/console.reference.js?v=20260319c" in response.text
