import base64
import binascii
import hashlib
import hmac
import json
import os
import threading
import time
from contextlib import asynccontextmanager
from datetime import date, timedelta
from html import escape
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from zipfile import BadZipFile

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import crud, models, schemas
from app.config import settings
from app.database import Base, engine, get_db


OPENAPI_TAGS = [
    {"name": "System", "description": "헬스체크 등 시스템 엔드포인트"},
    {"name": "Pages", "description": "웹 페이지 라우트"},
    {"name": "Auth", "description": "로그인/세션/내 정보"},
    {"name": "Admin Users", "description": "관리자 사용자 관리"},
    {"name": "Reference Data", "description": "기준정보 관리"},
    {"name": "Assets", "description": "자산 관리/엑셀"},
    {"name": "Licenses", "description": "라이선스 관리/엑셀"},
    {"name": "Dashboard", "description": "대시보드 지표/모니터링"},
]

REFERENCE_TAB_DEFAULT_LABELS = {
    "asset-type": "자산 유형",
    "asset-status": "상태",
    "license-status": "라이선스 상태",
    "renewal-cycle": "갱신주기",
    "category": "카테고리",
    "vendor": "벤더",
    "location": "위치",
    "work-group": "업무그룹",
    "stock-type": "재고 형태",
}
REFERENCE_TAB_ORDER_SETTING_KEY = "reference_tab_order"
REFERENCE_TAB_HIDDEN_SETTING_KEY = "reference_tab_hidden"
REFERENCE_GROUP_ORDER_SETTING_KEY = "reference_group_order"
DASHBOARD_RISK_WEIGHTS_SETTING_KEY = "dashboard_risk_weights"
DEFAULT_DASHBOARD_RISK_WEIGHTS = {
    "contract_overdue": 40,
    "contract_due_30d": 28,
    "eos_overdue": 35,
    "eos_due_30d": 22,
    "missing_location": 12,
    "missing_work_group": 12,
    "missing_serial": 10,
    "missing_model": 6,
    "missing_ownership": 10,
    "age_over_5y": 14,
    "retired_discount": 8,
}
ASSET_SORT_QUERY_PATTERN = (
    "^(id|fixed_asset_number|asset_tag|name|serial_number|model_number|asset_type|status|category|vendor|"
    "ownership_ref|asset_ownership|location|work_group|stock_type|purchase_date|purchase_cost|"
    "contract_end_date|created_at)$"
)


@asynccontextmanager
async def app_lifespan(_: FastAPI):
    _enforce_production_security_defaults()
    Base.metadata.create_all(bind=engine)
    ensure_schema_updates()
    with Session(bind=engine) as db:
        crud.sync_asset_normalized_fields(db)
    if settings.seed_references_on_startup:
        ensure_default_references()
    with Session(bind=engine) as db:
        crud.ensure_default_asset_field_definitions(db)
    _ensure_default_admin_user()
    yield


app = FastAPI(title=settings.app_name, openapi_tags=OPENAPI_TAGS, lifespan=app_lifespan)
static_dir = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")
SESSION_COOKIE_NAME = "itam_session"
CSRF_COOKIE_NAME = "itam_csrf"
CSRF_HEADER_NAME = "x-csrf-token"
SESSION_TTL_SECONDS = max(1, settings.session_ttl_minutes) * 60
MAX_UPLOAD_BYTES = max(1, settings.max_upload_size_mb) * 1024 * 1024
LOGIN_MAX_ATTEMPTS = max(1, settings.login_max_attempts)
LOGIN_ATTEMPT_WINDOW_SECONDS = max(1, settings.login_attempt_window_seconds)
LOGIN_LOCKOUT_SECONDS = max(1, settings.login_lockout_seconds)
WRITER_ROLES = {"admin", "asset_manager"}
WRITE_METHODS = {"POST", "PATCH", "PUT", "DELETE"}
WRITE_PATH_EXCEPTIONS = {"/api/v1/auth/touch", "/api/v1/auth/change-password", "/api/v1/auth/me"}
_LOGIN_ATTEMPT_LOCK = threading.Lock()
_LOGIN_ATTEMPT_STATE: dict[str, dict[str, float]] = {}


def _b64url_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("utf-8").rstrip("=")


def _b64url_decode(value: str) -> bytes:
    pad = "=" * ((4 - len(value) % 4) % 4)
    return base64.urlsafe_b64decode((value + pad).encode("utf-8"))


def _hash_password(raw_password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", raw_password.encode("utf-8"), salt, 120000)
    return f"{_b64url_encode(salt)}${_b64url_encode(digest)}"


def _verify_password(raw_password: str, password_hash: str) -> bool:
    if not raw_password or "$" not in password_hash:
        return False
    salt_encoded, digest_encoded = password_hash.split("$", 1)
    try:
        salt = _b64url_decode(salt_encoded)
        expected = _b64url_decode(digest_encoded)
    except (ValueError, binascii.Error):
        return False
    digest = hashlib.pbkdf2_hmac("sha256", raw_password.encode("utf-8"), salt, 120000)
    return hmac.compare_digest(digest, expected)


def _create_session_token(username: str, csrf_token: str) -> str:
    payload = {"u": username, "exp": int(time.time()) + SESSION_TTL_SECONDS, "c": csrf_token}
    payload_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    signature = hmac.new(settings.auth_secret_key.encode("utf-8"), payload_bytes, hashlib.sha256).digest()
    return f"{_b64url_encode(payload_bytes)}.{_b64url_encode(signature)}"


def _verify_session_token(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    payload_encoded, signature_encoded = token.split(".", 1)
    try:
        payload_bytes = _b64url_decode(payload_encoded)
        signature = _b64url_decode(signature_encoded)
    except (ValueError, binascii.Error):
        return None
    expected = hmac.new(settings.auth_secret_key.encode("utf-8"), payload_bytes, hashlib.sha256).digest()
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        payload = json.loads(payload_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    csrf_token = payload.get("c")
    if csrf_token is not None and (not isinstance(csrf_token, str) or not csrf_token.strip()):
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload


def _create_asset_import_preview_token(file_bytes: bytes, replace_existing: bool, sheet_name: str | None, username: str) -> str:
    payload = {
        "kind": "asset_excel_preview",
        "exp": int(time.time()) + 600,
        "file_sha256": hashlib.sha256(file_bytes).hexdigest(),
        "replace_existing": bool(replace_existing),
        "sheet_name": (sheet_name or "").strip() or None,
        "username": str(username or "").strip(),
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    signature = hmac.new(settings.auth_secret_key.encode("utf-8"), payload_bytes, hashlib.sha256).digest()
    return f"{_b64url_encode(payload_bytes)}.{_b64url_encode(signature)}"


def _verify_asset_import_preview_token(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    payload_encoded, signature_encoded = token.split(".", 1)
    try:
        payload_bytes = _b64url_decode(payload_encoded)
        signature = _b64url_decode(signature_encoded)
    except (ValueError, binascii.Error):
        return None
    expected = hmac.new(settings.auth_secret_key.encode("utf-8"), payload_bytes, hashlib.sha256).digest()
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        payload = json.loads(payload_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if payload.get("kind") != "asset_excel_preview":
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload


def _is_https_request(request: Request) -> bool:
    forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",", 1)[0].strip().lower()
    return request.url.scheme == "https" or forwarded_proto == "https"


def _set_session_cookie(response: Response, request: Request, username: str):
    csrf_token = _b64url_encode(os.urandom(24))
    token = _create_session_token(username, csrf_token)
    secure_cookie = settings.force_secure_cookies or (settings.app_env == "production" and _is_https_request(request))
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=secure_cookie,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=SESSION_TTL_SECONDS,
        httponly=False,
        samesite="lax",
        secure=secure_cookie,
        path="/",
    )


def _find_active_user_by_username(db: Session, username: str | None):
    if not username:
        return None
    return (
        db.query(models.AppUser)
        .filter(models.AppUser.username == username, models.AppUser.is_active.is_(True))
        .first()
    )


def _get_authenticated_user(request: Request):
    payload = _verify_session_token(request.cookies.get(SESSION_COOKIE_NAME))
    if not payload:
        return None
    with Session(bind=engine) as db:
        return _find_active_user_by_username(db, payload.get("u"))


def _is_authenticated(request: Request) -> bool:
    return _get_authenticated_user(request) is not None


def _enforce_production_security_defaults():
    if not settings.enforce_secure_defaults or settings.app_env != "production":
        return
    if settings.auth_secret_key == "change-this-in-production" or len(settings.auth_secret_key) < 32:
        raise RuntimeError("AUTH_SECRET_KEY must be at least 32 chars and not default in production.")
    if settings.auth_password == "admin1234!" or len(settings.auth_password) < 12:
        raise RuntimeError("AUTH_PASSWORD must be at least 12 chars and not default in production.")


def _session_payload_or_401(request: Request) -> dict:
    payload = _verify_session_token(request.cookies.get(SESSION_COOKIE_NAME))
    if not payload:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
    return payload


def _validate_csrf(request: Request) -> bool:
    payload = _verify_session_token(request.cookies.get(SESSION_COOKIE_NAME))
    if not payload:
        return False
    session_csrf = str(payload.get("c") or "").strip()
    if not session_csrf:
        # Allow legacy sessions issued before CSRF binding rollout.
        return True
    cookie_csrf = str(request.cookies.get(CSRF_COOKIE_NAME) or "").strip()
    header_csrf = str(request.headers.get(CSRF_HEADER_NAME) or "").strip()
    if not cookie_csrf or not header_csrf:
        return False
    return hmac.compare_digest(cookie_csrf, header_csrf) and hmac.compare_digest(session_csrf, cookie_csrf)


def _request_origin(request: Request) -> str:
    proto = request.headers.get("x-forwarded-proto", "").split(",", 1)[0].strip().lower() or request.url.scheme
    host = request.headers.get("x-forwarded-host", "").split(",", 1)[0].strip() or request.headers.get("host", "")
    if not host:
        host = request.url.netloc
    return f"{proto}://{host}".rstrip("/")


def _origin_from_referer(referer: str | None) -> str:
    raw = str(referer or "").strip()
    if not raw:
        return ""
    parsed = urlsplit(raw)
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme.lower()}://{parsed.netloc}".rstrip("/")


def _validate_same_origin(request: Request) -> bool:
    expected = _request_origin(request)
    origin = str(request.headers.get("origin") or "").strip().rstrip("/")
    referer_origin = _origin_from_referer(request.headers.get("referer"))
    if origin:
        return hmac.compare_digest(origin.lower(), expected.lower())
    if referer_origin:
        return hmac.compare_digest(referer_origin.lower(), expected.lower())
    return False


def _request_id(request: Request) -> str | None:
    value = str(request.headers.get("x-request-id") or "").strip()
    return value or None


def _validate_upload_payload(payload: bytes):
    if not payload:
        raise HTTPException(status_code=400, detail="업로드 파일이 비어 있습니다.")
    if len(payload) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"업로드 파일 용량이 제한을 초과했습니다. 최대 {settings.max_upload_size_mb}MB까지 가능합니다.",
        )


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",", 1)[0].strip()
    if forwarded:
        return forwarded
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _login_attempt_key(request: Request, username: str) -> str:
    return f"{_client_ip(request)}|{username.strip().lower()[:120]}"


def _sanitize_login_username(value: str | None) -> str:
    return str(value or "").strip()[:120]


def _safe_next_path(raw_value: str | None) -> str | None:
    candidate = str(raw_value or "").strip()
    if not candidate:
        return None
    parsed = urlsplit(candidate)
    if parsed.scheme or parsed.netloc:
        return None
    if not candidate.startswith("/") or candidate.startswith("//"):
        return None
    if candidate.startswith("/login") or candidate.startswith("/logout"):
        return None
    return candidate


def _request_path_with_query(request: Request) -> str:
    return request.url.path + (f"?{request.url.query}" if request.url.query else "")


def _login_redirect_url(
    *,
    error: str | None = None,
    username: str | None = None,
    next_path: str | None = None,
    retry_after_seconds: int | None = None,
) -> str:
    params: dict[str, str] = {}
    if error:
        params["error"] = error
    safe_username = _sanitize_login_username(username)
    if safe_username:
        params["username"] = safe_username
    safe_next = _safe_next_path(next_path)
    if safe_next:
        params["next"] = safe_next
    if error == "locked" and retry_after_seconds and int(retry_after_seconds) > 0:
        params["retry_after"] = str(int(retry_after_seconds))
    return "/login" + (f"?{urlencode(params)}" if params else "")


def _render_login_page(
    *,
    error: str | None = None,
    username: str | None = None,
    next_path: str | None = None,
    retry_after_seconds: int | None = None,
) -> HTMLResponse:
    error_message = ""
    if error == "locked":
        retry_after = max(1, int(retry_after_seconds or 0))
        error_message = f"로그인 시도가 너무 많아 잠시 잠겼습니다. {retry_after}초 후 다시 시도해주세요."
    elif error == "csrf":
        error_message = "로그인 요청이 올바르지 않습니다. 다시 로그인 화면에서 시도해주세요."
    elif error == "1":
        error_message = "아이디 또는 비밀번호가 올바르지 않습니다."

    template = (static_dir / "login.html").read_text(encoding="utf-8")
    html = (
        template.replace("__LOGIN_ERROR_CLASS__", "show" if error_message else "")
        .replace("__LOGIN_ERROR_MESSAGE__", escape(error_message))
        .replace("__LOGIN_USERNAME__", escape(_sanitize_login_username(username), quote=True))
        .replace("__LOGIN_NEXT__", escape(_safe_next_path(next_path) or "", quote=True))
    )
    response = HTMLResponse(content=html)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


def _is_login_locked(key: str) -> tuple[bool, int]:
    now = time.time()
    with _LOGIN_ATTEMPT_LOCK:
        state = _LOGIN_ATTEMPT_STATE.get(key)
        if not state:
            return False, 0
        locked_until = float(state.get("locked_until", 0))
        if locked_until > now:
            return True, int(max(1, locked_until - now))
        first_failed_at = float(state.get("first_failed_at", 0))
        if first_failed_at and now - first_failed_at > LOGIN_ATTEMPT_WINDOW_SECONDS:
            _LOGIN_ATTEMPT_STATE.pop(key, None)
    return False, 0


def _register_login_failure(key: str) -> tuple[bool, int]:
    now = time.time()
    with _LOGIN_ATTEMPT_LOCK:
        state = _LOGIN_ATTEMPT_STATE.get(key)
        if not state or now - float(state.get("first_failed_at", 0)) > LOGIN_ATTEMPT_WINDOW_SECONDS:
            state = {"count": 1, "first_failed_at": now, "locked_until": 0}
        else:
            state["count"] = float(state.get("count", 0)) + 1
            state["first_failed_at"] = float(state.get("first_failed_at", now))
        if state["count"] >= LOGIN_MAX_ATTEMPTS:
            state["locked_until"] = now + LOGIN_LOCKOUT_SECONDS
        _LOGIN_ATTEMPT_STATE[key] = state
        locked_until = float(state.get("locked_until", 0))
    if locked_until > now:
        return True, int(max(1, locked_until - now))
    return False, 0


def _clear_login_failures(key: str):
    with _LOGIN_ATTEMPT_LOCK:
        _LOGIN_ATTEMPT_STATE.pop(key, None)


def _apply_security_headers(request: Request, response: Response) -> Response:
    if request.url.path.startswith("/api/v1"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault(
        "Content-Security-Policy",
        (
            "default-src 'self'; "
            "img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' data: https://fonts.gstatic.com; "
            "script-src 'self' 'unsafe-inline'; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "frame-ancestors 'none'"
        ),
    )
    if _is_https_request(request):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


def get_current_user(request: Request, db: Session = Depends(get_db)) -> models.AppUser:
    payload = _session_payload_or_401(request)
    user = _find_active_user_by_username(db, payload.get("u"))
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
    return user


def require_admin(current_user: models.AppUser = Depends(get_current_user)) -> models.AppUser:
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="관리자 권한이 필요합니다.")
    return current_user


def _ensure_default_admin_user():
    with Session(bind=engine) as db:
        user = db.query(models.AppUser).filter(models.AppUser.username == settings.auth_username).first()
        if user:
            return
        db.add(
            models.AppUser(
                username=settings.auth_username,
                password_hash=_hash_password(settings.auth_password),
                display_name=settings.auth_display_name,
                role="admin",
                is_active=True,
            )
        )
        db.commit()


def _build_auth_me_payload(*, current_user: models.AppUser, remaining_seconds: int) -> dict[str, object]:
    return {
        "username": current_user.username,
        "display_name": current_user.display_name,
        "role": current_user.role,
        "session_expires_in_seconds": remaining_seconds,
        "session_ttl_seconds": SESSION_TTL_SECONDS,
        "created_at": current_user.created_at,
        "is_default_admin": current_user.username == settings.auth_username,
    }


def _normalize_admin_username(raw_value: str | None) -> str:
    username = str(raw_value or "").strip()
    if not username:
        raise HTTPException(status_code=400, detail="아이디는 필수입니다.")
    if len(username) > 120:
        raise HTTPException(status_code=400, detail="아이디는 120자 이하여야 합니다.")
    if any(char.isspace() for char in username):
        raise HTTPException(status_code=400, detail="아이디에는 공백을 포함할 수 없습니다.")
    return username


def _active_admin_count(db: Session) -> int:
    return (
        db.query(func.count(models.AppUser.id))
        .filter(models.AppUser.role == "admin", models.AppUser.is_active.is_(True))
        .scalar()
        or 0
    )


def _serialize_admin_user(user: models.AppUser, *, current_user: models.AppUser, active_admin_count: int) -> dict[str, object]:
    is_current_user = user.id == current_user.id
    is_default_admin = user.username == settings.auth_username
    is_last_active_admin = user.role == "admin" and user.is_active and active_admin_count <= 1
    can_change_role = not is_current_user and not is_last_active_admin
    can_toggle_active = not is_current_user and not is_last_active_admin
    can_reset_password = not is_current_user
    can_delete = not is_current_user and not is_default_admin and not is_last_active_admin

    notes: list[str] = []
    if is_current_user:
        notes.append("현재 로그인한 계정은 권한/활성 상태를 바꾸거나 관리자 비밀번호 재설정을 사용할 수 없습니다.")
    if is_default_admin:
        notes.append("기본 admin 계정은 삭제할 수 없습니다.")
    if is_last_active_admin:
        notes.append("마지막 활성 관리자 계정은 권한 변경, 비활성화, 삭제할 수 없습니다.")

    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": user.created_at,
        "is_current_user": is_current_user,
        "is_default_admin": is_default_admin,
        "can_change_role": can_change_role,
        "can_toggle_active": can_toggle_active,
        "can_reset_password": can_reset_password,
        "can_delete": can_delete,
        "management_note": " ".join(notes) if notes else None,
    }


def _reference_tab_setting_key(tab_key: str) -> str:
    return f"reference_tab_label:{tab_key}"


def _get_dashboard_risk_weights(db: Session) -> dict[str, int]:
    row = db.query(models.AppSetting).filter(models.AppSetting.setting_key == DASHBOARD_RISK_WEIGHTS_SETTING_KEY).first()
    if not row or not str(row.setting_value or "").strip():
        return dict(DEFAULT_DASHBOARD_RISK_WEIGHTS)
    try:
        parsed = json.loads(row.setting_value)
    except json.JSONDecodeError:
        return dict(DEFAULT_DASHBOARD_RISK_WEIGHTS)
    merged = dict(DEFAULT_DASHBOARD_RISK_WEIGHTS)
    if isinstance(parsed, dict):
        for key in merged:
            try:
                value = int(parsed.get(key, merged[key]))
            except (TypeError, ValueError):
                value = merged[key]
            merged[key] = max(0, min(100, value))
    return merged


def _save_dashboard_risk_weights(db: Session, weights: dict[str, int]) -> dict[str, int]:
    merged = dict(DEFAULT_DASHBOARD_RISK_WEIGHTS)
    for key in merged:
        value = int(weights.get(key, merged[key]))
        merged[key] = max(0, min(100, value))
    encoded = json.dumps(merged, ensure_ascii=False)
    row = db.query(models.AppSetting).filter(models.AppSetting.setting_key == DASHBOARD_RISK_WEIGHTS_SETTING_KEY).first()
    if row:
        row.setting_value = encoded
    else:
        db.add(models.AppSetting(setting_key=DASHBOARD_RISK_WEIGHTS_SETTING_KEY, setting_value=encoded))
    db.commit()
    return merged


def _get_reference_tab_labels(db: Session) -> dict[str, str]:
    labels = dict(REFERENCE_TAB_DEFAULT_LABELS)
    rows = (
        db.query(models.AppSetting.setting_key, models.AppSetting.setting_value)
        .filter(models.AppSetting.setting_key.like("reference_tab_label:%"))
        .all()
    )
    for setting_key, setting_value in rows:
        tab_key = setting_key.split(":", 1)[1] if ":" in setting_key else ""
        if tab_key in labels and setting_value.strip():
            labels[tab_key] = setting_value.strip()
    return labels


def _get_reference_tab_order(db: Session) -> list[str]:
    hidden_rows = db.query(models.AppSetting).filter(models.AppSetting.setting_key == REFERENCE_TAB_HIDDEN_SETTING_KEY).first()
    hidden: set[str] = set()
    if hidden_rows and hidden_rows.setting_value.strip():
        try:
            parsed_hidden = json.loads(hidden_rows.setting_value)
            if isinstance(parsed_hidden, list):
                hidden = {str(item) for item in parsed_hidden if str(item) in REFERENCE_TAB_DEFAULT_LABELS}
        except json.JSONDecodeError:
            hidden = set()
    default_order = [key for key in REFERENCE_TAB_DEFAULT_LABELS.keys() if key not in hidden]
    row = db.query(models.AppSetting).filter(models.AppSetting.setting_key == REFERENCE_TAB_ORDER_SETTING_KEY).first()
    if not row or not row.setting_value.strip():
        return default_order
    try:
        parsed = json.loads(row.setting_value)
    except json.JSONDecodeError:
        return default_order
    if not isinstance(parsed, list):
        return default_order
    filtered = [str(item) for item in parsed if str(item) in default_order]
    for key in default_order:
        if key not in filtered:
            filtered.append(key)
    return filtered


def _reference_group_token_default(tab_key: str) -> str:
    return f"default:{tab_key}"


def _reference_group_token_custom(tab_id: int) -> str:
    return f"custom:{tab_id}"


def _get_hidden_reference_tab_keys(db: Session) -> list[str]:
    hidden_rows = db.query(models.AppSetting).filter(models.AppSetting.setting_key == REFERENCE_TAB_HIDDEN_SETTING_KEY).first()
    if not hidden_rows or not hidden_rows.setting_value.strip():
        return []
    try:
        parsed_hidden = json.loads(hidden_rows.setting_value)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed_hidden, list):
        return []
    hidden: list[str] = []
    for item in parsed_hidden:
        key = str(item)
        if key in REFERENCE_TAB_DEFAULT_LABELS and key not in hidden:
            hidden.append(key)
    return hidden


def _get_reference_group_order(db: Session) -> list[str]:
    default_order = _get_reference_tab_order(db)
    custom_ids = [row[0] for row in db.query(models.CustomReferenceTab.id).order_by(models.CustomReferenceTab.sort_order.asc(), models.CustomReferenceTab.id.asc()).all()]
    existing_tokens = [_reference_group_token_default(key) for key in default_order] + [
        _reference_group_token_custom(tab_id) for tab_id in custom_ids
    ]
    row = db.query(models.AppSetting).filter(models.AppSetting.setting_key == REFERENCE_GROUP_ORDER_SETTING_KEY).first()
    if not row or not row.setting_value.strip():
        return existing_tokens
    try:
        parsed = json.loads(row.setting_value)
    except json.JSONDecodeError:
        return existing_tokens
    if not isinstance(parsed, list):
        return existing_tokens
    incoming = [str(item) for item in parsed]
    filtered = [token for token in incoming if token in existing_tokens]
    for token in existing_tokens:
        if token not in filtered:
            filtered.append(token)
    return filtered


def _build_reference_group_rows(db: Session) -> list[dict[str, object]]:
    labels = _get_reference_tab_labels(db)
    visible_default_order = _get_reference_tab_order(db)
    hidden_default_keys = [key for key in REFERENCE_TAB_DEFAULT_LABELS.keys() if key not in set(visible_default_order)]
    default_counts = _default_reference_tab_counts(db)
    custom_rows = (
        db.query(models.CustomReferenceTab, func.count(models.CustomReferenceItem.id).label("item_count"))
        .outerjoin(models.CustomReferenceItem, models.CustomReferenceItem.tab_id == models.CustomReferenceTab.id)
        .group_by(models.CustomReferenceTab.id)
        .order_by(models.CustomReferenceTab.sort_order.asc(), models.CustomReferenceTab.id.asc())
        .all()
    )

    visible_by_token: dict[str, dict[str, object]] = {}
    for key in visible_default_order:
        token = _reference_group_token_default(key)
        visible_by_token[token] = {
            "kind": "default",
            "key": key,
            "id": None,
            "name": labels.get(key) or REFERENCE_TAB_DEFAULT_LABELS.get(key) or key,
            "item_count": int(default_counts.get(key, 0)),
            "is_visible": True,
            "order_token": token,
        }

    for tab, item_count in custom_rows:
        token = _reference_group_token_custom(tab.id)
        visible_by_token[token] = {
            "kind": "custom",
            "key": None,
            "id": tab.id,
            "name": tab.name,
            "item_count": int(item_count or 0),
            "is_visible": True,
            "order_token": token,
        }

    ordered_visible: list[dict[str, object]] = []
    for token in _get_reference_group_order(db):
        row = visible_by_token.get(token)
        if row:
            ordered_visible.append(row)

    hidden_rows: list[dict[str, object]] = []
    for key in hidden_default_keys:
        hidden_rows.append(
            {
                "kind": "default",
                "key": key,
                "id": None,
                "name": labels.get(key) or REFERENCE_TAB_DEFAULT_LABELS.get(key) or key,
                "item_count": int(default_counts.get(key, 0)),
                "is_visible": False,
                "order_token": _reference_group_token_default(key),
            }
        )

    return ordered_visible + hidden_rows


def _persist_reference_group_order(db: Session, order: list[str]) -> list[str]:
    visible_default_order = _get_reference_tab_order(db)
    visible_default_keys = set(visible_default_order)
    custom_rows = db.query(models.CustomReferenceTab.id).order_by(models.CustomReferenceTab.sort_order.asc(), models.CustomReferenceTab.id.asc()).all()
    custom_ids_in_db = [row[0] for row in custom_rows]
    custom_id_set = set(custom_ids_in_db)
    existing_tokens = [_reference_group_token_default(key) for key in visible_default_order] + [
        _reference_group_token_custom(tab_id) for tab_id in custom_ids_in_db
    ]
    filtered = [token for token in order if token in existing_tokens]
    for token in _get_reference_group_order(db):
        if token in existing_tokens and token not in filtered:
            filtered.append(token)
    for token in existing_tokens:
        if token not in filtered:
            filtered.append(token)

    row = db.query(models.AppSetting).filter(models.AppSetting.setting_key == REFERENCE_GROUP_ORDER_SETTING_KEY).first()
    encoded = json.dumps(filtered, ensure_ascii=False)
    if row:
        row.setting_value = encoded
    else:
        db.add(models.AppSetting(setting_key=REFERENCE_GROUP_ORDER_SETTING_KEY, setting_value=encoded))

    default_order = []
    custom_ids = []
    for token in filtered:
        if token.startswith("default:"):
            key = token.split(":", 1)[1]
            if key in visible_default_keys and key not in default_order:
                default_order.append(key)
        elif token.startswith("custom:"):
            raw_id = token.split(":", 1)[1]
            if raw_id.isdigit():
                tab_id = int(raw_id)
                if tab_id in custom_id_set and tab_id not in custom_ids:
                    custom_ids.append(tab_id)

    hidden_rows = db.query(models.AppSetting).filter(models.AppSetting.setting_key == REFERENCE_TAB_HIDDEN_SETTING_KEY).first()
    hidden: set[str] = set()
    if hidden_rows and hidden_rows.setting_value.strip():
        try:
            parsed_hidden = json.loads(hidden_rows.setting_value)
            if isinstance(parsed_hidden, list):
                hidden = {str(item) for item in parsed_hidden if str(item) in REFERENCE_TAB_DEFAULT_LABELS}
        except json.JSONDecodeError:
            hidden = set()
    visible_keys = [key for key in REFERENCE_TAB_DEFAULT_LABELS.keys() if key not in hidden]
    merged_default_order = [key for key in default_order if key in visible_keys]
    for key in visible_keys:
        if key not in merged_default_order:
            merged_default_order.append(key)
    tab_order_row = db.query(models.AppSetting).filter(models.AppSetting.setting_key == REFERENCE_TAB_ORDER_SETTING_KEY).first()
    tab_order_encoded = json.dumps(merged_default_order, ensure_ascii=False)
    if tab_order_row:
        tab_order_row.setting_value = tab_order_encoded
    else:
        db.add(models.AppSetting(setting_key=REFERENCE_TAB_ORDER_SETTING_KEY, setting_value=tab_order_encoded))

    if custom_ids:
        for order_idx, tab_id in enumerate(custom_ids, start=1):
            db.query(models.CustomReferenceTab).filter(models.CustomReferenceTab.id == tab_id).update(
                {models.CustomReferenceTab.sort_order: order_idx}
            )
    db.commit()
    return _get_reference_group_order(db)


def _default_reference_tab_counts(db: Session) -> dict[str, int]:
    return {
        "asset-type": db.query(func.count(models.AssetTypeRef.id)).scalar() or 0,
        "asset-status": db.query(func.count(models.AssetStatusRef.id)).scalar() or 0,
        "license-status": db.query(func.count(models.LicenseStatusRef.id)).scalar() or 0,
        "renewal-cycle": db.query(func.count(models.RenewalCycleRef.id)).scalar() or 0,
        "category": db.query(func.count(models.Category.id)).scalar() or 0,
        "vendor": db.query(func.count(models.Vendor.id)).scalar() or 0,
        "location": db.query(func.count(models.Location.id)).scalar() or 0,
        "work-group": db.query(func.count(models.WorkGroup.id)).scalar() or 0,
        "stock-type": db.query(func.count(models.StockType.id)).scalar() or 0,
    }


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    path = request.url.path
    public_paths = {"/", "/landing", "/help", "/health", "/favicon.ico", "/login", "/logout"}
    public_prefixes = ("/static/", "/docs", "/redoc", "/openapi.json")

    if path in public_paths or any(path.startswith(prefix) for prefix in public_prefixes):
        response = await call_next(request)
        return _apply_security_headers(request, response)

    current_user = _get_authenticated_user(request)
    if (path.startswith("/app") or path.startswith("/api/v1")) and current_user is None:
        if path.startswith("/api/v1"):
            return _apply_security_headers(request, JSONResponse(status_code=401, content={"detail": "로그인이 필요합니다."}))
        login_url = _login_redirect_url(next_path=_request_path_with_query(request))
        return _apply_security_headers(request, RedirectResponse(url=login_url, status_code=303))

    if (
        path.startswith("/api/v1")
        and request.method in WRITE_METHODS
        and current_user is not None
        and not _validate_same_origin(request)
    ):
        return _apply_security_headers(
            request,
            JSONResponse(status_code=403, content={"detail": "허용되지 않은 요청 출처입니다. 동일 출처에서 다시 시도해주세요."}),
        )

    if (
        path.startswith("/api/v1")
        and request.method in WRITE_METHODS
        and current_user is not None
        and not _validate_csrf(request)
    ):
        return _apply_security_headers(
            request,
            JSONResponse(status_code=403, content={"detail": "CSRF 검증에 실패했습니다. 새로고침 후 다시 시도해주세요."}),
        )

    if (
        path.startswith("/api/v1")
        and request.method in WRITE_METHODS
        and path not in WRITE_PATH_EXCEPTIONS
        and current_user is not None
        and current_user.role not in WRITER_ROLES
    ):
        return _apply_security_headers(request, JSONResponse(status_code=403, content={"detail": "쓰기 권한이 필요합니다."}))

    response = await call_next(request)
    return _apply_security_headers(request, response)

SAMPLE_REFERENCE_DATA = {
    "categories": ["Laptop", "Desktop", "Server", "Network", "Mobile", "Software", "Subscription", "Security"],
    "vendors": ["Lenovo", "Dell", "HP", "Apple", "Microsoft", "Adobe", "Cisco", "Atlassian", "Google", "VMware"],
    "locations": ["서울 본사", "부산 지사", "대전 연구소", "광주 센터", "클라우드"],
    "work_groups": ["S2B"],
    "stock_types": ["재고", "사용중", "수리중", "폐기 예정"],
    "asset_types": ["하드웨어", "소프트웨어", "서브스크립션", "기타"],
    "asset_statuses": ["재고", "할당됨", "유지보수", "퇴역", "폐기"],
    "license_statuses": ["사용중", "만료"],
    "renewal_cycles": ["월간", "분기", "반기", "연간", "1회"],
}


def ensure_schema_updates():
    if engine.dialect.name != "postgresql":
        return
    statements = [
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS asset_type VARCHAR(30) DEFAULT '하드웨어' NOT NULL",
        "ALTER TABLE assets ALTER COLUMN asset_type SET DEFAULT '하드웨어'",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS fixed_asset_number VARCHAR(120)",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS asset_ownership VARCHAR(120)",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS ownership_name VARCHAR(120)",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS hostname VARCHAR(255)",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS operating_ip VARCHAR(120)",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS other_ip VARCHAR(255)",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS manufacturer VARCHAR(150)",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS maintenance_company VARCHAR(150)",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS license_plan VARCHAR(120)",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS contract_start_date DATE",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS contract_end_date DATE",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS renewal_cycle VARCHAR(30)",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS asset_meta JSONB",
        "ALTER TABLE categories ADD COLUMN IF NOT EXISTS sort_order INTEGER DEFAULT 1000 NOT NULL",
        "ALTER TABLE vendors ADD COLUMN IF NOT EXISTS sort_order INTEGER DEFAULT 1000 NOT NULL",
        "ALTER TABLE locations ADD COLUMN IF NOT EXISTS sort_order INTEGER DEFAULT 1000 NOT NULL",
        "ALTER TABLE stock_types ADD COLUMN IF NOT EXISTS system_key VARCHAR(30)",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS work_group_id INTEGER",
        "ALTER TABLE work_groups ADD COLUMN IF NOT EXISTS sort_order INTEGER DEFAULT 1000 NOT NULL",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS stock_type_id INTEGER",
        "ALTER TABLE custom_reference_tabs ADD COLUMN IF NOT EXISTS sort_order INTEGER DEFAULT 1000 NOT NULL",
        "ALTER TABLE custom_reference_items ADD COLUMN IF NOT EXISTS sort_order INTEGER DEFAULT 1000 NOT NULL",
        "ALTER TABLE asset_status_refs ADD COLUMN IF NOT EXISTS system_key VARCHAR(30)",
        "ALTER TABLE asset_status_refs ADD COLUMN IF NOT EXISTS badge_tone VARCHAR(20) DEFAULT 'default' NOT NULL",
        "ALTER TABLE assets ALTER COLUMN status TYPE VARCHAR(30) USING status::text",
        "ALTER TABLE assets ALTER COLUMN status SET DEFAULT '재고'",
        "ALTER TABLE software_licenses ALTER COLUMN status TYPE VARCHAR(50) USING status::text",
        "ALTER TABLE software_licenses ALTER COLUMN status SET DEFAULT '사용중'",
        "ALTER TABLE software_licenses ADD COLUMN IF NOT EXISTS vendor_name VARCHAR(150)",
        "ALTER TABLE software_licenses ADD COLUMN IF NOT EXISTS purchase_date DATE",
        "ALTER TABLE software_licenses ADD COLUMN IF NOT EXISTS purchase_cost DOUBLE PRECISION",
        "ALTER TABLE software_licenses ADD COLUMN IF NOT EXISTS contract_start_date DATE",
        "ALTER TABLE software_licenses ADD COLUMN IF NOT EXISTS contract_end_date DATE",
        "ALTER TABLE software_licenses ADD COLUMN IF NOT EXISTS notes TEXT",
        "ALTER TABLE license_status_refs ADD COLUMN IF NOT EXISTS badge_tone VARCHAR(20) DEFAULT 'info' NOT NULL",
        "ALTER TABLE software_license_histories ADD COLUMN IF NOT EXISTS event_type VARCHAR(50) DEFAULT 'update' NOT NULL",
        "ALTER TABLE software_license_histories ADD COLUMN IF NOT EXISTS changed_by VARCHAR(120)",
        "ALTER TABLE software_license_histories ADD COLUMN IF NOT EXISTS source VARCHAR(255)",
        "ALTER TABLE software_license_histories ADD COLUMN IF NOT EXISTS comment TEXT",
        "ALTER TABLE software_license_histories ADD COLUMN IF NOT EXISTS request_id VARCHAR(120)",
        "ALTER TABLE asset_histories ADD COLUMN IF NOT EXISTS event_type VARCHAR(50) DEFAULT 'update' NOT NULL",
        "ALTER TABLE asset_histories ADD COLUMN IF NOT EXISTS changed_by VARCHAR(120)",
        "ALTER TABLE asset_histories ADD COLUMN IF NOT EXISTS source VARCHAR(255)",
        "ALTER TABLE asset_histories ADD COLUMN IF NOT EXISTS comment TEXT",
        "ALTER TABLE asset_histories ADD COLUMN IF NOT EXISTS request_id VARCHAR(120)",
        "UPDATE categories SET sort_order = id WHERE sort_order = 1000",
        "UPDATE vendors SET sort_order = id WHERE sort_order = 1000",
        "UPDATE locations SET sort_order = id WHERE sort_order = 1000",
        "UPDATE work_groups SET sort_order = id WHERE sort_order = 1000",
        "UPDATE custom_reference_tabs SET sort_order = id WHERE sort_order = 1000",
        "UPDATE custom_reference_items SET sort_order = id WHERE sort_order = 1000",
        "UPDATE asset_status_refs SET badge_tone = 'default' WHERE badge_tone IS NULL OR badge_tone = ''",
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'assets_work_group_id_fkey'
            ) THEN
                ALTER TABLE assets
                    ADD CONSTRAINT assets_work_group_id_fkey
                    FOREIGN KEY (work_group_id) REFERENCES work_groups(id);
            END IF;
        END$$;
        """,
    ]
    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))


def _normalize_asset_type_status_to_korean(db: Session):
    asset_type_map = {
        "hardware": "하드웨어",
        "software": "소프트웨어",
        "subscription": "서브스크립션",
        "other": "기타",
    }
    status_map = {
        "in_stock": "재고",
        "assigned": "할당됨",
        "maintenance": "유지보수",
        "retired": "퇴역",
        "disposed": "폐기",
    }
    for old_name, new_name in asset_type_map.items():
        db.query(models.Asset).filter(models.Asset.asset_type == old_name).update({models.Asset.asset_type: new_name})
    for old_name, new_name in status_map.items():
        db.query(models.Asset).filter(models.Asset.status == old_name).update({models.Asset.status: new_name})
    db.flush()


def _parse_structured_notes_text(notes: str | None) -> dict[str, str]:
    raw = str(notes or "").strip()
    note_map: dict[str, str] = {}
    if not raw:
        return note_map
    for chunk in raw.split(" | "):
        line = chunk.strip()
        if not line or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if not key or not value:
            continue
        note_map[key] = value
    return note_map


def _backfill_asset_meta_from_notes(db: Session):
    rows = db.query(models.Asset).filter(models.Asset.asset_meta.is_(None), models.Asset.notes.isnot(None)).all()
    for asset in rows:
        parsed = _parse_structured_notes_text(asset.notes)
        if parsed:
            asset.asset_meta = parsed
    db.flush()


def ensure_default_references():
    with Session(bind=engine) as db:
        _normalize_asset_type_status_to_korean(db)
        _backfill_asset_meta_from_notes(db)
        legacy_work_group_rows = (
            db.query(models.Location.id, models.Location.name)
            .filter(models.Location.address == "업무그룹")
            .order_by(models.Location.sort_order.asc(), models.Location.id.asc())
            .all()
        )
        for _, work_group_name in legacy_work_group_rows:
            if not work_group_name:
                continue
            exists = db.query(models.WorkGroup).filter(models.WorkGroup.name == work_group_name).first()
            if exists:
                continue
            db.add(models.WorkGroup(name=work_group_name, sort_order=(db.query(func.max(models.WorkGroup.sort_order)).scalar() or 0) + 1))
        db.flush()
        for legacy_location_id, work_group_name in legacy_work_group_rows:
            target = db.query(models.WorkGroup).filter(models.WorkGroup.name == work_group_name).first()
            if not target:
                continue
            db.query(models.Asset).filter(models.Asset.location_id == legacy_location_id).update(
                {models.Asset.work_group_id: target.id, models.Asset.location_id: None},
                synchronize_session=False,
            )
        db.query(models.Location).filter(models.Location.address == "업무그룹").delete(synchronize_session=False)

        _seed_reference_rows(db, models.Category, SAMPLE_REFERENCE_DATA["categories"])
        _seed_reference_rows(db, models.Vendor, SAMPLE_REFERENCE_DATA["vendors"])
        _seed_reference_rows(db, models.Location, SAMPLE_REFERENCE_DATA["locations"])
        _seed_reference_rows(db, models.WorkGroup, SAMPLE_REFERENCE_DATA["work_groups"])
        for order, name in enumerate(SAMPLE_REFERENCE_DATA["stock_types"], start=1):
            found = db.query(models.StockType).filter(models.StockType.name == name).first()
            inferred_system_key = crud._inferred_stock_type_system_key(name)
            if found:
                if not str(found.system_key or "").strip():
                    found.system_key = inferred_system_key
                continue
            db.add(
                models.StockType(
                    name=name,
                    system_key=inferred_system_key,
                    sort_order=order,
                )
            )

        asset_type_desc = {
            "하드웨어": "PC, 서버, 네트워크, 모바일 등 물리 장비",
            "소프트웨어": "OS/애플리케이션 등 설치형 소프트웨어",
            "서브스크립션": "SaaS/정기구독/클라우드 서비스",
            "기타": "기타 분류 자산",
        }
        for order, name in enumerate(SAMPLE_REFERENCE_DATA["asset_types"], start=1):
            found = db.query(models.AssetTypeRef).filter(models.AssetTypeRef.name == name).first()
            if found:
                if not found.description:
                    found.description = asset_type_desc.get(name)
                continue
            db.add(models.AssetTypeRef(name=name, description=asset_type_desc.get(name), sort_order=order))

        status_desc = {
            "재고": "사용 가능 재고 상태",
            "할당됨": "사용자/부서에 할당된 상태",
            "유지보수": "수리 또는 점검 중 상태",
            "퇴역": "운영 종료 상태",
            "폐기": "폐기 완료 상태",
        }
        for order, name in enumerate(SAMPLE_REFERENCE_DATA["asset_statuses"], start=1):
            found = db.query(models.AssetStatusRef).filter(models.AssetStatusRef.name == name).first()
            inferred_system_key = crud._inferred_asset_status_system_key(name)
            inferred_badge_tone = crud._asset_status_badge_tone_from_system_key(inferred_system_key)
            if found:
                if not found.description:
                    found.description = status_desc.get(name)
                if not str(found.system_key or "").strip():
                    found.system_key = inferred_system_key
                if not str(found.badge_tone or "").strip():
                    found.badge_tone = inferred_badge_tone
                continue
            db.add(
                models.AssetStatusRef(
                    name=name,
                    description=status_desc.get(name),
                    system_key=inferred_system_key,
                    badge_tone=inferred_badge_tone,
                    sort_order=order,
                )
            )

        license_status_desc = {
            "사용중": "현재 사용 가능한 상태",
            "만료": "계약/라이선스가 만료된 상태",
        }
        license_status_tone = {
            "사용중": "success",
            "만료": "danger",
        }
        for order, name in enumerate(SAMPLE_REFERENCE_DATA["license_statuses"], start=1):
            found = db.query(models.LicenseStatusRef).filter(models.LicenseStatusRef.name == name).first()
            if found:
                if not found.description:
                    found.description = license_status_desc.get(name)
                if not found.badge_tone:
                    found.badge_tone = license_status_tone.get(name, "info")
                continue
            db.add(
                models.LicenseStatusRef(
                    name=name,
                    description=license_status_desc.get(name),
                    badge_tone=license_status_tone.get(name, "info"),
                    sort_order=order,
                )
            )

        for order, name in enumerate(SAMPLE_REFERENCE_DATA["renewal_cycles"], start=1):
            found = db.query(models.RenewalCycleRef).filter(models.RenewalCycleRef.name == name).first()
            if found:
                continue
            db.add(models.RenewalCycleRef(name=name, description=name, sort_order=order))

        for stock_type in db.query(models.StockType).all():
            if not str(stock_type.system_key or "").strip():
                stock_type.system_key = crud._inferred_stock_type_system_key(stock_type.name)

        status_rows = db.query(models.AssetStatusRef).all()
        status_key_by_name: dict[str, str | None] = {}
        for status_row in status_rows:
            if not str(status_row.system_key or "").strip():
                status_row.system_key = crud._inferred_asset_status_system_key(status_row.name)
            if not str(status_row.badge_tone or "").strip():
                status_row.badge_tone = crud._asset_status_badge_tone_from_system_key(status_row.system_key)
            status_key_by_name[status_row.name] = crud._asset_status_effective_system_key(status_row)

        # Backfill legacy rows where stock_type_id is empty so stock-type filter works on existing data.
        stock_type_id_by_system_key: dict[str, int] = {}
        for item in db.query(models.StockType).all():
            system_key = crud._stock_type_effective_system_key(item)
            if system_key and system_key not in stock_type_id_by_system_key:
                stock_type_id_by_system_key[system_key] = item.id
        assets_without_stock_type = db.query(models.Asset).filter(models.Asset.stock_type_id.is_(None)).all()
        for asset in assets_without_stock_type:
            status_system_key = status_key_by_name.get(asset.status or "") or crud._inferred_asset_status_system_key(asset.status)
            mapped_id = stock_type_id_by_system_key.get(status_system_key or "")
            if mapped_id:
                asset.stock_type_id = mapped_id

        # Remove legacy English reference names after data has been normalized.
        db.query(models.AssetTypeRef).filter(models.AssetTypeRef.name.in_(["hardware", "software", "subscription", "other"])).delete(
            synchronize_session=False
        )
        db.query(models.AssetStatusRef).filter(
            models.AssetStatusRef.name.in_(["in_stock", "assigned", "maintenance", "retired", "disposed"])
        ).delete(synchronize_session=False)
        db.query(models.SoftwareLicense).filter(models.SoftwareLicense.status == "active").update(
            {models.SoftwareLicense.status: "사용중"}, synchronize_session=False
        )
        db.query(models.SoftwareLicense).filter(models.SoftwareLicense.status == "expired").update(
            {models.SoftwareLicense.status: "만료"}, synchronize_session=False
        )
        db.commit()


@app.get("/health", tags=["System"])
def health_check():
    return {"status": "ok", "service": settings.app_name, "env": settings.app_env}


@app.get("/login", tags=["Pages"])
def login_page(request: Request):
    next_path = _safe_next_path(request.query_params.get("next"))
    if _is_authenticated(request):
        return RedirectResponse(url=next_path or "/app", status_code=303)
    return _render_login_page(
        error=request.query_params.get("error"),
        username=request.query_params.get("username"),
        next_path=next_path,
        retry_after_seconds=request.query_params.get("retry_after"),
    )


@app.post("/login", tags=["Pages"])
def login_action(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    next: str | None = Form(None),
    db: Session = Depends(get_db),
):
    username = _sanitize_login_username(username)
    next_path = _safe_next_path(next)
    attempt_key = _login_attempt_key(request, username)
    locked, retry_after_seconds = _is_login_locked(attempt_key)
    if locked:
        return RedirectResponse(
            url=_login_redirect_url(
                error="locked",
                username=username,
                next_path=next_path,
                retry_after_seconds=retry_after_seconds,
            ),
            status_code=303,
        )
    user = db.query(models.AppUser).filter(models.AppUser.username == username).first()
    if not user or not user.is_active or not _verify_password(password, user.password_hash):
        locked_now, locked_retry_after = _register_login_failure(attempt_key)
        return RedirectResponse(
            url=_login_redirect_url(
                error="locked" if locked_now else "1",
                username=username,
                next_path=next_path,
                retry_after_seconds=locked_retry_after,
            ),
            status_code=303,
        )
    _clear_login_failures(attempt_key)
    response = RedirectResponse(url=next_path or "/app", status_code=303)
    _set_session_cookie(response, request, user.username)
    return response


@app.get("/logout", tags=["Pages"])
def logout():
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


@app.get("/api/v1/auth/me", response_model=schemas.AuthMeRead, tags=["Auth"])
def auth_me(request: Request, current_user: models.AppUser = Depends(get_current_user)):
    payload = _session_payload_or_401(request)
    remaining_seconds = max(0, int(payload.get("exp", 0)) - int(time.time()))
    return _build_auth_me_payload(current_user=current_user, remaining_seconds=remaining_seconds)


@app.post("/api/v1/auth/touch", response_model=schemas.AuthMeRead, tags=["Auth"])
def auth_touch(request: Request, current_user: models.AppUser = Depends(get_current_user)):
    response = JSONResponse(
        content=jsonable_encoder(_build_auth_me_payload(current_user=current_user, remaining_seconds=SESSION_TTL_SECONDS))
    )
    _set_session_cookie(response, request, current_user.username)
    return response


@app.patch("/api/v1/auth/me", response_model=schemas.AuthMeRead, tags=["Auth"])
def auth_update_me(
    payload: schemas.AuthProfileUpdateRequest,
    request: Request,
    current_user: models.AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    display_name = payload.display_name
    current_user.display_name = display_name.strip() if isinstance(display_name, str) and display_name.strip() else None
    db.commit()
    db.refresh(current_user)
    session_payload = _session_payload_or_401(request)
    remaining_seconds = max(0, int(session_payload.get("exp", 0)) - int(time.time()))
    return _build_auth_me_payload(current_user=current_user, remaining_seconds=remaining_seconds)


@app.post("/api/v1/auth/change-password", status_code=204, tags=["Auth"])
def auth_change_password(
    payload: schemas.AuthPasswordChangeRequest,
    current_user: models.AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not _verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="현재 비밀번호가 올바르지 않습니다.")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=400, detail="새 비밀번호는 현재 비밀번호와 달라야 합니다.")
    current_user.password_hash = _hash_password(payload.new_password)
    db.commit()
    return Response(status_code=204)


@app.get("/api/v1/admin/users", response_model=list[schemas.UserRead], tags=["Admin Users"])
def admin_list_users(current_user: models.AppUser = Depends(require_admin), db: Session = Depends(get_db)):
    users = db.query(models.AppUser).order_by(models.AppUser.id.asc()).all()
    active_admin_count = _active_admin_count(db)
    return [_serialize_admin_user(user, current_user=current_user, active_admin_count=active_admin_count) for user in users]


@app.post("/api/v1/admin/users", response_model=schemas.UserRead, tags=["Admin Users"])
def admin_create_user(payload: schemas.UserCreate, current_user: models.AppUser = Depends(require_admin), db: Session = Depends(get_db)):
    username = _normalize_admin_username(payload.username)
    user = models.AppUser(
        username=username,
        password_hash=_hash_password(payload.password),
        display_name=payload.display_name.strip() if isinstance(payload.display_name, str) and payload.display_name.strip() else None,
        role=payload.role,
        is_active=payload.is_active,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="동일한 username이 이미 존재합니다.") from None
    db.refresh(user)
    return _serialize_admin_user(user, current_user=current_user, active_admin_count=_active_admin_count(db))


@app.patch("/api/v1/admin/users/{user_id}", response_model=schemas.UserRead, tags=["Admin Users"])
def admin_update_user(
    user_id: int,
    payload: schemas.UserUpdate,
    current_user: models.AppUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(models.AppUser).filter(models.AppUser.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다.")

    updates = payload.model_dump(exclude_unset=True)
    if user.id == current_user.id:
        if "role" in updates and updates["role"] is not None and updates["role"] != user.role:
            raise HTTPException(status_code=400, detail="현재 로그인한 계정은 권한 또는 활성 상태를 변경할 수 없습니다.")
        if "is_active" in updates and updates["is_active"] is not None and updates["is_active"] != user.is_active:
            raise HTTPException(status_code=400, detail="현재 로그인한 계정은 권한 또는 활성 상태를 변경할 수 없습니다.")
        if "password" in updates and updates["password"]:
            raise HTTPException(status_code=400, detail="현재 로그인한 계정의 비밀번호는 내 정보에서 변경해주세요.")

    next_role = updates.get("role", user.role)
    next_is_active = updates.get("is_active", user.is_active)
    if user.role == "admin" and (next_role != "admin" or not next_is_active):
        if _active_admin_count(db) <= 1:
            raise HTTPException(status_code=400, detail="마지막 관리자 계정은 비활성화/권한변경할 수 없습니다.")

    if "display_name" in updates:
        value = updates["display_name"]
        user.display_name = value.strip() if isinstance(value, str) and value.strip() else None
    if "role" in updates and updates["role"] is not None:
        user.role = updates["role"]
    if "is_active" in updates and updates["is_active"] is not None:
        user.is_active = updates["is_active"]
    if "password" in updates and updates["password"]:
        user.password_hash = _hash_password(updates["password"])

    db.commit()
    db.refresh(user)
    return _serialize_admin_user(user, current_user=current_user, active_admin_count=_active_admin_count(db))


@app.delete("/api/v1/admin/users/{user_id}", status_code=204, tags=["Admin Users"])
def admin_delete_user(
    user_id: int,
    current_user: models.AppUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(models.AppUser).filter(models.AppUser.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다.")
    if user.username == settings.auth_username:
        raise HTTPException(status_code=400, detail="기본 admin 계정은 삭제할 수 없습니다.")
    if user.id == current_user.id:
        raise HTTPException(status_code=400, detail="현재 로그인한 계정은 삭제할 수 없습니다.")
    if user.role == "admin" and user.is_active and _active_admin_count(db) <= 1:
        raise HTTPException(status_code=400, detail="마지막 관리자 계정은 삭제할 수 없습니다.")
    db.delete(user)
    db.commit()
    return Response(status_code=204)


@app.get("/", tags=["Pages"])
def root_page():
    return FileResponse(static_dir / "landing.html")


@app.get("/app", tags=["Pages"])
def app_page():
    return FileResponse(static_dir / "app_dashboard.html")


@app.get("/app/dashboard", tags=["Pages"])
def app_dashboard_page():
    return FileResponse(static_dir / "app_dashboard.html")


@app.get("/app/reference", tags=["Pages"])
def app_reference_page():
    return FileResponse(static_dir / "app_reference.html")


@app.get("/app/reference-groups", tags=["Pages"])
def app_reference_groups_page():
    return FileResponse(static_dir / "app_reference_groups.html")


@app.get("/app/assets/new", tags=["Pages"])
def app_asset_create_page():
    return FileResponse(static_dir / "app_asset_create.html")


@app.get("/app/assets", tags=["Pages"])
def app_assets_page():
    return FileResponse(static_dir / "app_asset_list.html")


@app.get("/app/excel", tags=["Pages"])
def app_excel_page():
    return FileResponse(static_dir / "app_excel.html")


@app.get("/app/licenses", tags=["Pages"])
def app_licenses_page():
    return FileResponse(static_dir / "app_licenses.html")


@app.get("/app/licenses/list", tags=["Pages"])
def app_licenses_list_page():
    return FileResponse(static_dir / "app_license_list.html")


@app.get("/app/licenses/excel", tags=["Pages"])
def app_licenses_excel_page():
    return FileResponse(static_dir / "app_license_excel.html")


@app.get("/landing", tags=["Pages"])
def landing_page():
    return FileResponse(static_dir / "landing.html")


@app.get("/help", tags=["Pages"])
def help_page():
    return FileResponse(static_dir / "help.html")


@app.get("/app/help", tags=["Pages"])
def app_help_page():
    return FileResponse(static_dir / "app_help.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(static_dir / "favicon.svg", media_type="image/svg+xml")


@app.post("/api/v1/categories", response_model=schemas.CategoryRead, tags=["Reference Data"])
def create_category(payload: schemas.CategoryCreate, db: Session = Depends(get_db)):
    return crud.create_category(db, payload)


@app.get("/api/v1/categories", response_model=list[schemas.CategoryRead], tags=["Reference Data"])
def list_categories(db: Session = Depends(get_db)):
    return crud.list_categories(db)


@app.patch("/api/v1/categories/{category_id}", response_model=schemas.CategoryRead, tags=["Reference Data"])
def update_category_name(category_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    return crud.update_reference_name(db, models.Category, category_id, payload.name)


@app.post("/api/v1/categories/{category_id}/move", response_model=schemas.CategoryRead, tags=["Reference Data"])
def move_category(category_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.Category, category_id, direction)


@app.delete("/api/v1/categories/{category_id}", status_code=204, tags=["Reference Data"])
def delete_category(category_id: int, db: Session = Depends(get_db)):
    crud.delete_reference_if_unused(db, models.Category, models.Asset.category_id, category_id)
    return Response(status_code=204)


@app.post("/api/v1/categories/reorder", status_code=204, tags=["Reference Data"])
def reorder_categories(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.Category, payload.ids)
    return Response(status_code=204)


@app.post("/api/v1/vendors", response_model=schemas.VendorRead, tags=["Reference Data"])
def create_vendor(payload: schemas.VendorCreate, db: Session = Depends(get_db)):
    return crud.create_vendor(db, payload)


@app.get("/api/v1/vendors", response_model=list[schemas.VendorRead], tags=["Reference Data"])
def list_vendors(db: Session = Depends(get_db)):
    return crud.list_vendors(db)


@app.patch("/api/v1/vendors/{vendor_id}", response_model=schemas.VendorRead, tags=["Reference Data"])
def update_vendor_name(vendor_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    return crud.update_reference_name(db, models.Vendor, vendor_id, payload.name)


@app.post("/api/v1/vendors/{vendor_id}/move", response_model=schemas.VendorRead, tags=["Reference Data"])
def move_vendor(vendor_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.Vendor, vendor_id, direction)


@app.delete("/api/v1/vendors/{vendor_id}", status_code=204, tags=["Reference Data"])
def delete_vendor(vendor_id: int, db: Session = Depends(get_db)):
    crud.delete_reference_if_unused(db, models.Vendor, models.Asset.vendor_id, vendor_id)
    return Response(status_code=204)


@app.post("/api/v1/vendors/reorder", status_code=204, tags=["Reference Data"])
def reorder_vendors(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.Vendor, payload.ids)
    return Response(status_code=204)


@app.post("/api/v1/locations", response_model=schemas.LocationRead, tags=["Reference Data"])
def create_location(payload: schemas.LocationCreate, db: Session = Depends(get_db)):
    return crud.create_location(db, payload)


@app.get("/api/v1/locations", response_model=list[schemas.LocationRead], tags=["Reference Data"])
def list_locations(db: Session = Depends(get_db)):
    return crud.list_locations(db)


@app.patch("/api/v1/locations/{location_id}", response_model=schemas.LocationRead, tags=["Reference Data"])
def update_location_name(location_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    return crud.update_reference_name(db, models.Location, location_id, payload.name)


@app.post("/api/v1/locations/{location_id}/move", response_model=schemas.LocationRead, tags=["Reference Data"])
def move_location(location_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.Location, location_id, direction)


@app.delete("/api/v1/locations/{location_id}", status_code=204, tags=["Reference Data"])
def delete_location(location_id: int, db: Session = Depends(get_db)):
    crud.delete_reference_if_unused(db, models.Location, models.Asset.location_id, location_id)
    return Response(status_code=204)


@app.post("/api/v1/locations/reorder", status_code=204, tags=["Reference Data"])
def reorder_locations(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.Location, payload.ids)
    return Response(status_code=204)


@app.post("/api/v1/work-groups", response_model=schemas.WorkGroupRead, tags=["Reference Data"])
def create_work_group(payload: schemas.WorkGroupCreate, db: Session = Depends(get_db)):
    return crud.create_work_group(db, payload)


@app.get("/api/v1/work-groups", response_model=list[schemas.WorkGroupRead], tags=["Reference Data"])
def list_work_groups(db: Session = Depends(get_db)):
    return crud.list_work_groups(db)


@app.patch("/api/v1/work-groups/{work_group_id}", response_model=schemas.WorkGroupRead, tags=["Reference Data"])
def update_work_group_name(work_group_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    return crud.update_reference_name(db, models.WorkGroup, work_group_id, payload.name)


@app.post("/api/v1/work-groups/{work_group_id}/move", response_model=schemas.WorkGroupRead, tags=["Reference Data"])
def move_work_group(work_group_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.WorkGroup, work_group_id, direction)


@app.delete("/api/v1/work-groups/{work_group_id}", status_code=204, tags=["Reference Data"])
def delete_work_group(work_group_id: int, db: Session = Depends(get_db)):
    crud.delete_reference_if_unused(db, models.WorkGroup, models.Asset.work_group_id, work_group_id)
    return Response(status_code=204)


@app.post("/api/v1/work-groups/reorder", status_code=204, tags=["Reference Data"])
def reorder_work_groups(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.WorkGroup, payload.ids)
    return Response(status_code=204)


@app.post("/api/v1/stock-types", response_model=schemas.StockTypeRead, tags=["Reference Data"])
def create_stock_type(payload: schemas.StockTypeCreate, db: Session = Depends(get_db)):
    return crud.create_stock_type(db, payload)


@app.get("/api/v1/stock-types", response_model=list[schemas.StockTypeRead], tags=["Reference Data"])
def list_stock_types(db: Session = Depends(get_db)):
    return crud.list_stock_types(db)


@app.patch("/api/v1/stock-types/{stock_type_id}", response_model=schemas.StockTypeRead, tags=["Reference Data"])
def update_stock_type(stock_type_id: int, payload: schemas.StockTypeUpdate, db: Session = Depends(get_db)):
    return crud.update_stock_type(db, stock_type_id, payload)


@app.post("/api/v1/stock-types/{stock_type_id}/move", response_model=schemas.StockTypeRead, tags=["Reference Data"])
def move_stock_type(stock_type_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.StockType, stock_type_id, direction)


@app.delete("/api/v1/stock-types/{stock_type_id}", status_code=204, tags=["Reference Data"])
def delete_stock_type(stock_type_id: int, db: Session = Depends(get_db)):
    crud.delete_reference_if_unused(db, models.StockType, models.Asset.stock_type_id, stock_type_id)
    return Response(status_code=204)


@app.post("/api/v1/stock-types/reorder", status_code=204, tags=["Reference Data"])
def reorder_stock_types(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.StockType, payload.ids)
    return Response(status_code=204)


@app.post("/api/v1/custom-reference-tabs", response_model=schemas.CustomReferenceTabRead, tags=["Reference Data"])
def create_custom_reference_tab(payload: schemas.CustomReferenceTabCreate, db: Session = Depends(get_db)):
    return crud.create_custom_reference_tab(db, payload)


@app.get("/api/v1/custom-reference-tabs", response_model=list[schemas.CustomReferenceTabRead], tags=["Reference Data"])
def list_custom_reference_tabs(db: Session = Depends(get_db)):
    return crud.list_custom_reference_tabs(db)


@app.patch("/api/v1/custom-reference-tabs/{tab_id}", response_model=schemas.CustomReferenceTabRead, tags=["Reference Data"])
def update_custom_reference_tab_name(tab_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    row = crud.update_reference_name(db, models.CustomReferenceTab, tab_id, payload.name)
    row.item_count = db.query(func.count(models.CustomReferenceItem.id)).filter(models.CustomReferenceItem.tab_id == tab_id).scalar() or 0
    return row


@app.delete("/api/v1/custom-reference-tabs/{tab_id}", status_code=204, tags=["Reference Data"])
def delete_custom_reference_tab(tab_id: int, db: Session = Depends(get_db)):
    tab = db.query(models.CustomReferenceTab).filter(models.CustomReferenceTab.id == tab_id).first()
    if not tab:
        raise HTTPException(status_code=404, detail="Tab not found")
    item_count = db.query(func.count(models.CustomReferenceItem.id)).filter(models.CustomReferenceItem.tab_id == tab_id).scalar() or 0
    if item_count > 0:
        raise HTTPException(status_code=400, detail=f"기준정보가 남아있어 삭제할 수 없습니다. 항목 수: {item_count}")
    db.delete(tab)
    db.commit()
    return Response(status_code=204)


@app.post("/api/v1/custom-reference-tabs/{tab_id}/move", response_model=schemas.CustomReferenceTabRead, tags=["Reference Data"])
def move_custom_reference_tab(tab_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    row = crud.move_reference_order(db, models.CustomReferenceTab, tab_id, direction)
    row.item_count = db.query(func.count(models.CustomReferenceItem.id)).filter(models.CustomReferenceItem.tab_id == tab_id).scalar() or 0
    return row


@app.post("/api/v1/custom-reference-tabs/reorder", status_code=204, tags=["Reference Data"])
def reorder_custom_reference_tabs(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.CustomReferenceTab, payload.ids)
    return Response(status_code=204)


@app.post(
    "/api/v1/custom-reference-tabs/{tab_id}/items",
    response_model=schemas.CustomReferenceItemRead,
    tags=["Reference Data"],
)
def create_custom_reference_item(tab_id: int, payload: schemas.CustomReferenceItemCreate, db: Session = Depends(get_db)):
    return crud.create_custom_reference_item(db, tab_id, payload)


@app.get(
    "/api/v1/custom-reference-tabs/{tab_id}/items",
    response_model=list[schemas.CustomReferenceItemRead],
    tags=["Reference Data"],
)
def list_custom_reference_items(tab_id: int, db: Session = Depends(get_db)):
    return crud.list_custom_reference_items(db, tab_id)


@app.patch(
    "/api/v1/custom-reference-tabs/{tab_id}/items/{item_id}",
    response_model=schemas.CustomReferenceItemRead,
    tags=["Reference Data"],
)
def update_custom_reference_item_name(
    tab_id: int,
    item_id: int,
    payload: schemas.ReferenceNameUpdate,
    db: Session = Depends(get_db),
):
    return crud.update_custom_reference_item_name(db, tab_id, item_id, payload.name)


@app.delete("/api/v1/custom-reference-tabs/{tab_id}/items/{item_id}", status_code=204, tags=["Reference Data"])
def delete_custom_reference_item(tab_id: int, item_id: int, db: Session = Depends(get_db)):
    crud.delete_custom_reference_item(db, tab_id, item_id)
    return Response(status_code=204)


@app.post(
    "/api/v1/custom-reference-tabs/{tab_id}/items/{item_id}/move",
    response_model=schemas.CustomReferenceItemRead,
    tags=["Reference Data"],
)
def move_custom_reference_item(
    tab_id: int,
    item_id: int,
    direction: str = Query(pattern="^(up|down)$"),
    db: Session = Depends(get_db),
):
    return crud.move_custom_reference_item(db, tab_id, item_id, direction)


@app.post("/api/v1/custom-reference-tabs/{tab_id}/items/reorder", status_code=204, tags=["Reference Data"])
def reorder_custom_reference_items(tab_id: int, payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_custom_reference_items(db, tab_id, payload.ids)
    return Response(status_code=204)


@app.get("/api/v1/asset-field-definitions", response_model=list[schemas.AssetFieldDefinitionRead], tags=["Reference Data"])
def list_asset_field_definitions(include_inactive: bool = True, db: Session = Depends(get_db)):
    return crud.list_asset_field_definitions(db, include_inactive=include_inactive)


@app.post("/api/v1/asset-field-definitions", response_model=schemas.AssetFieldDefinitionRead, tags=["Reference Data"])
def create_asset_field_definition(payload: schemas.AssetFieldDefinitionCreate, db: Session = Depends(get_db)):
    return crud.create_asset_field_definition(db, payload)


@app.patch("/api/v1/asset-field-definitions/{field_definition_id}", response_model=schemas.AssetFieldDefinitionRead, tags=["Reference Data"])
def update_asset_field_definition(
    field_definition_id: int,
    payload: schemas.AssetFieldDefinitionUpdate,
    db: Session = Depends(get_db),
):
    return crud.update_asset_field_definition(db, field_definition_id, payload)


@app.post("/api/v1/asset-field-definitions/reorder", status_code=204, tags=["Reference Data"])
def reorder_asset_field_definitions(payload: schemas.AssetFieldDefinitionReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.AssetFieldDefinition, payload.ids)
    return Response(status_code=204)


@app.get("/api/v1/assets/field-layout", response_model=list[schemas.AssetFieldDefinitionRead], tags=["Assets"])
def get_asset_field_layout(db: Session = Depends(get_db)):
    return crud.list_asset_field_definitions(db, include_inactive=False)


@app.get("/api/v1/assets/create-context", response_model=schemas.AssetCreateContextRead, tags=["Assets"])
def get_asset_create_context(db: Session = Depends(get_db)):
    return {
        "field_layout": crud.list_asset_field_definitions(db, include_inactive=False),
        "reference_catalog": _build_reference_catalog_payload(db),
    }


@app.post("/api/v1/asset-types", response_model=schemas.AssetTypeRead, tags=["Reference Data"])
def create_asset_type(payload: schemas.AssetTypeCreate, db: Session = Depends(get_db)):
    return crud.create_asset_type_ref(db, payload)


@app.get("/api/v1/asset-types", response_model=list[schemas.AssetTypeRead], tags=["Reference Data"])
def list_asset_types(db: Session = Depends(get_db)):
    return crud.list_asset_type_refs(db)


@app.patch("/api/v1/asset-types/{asset_type_id}", response_model=schemas.AssetTypeRead, tags=["Reference Data"])
def update_asset_type_name(asset_type_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    return crud.update_asset_type_name(db, asset_type_id, payload.name)


@app.post("/api/v1/asset-types/{asset_type_id}/move", response_model=schemas.AssetTypeRead, tags=["Reference Data"])
def move_asset_type(asset_type_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.AssetTypeRef, asset_type_id, direction)


@app.delete("/api/v1/asset-types/{asset_type_id}", status_code=204, tags=["Reference Data"])
def delete_asset_type(asset_type_id: int, db: Session = Depends(get_db)):
    crud.delete_asset_type_if_unused(db, asset_type_id)
    return Response(status_code=204)


@app.post("/api/v1/asset-types/reorder", status_code=204, tags=["Reference Data"])
def reorder_asset_types(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.AssetTypeRef, payload.ids)
    return Response(status_code=204)


@app.post("/api/v1/asset-statuses", response_model=schemas.AssetStatusRead, tags=["Reference Data"])
def create_asset_status(payload: schemas.AssetStatusCreate, db: Session = Depends(get_db)):
    return crud.create_asset_status_ref(db, payload)


@app.get("/api/v1/asset-statuses", response_model=list[schemas.AssetStatusRead], tags=["Reference Data"])
def list_asset_statuses(db: Session = Depends(get_db)):
    return crud.list_asset_status_refs(db)


@app.patch("/api/v1/asset-statuses/{asset_status_id}", response_model=schemas.AssetStatusRead, tags=["Reference Data"])
def update_asset_status(asset_status_id: int, payload: schemas.AssetStatusUpdate, db: Session = Depends(get_db)):
    return crud.update_asset_status_ref(db, asset_status_id, payload)


@app.post("/api/v1/asset-statuses/{asset_status_id}/move", response_model=schemas.AssetStatusRead, tags=["Reference Data"])
def move_asset_status(asset_status_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.AssetStatusRef, asset_status_id, direction)


@app.delete("/api/v1/asset-statuses/{asset_status_id}", status_code=204, tags=["Reference Data"])
def delete_asset_status(asset_status_id: int, db: Session = Depends(get_db)):
    crud.delete_asset_status_if_unused(db, asset_status_id)
    return Response(status_code=204)


@app.post("/api/v1/asset-statuses/reorder", status_code=204, tags=["Reference Data"])
def reorder_asset_statuses(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.AssetStatusRef, payload.ids)
    return Response(status_code=204)


@app.post("/api/v1/renewal-cycles", response_model=schemas.RenewalCycleRead, tags=["Reference Data"])
def create_renewal_cycle(payload: schemas.RenewalCycleCreate, db: Session = Depends(get_db)):
    return crud.create_renewal_cycle_ref(db, payload)


@app.get("/api/v1/renewal-cycles", response_model=list[schemas.RenewalCycleRead], tags=["Reference Data"])
def list_renewal_cycles(db: Session = Depends(get_db)):
    return crud.list_renewal_cycle_refs(db)


@app.patch("/api/v1/renewal-cycles/{renewal_cycle_id}", response_model=schemas.RenewalCycleRead, tags=["Reference Data"])
def update_renewal_cycle_name(renewal_cycle_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    return crud.update_renewal_cycle_name(db, renewal_cycle_id, payload.name)


@app.post("/api/v1/renewal-cycles/{renewal_cycle_id}/move", response_model=schemas.RenewalCycleRead, tags=["Reference Data"])
def move_renewal_cycle(renewal_cycle_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.RenewalCycleRef, renewal_cycle_id, direction)


@app.delete("/api/v1/renewal-cycles/{renewal_cycle_id}", status_code=204, tags=["Reference Data"])
def delete_renewal_cycle(renewal_cycle_id: int, db: Session = Depends(get_db)):
    crud.delete_renewal_cycle_if_unused(db, renewal_cycle_id)
    return Response(status_code=204)


@app.post("/api/v1/renewal-cycles/reorder", status_code=204, tags=["Reference Data"])
def reorder_renewal_cycles(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.RenewalCycleRef, payload.ids)
    return Response(status_code=204)


@app.post("/api/v1/license-statuses", response_model=schemas.LicenseStatusRead, tags=["Reference Data"])
def create_license_status(payload: schemas.LicenseStatusCreate, db: Session = Depends(get_db)):
    return crud.create_license_status_ref(db, payload)


@app.get("/api/v1/license-statuses", response_model=list[schemas.LicenseStatusRead], tags=["Reference Data"])
def list_license_statuses(db: Session = Depends(get_db)):
    return crud.list_license_status_refs(db)


@app.patch("/api/v1/license-statuses/{license_status_id}", response_model=schemas.LicenseStatusRead, tags=["Reference Data"])
def update_license_status_name(license_status_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    return crud.update_license_status_name(db, license_status_id, payload.name)


@app.patch("/api/v1/license-statuses/{license_status_id}/style", response_model=schemas.LicenseStatusRead, tags=["Reference Data"])
def update_license_status_style(
    license_status_id: int,
    payload: schemas.LicenseStatusStyleUpdate,
    db: Session = Depends(get_db),
):
    return crud.update_license_status_style(db, license_status_id, payload.badge_tone)


@app.post("/api/v1/license-statuses/{license_status_id}/move", response_model=schemas.LicenseStatusRead, tags=["Reference Data"])
def move_license_status(license_status_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.LicenseStatusRef, license_status_id, direction)


@app.delete("/api/v1/license-statuses/{license_status_id}", status_code=204, tags=["Reference Data"])
def delete_license_status(license_status_id: int, db: Session = Depends(get_db)):
    crud.delete_license_status_if_unused(db, license_status_id)
    return Response(status_code=204)


@app.post("/api/v1/license-statuses/reorder", status_code=204, tags=["Reference Data"])
def reorder_license_statuses(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.LicenseStatusRef, payload.ids)
    return Response(status_code=204)


def _seed_reference_rows(db: Session, model_cls, names: list[str]) -> int:
    existing_names = {row[0] for row in db.query(model_cls.name).all()}
    next_order = (db.query(func.max(model_cls.sort_order)).scalar() or 0) + 1
    created = 0
    for name in names:
        if name in existing_names:
            continue
        db.add(model_cls(name=name, sort_order=next_order))
        next_order += 1
        created += 1
    return created


@app.post("/api/v1/references/seed-from-sample", response_model=schemas.SampleReferenceSeedResult, tags=["Reference Data"])
def seed_references_from_sample(db: Session = Depends(get_db)):
    before = {
        "created_categories": db.query(func.count(models.Category.id)).scalar() or 0,
        "created_vendors": db.query(func.count(models.Vendor.id)).scalar() or 0,
        "created_locations": db.query(func.count(models.Location.id)).scalar() or 0,
        "created_work_groups": db.query(func.count(models.WorkGroup.id)).scalar() or 0,
        "created_stock_types": db.query(func.count(models.StockType.id)).scalar() or 0,
        "created_asset_types": db.query(func.count(models.AssetTypeRef.id)).scalar() or 0,
        "created_asset_statuses": db.query(func.count(models.AssetStatusRef.id)).scalar() or 0,
        "created_license_statuses": db.query(func.count(models.LicenseStatusRef.id)).scalar() or 0,
        "created_renewal_cycles": db.query(func.count(models.RenewalCycleRef.id)).scalar() or 0,
    }
    ensure_default_references()
    db.expire_all()
    after = {
        "created_categories": db.query(func.count(models.Category.id)).scalar() or 0,
        "created_vendors": db.query(func.count(models.Vendor.id)).scalar() or 0,
        "created_locations": db.query(func.count(models.Location.id)).scalar() or 0,
        "created_work_groups": db.query(func.count(models.WorkGroup.id)).scalar() or 0,
        "created_stock_types": db.query(func.count(models.StockType.id)).scalar() or 0,
        "created_asset_types": db.query(func.count(models.AssetTypeRef.id)).scalar() or 0,
        "created_asset_statuses": db.query(func.count(models.AssetStatusRef.id)).scalar() or 0,
        "created_license_statuses": db.query(func.count(models.LicenseStatusRef.id)).scalar() or 0,
        "created_renewal_cycles": db.query(func.count(models.RenewalCycleRef.id)).scalar() or 0,
    }
    return schemas.SampleReferenceSeedResult(
        **{key: max(0, after[key] - before[key]) for key in before},
    )


def _build_reference_catalog_payload(db: Session) -> dict[str, object]:
    return {
        "labels": _get_reference_tab_labels(db),
        "tab_order": _get_reference_tab_order(db),
        "group_order": _get_reference_group_order(db),
        "categories": crud.list_categories(db),
        "vendors": crud.list_vendors(db),
        "locations": crud.list_locations(db),
        "work_groups": crud.list_work_groups(db),
        "stock_types": crud.list_stock_types(db),
        "asset_types": crud.list_asset_type_refs(db),
        "asset_statuses": crud.list_asset_status_refs(db),
        "license_statuses": crud.list_license_status_refs(db),
        "renewal_cycles": crud.list_renewal_cycle_refs(db),
        "custom_tabs": crud.list_custom_reference_tab_bundles(db),
    }


@app.get("/api/v1/reference-catalog", response_model=schemas.ReferenceCatalogRead, tags=["Reference Data"])
def get_reference_catalog(db: Session = Depends(get_db)):
    return _build_reference_catalog_payload(db)


@app.get("/api/v1/reference-tabs/labels", response_model=schemas.ReferenceTabLabelsRead, tags=["Reference Data"])
def get_reference_tab_labels(db: Session = Depends(get_db)):
    return {"labels": _get_reference_tab_labels(db)}


@app.patch("/api/v1/reference-tabs/labels/{tab_key}", response_model=schemas.ReferenceTabLabelsRead, tags=["Reference Data"])
def update_reference_tab_label(tab_key: str, payload: schemas.ReferenceTabLabelUpdate, db: Session = Depends(get_db)):
    if tab_key not in REFERENCE_TAB_DEFAULT_LABELS:
        raise HTTPException(status_code=404, detail="지원하지 않는 탭 키입니다.")
    normalized = payload.label.strip()
    if not normalized:
        raise HTTPException(status_code=400, detail="탭 이름은 비워둘 수 없습니다.")
    setting_key = _reference_tab_setting_key(tab_key)
    row = db.query(models.AppSetting).filter(models.AppSetting.setting_key == setting_key).first()
    if row:
        row.setting_value = normalized
    else:
        db.add(models.AppSetting(setting_key=setting_key, setting_value=normalized))
    db.commit()
    return {"labels": _get_reference_tab_labels(db)}


@app.delete("/api/v1/reference-tabs/labels/{tab_key}", response_model=schemas.ReferenceTabLabelsRead, tags=["Reference Data"])
def reset_reference_tab_label(tab_key: str, db: Session = Depends(get_db)):
    if tab_key not in REFERENCE_TAB_DEFAULT_LABELS:
        raise HTTPException(status_code=404, detail="지원하지 않는 탭 키입니다.")
    setting_key = _reference_tab_setting_key(tab_key)
    db.query(models.AppSetting).filter(models.AppSetting.setting_key == setting_key).delete(synchronize_session=False)
    db.commit()
    return {"labels": _get_reference_tab_labels(db)}


@app.get("/api/v1/reference-tabs/order", response_model=schemas.ReferenceTabOrderRead, tags=["Reference Data"])
def get_reference_tab_order(db: Session = Depends(get_db)):
    return {"order": _get_reference_tab_order(db)}


@app.patch("/api/v1/reference-tabs/order", response_model=schemas.ReferenceTabOrderRead, tags=["Reference Data"])
def update_reference_tab_order(payload: schemas.ReferenceTabOrderUpdate, db: Session = Depends(get_db)):
    hidden = set(_get_hidden_reference_tab_keys(db))
    visible_keys = [key for key in REFERENCE_TAB_DEFAULT_LABELS.keys() if key not in hidden]
    incoming = [str(item) for item in payload.order]
    filtered = [item for item in incoming if item in visible_keys]
    for key in visible_keys:
        if key not in filtered:
            filtered.append(key)
    row = db.query(models.AppSetting).filter(models.AppSetting.setting_key == REFERENCE_TAB_ORDER_SETTING_KEY).first()
    encoded = json.dumps(filtered, ensure_ascii=False)
    if row:
        row.setting_value = encoded
    else:
        db.add(models.AppSetting(setting_key=REFERENCE_TAB_ORDER_SETTING_KEY, setting_value=encoded))
    db.commit()
    return {"order": filtered}


@app.get("/api/v1/reference-groups/order", response_model=schemas.ReferenceGroupOrderRead, tags=["Reference Data"])
def get_reference_group_order(db: Session = Depends(get_db)):
    return {"order": _get_reference_group_order(db)}


@app.get("/api/v1/reference-groups", response_model=list[schemas.ReferenceGroupRead], tags=["Reference Data"])
def list_reference_groups(db: Session = Depends(get_db)):
    return _build_reference_group_rows(db)


@app.patch("/api/v1/reference-groups/order", response_model=schemas.ReferenceGroupOrderRead, tags=["Reference Data"])
def update_reference_group_order(payload: schemas.ReferenceGroupOrderUpdate, db: Session = Depends(get_db)):
    incoming = [str(item) for item in payload.order]
    return {"order": _persist_reference_group_order(db, incoming)}


@app.delete("/api/v1/reference-tabs/{tab_key}", response_model=schemas.ReferenceTabOrderRead, tags=["Reference Data"])
def delete_reference_tab(tab_key: str, db: Session = Depends(get_db)):
    if tab_key not in REFERENCE_TAB_DEFAULT_LABELS:
        raise HTTPException(status_code=404, detail="지원하지 않는 탭 키입니다.")
    counts = _default_reference_tab_counts(db)
    count = int(counts.get(tab_key, 0))
    if count > 0:
        raise HTTPException(status_code=400, detail=f"기준정보가 없어야 삭제할 수 있습니다. 항목 수: {count}")

    hidden_row = db.query(models.AppSetting).filter(models.AppSetting.setting_key == REFERENCE_TAB_HIDDEN_SETTING_KEY).first()
    hidden = _get_hidden_reference_tab_keys(db)
    if tab_key not in hidden:
        hidden.append(tab_key)
    encoded = json.dumps(hidden, ensure_ascii=False)
    if hidden_row:
        hidden_row.setting_value = encoded
    else:
        db.add(models.AppSetting(setting_key=REFERENCE_TAB_HIDDEN_SETTING_KEY, setting_value=encoded))
    db.commit()
    return {"order": _get_reference_tab_order(db)}


@app.post("/api/v1/reference-tabs/{tab_key}/restore", response_model=schemas.ReferenceTabOrderRead, tags=["Reference Data"])
def restore_reference_tab(tab_key: str, db: Session = Depends(get_db)):
    if tab_key not in REFERENCE_TAB_DEFAULT_LABELS:
        raise HTTPException(status_code=404, detail="지원하지 않는 탭 키입니다.")
    hidden_row = db.query(models.AppSetting).filter(models.AppSetting.setting_key == REFERENCE_TAB_HIDDEN_SETTING_KEY).first()
    hidden = [key for key in _get_hidden_reference_tab_keys(db) if key != tab_key]
    encoded = json.dumps(hidden, ensure_ascii=False)
    if hidden_row:
        hidden_row.setting_value = encoded
    else:
        db.add(models.AppSetting(setting_key=REFERENCE_TAB_HIDDEN_SETTING_KEY, setting_value=encoded))
    db.commit()
    return {"order": _get_reference_tab_order(db)}


@app.post("/api/v1/assets", response_model=schemas.AssetRead, tags=["Assets"])
def create_asset(payload: schemas.AssetCreate, db: Session = Depends(get_db)):
    return crud.create_asset(db, payload)


@app.get("/api/v1/assets", response_model=list[schemas.AssetRead], tags=["Assets"])
def list_assets(
    response: Response,
    q: str | None = None,
    asset_type: str | None = None,
    status: str | None = None,
    category_id: int | None = None,
    vendor_id: int | None = None,
    location_id: int | None = None,
    work_group_id: int | None = None,
    stock_type_id: int | None = None,
    note_filter: list[str] = Query(default=[]),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    sort_by: str = Query(default="id", pattern=ASSET_SORT_QUERY_PATTERN),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
):
    response.headers["X-API-Notice"] = "Use /api/v1/assets/page for paginated queries."
    parsed_note_filters: list[tuple[str, str]] = []
    for raw in note_filter:
        line = str(raw or "").strip()
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if key and value:
            parsed_note_filters.append((key, value))
    return crud.list_assets(
        db,
        status=status,
        category_id=category_id,
        vendor_id=vendor_id,
        location_id=location_id,
        work_group_id=work_group_id,
        stock_type_id=stock_type_id,
        asset_type=asset_type,
        query_text=q,
        sort_by=sort_by,
        sort_order=sort_order,
        note_filters=parsed_note_filters,
        limit=limit,
        offset=offset,
    )


@app.get("/api/v1/assets/page", response_model=schemas.AssetListPage, tags=["Assets"])
def list_assets_page(
    q: str | None = None,
    asset_type: str | None = None,
    status: str | None = None,
    category_id: int | None = None,
    vendor_id: int | None = None,
    location_id: int | None = None,
    work_group_id: int | None = None,
    stock_type_id: int | None = None,
    note_filter: list[str] = Query(default=[]),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=10, le=200),
    sort_by: str = Query(default="id", pattern=ASSET_SORT_QUERY_PATTERN),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
):
    parsed_note_filters: list[tuple[str, str]] = []
    for raw in note_filter:
        line = str(raw or "").strip()
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if key and value:
            parsed_note_filters.append((key, value))
    total, items = crud.list_assets_paginated(
        db,
        status=status,
        category_id=category_id,
        vendor_id=vendor_id,
        location_id=location_id,
        work_group_id=work_group_id,
        stock_type_id=stock_type_id,
        asset_type=asset_type,
        query_text=q,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
        note_filters=parsed_note_filters,
    )
    return schemas.AssetListPage(total=total, page=page, page_size=page_size, items=items)


@app.get("/api/v1/assets/excel-template", tags=["Assets"])
def download_asset_excel_template(db: Session = Depends(get_db)):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "현재_S2B(수정)"
    headers = [
        "고정자산번호",
        "관리번호",
        "번호",
        "인터넷접점\n대상여부",
        "자산소유",
        "자산분류",
        "자산유형",
        "자산명",
        "모델명",
        "HOSTNAME",
        "업무그룹",
        "운영IP",
        "기타IP",
        "수량",
        "수량기준",
        "공제회담당",
        "유지관리담당",
        "임차",
        "자산소유권",
        "도입일\n(무상시작)",
        "유상 시작일",
        "유상 종료",
        "유지보수상태",
        "자산상태",
        "위치",
        "상세위치",
        "RACK",
        "제작사",
        "도입사업명",
        "도입금액",
        "모/자 구분",
        "EOS예정일",
        "OS",
        "SW Version",
        "시리얼",
        "CPU Model",
        "CPU코어",
        "메모리\n(최대)",
        "메모리\n(사용)",
        "메모리\n(최대뱅크)",
        "메모리\n(사용뱅크)",
        "디스크\n(최대)",
        "디스크\n(사용)",
        "NIC1IP",
        "VIP1",
        "MACHINE\nTYPE",
        "비고",
        "담당엔지니어",
        "유지관리업체",
        "사용용도",
    ]
    sheet.append(headers)
    def ordered_names(model_cls) -> list[str]:
        return [
            row[0]
            for row in db.query(model_cls.name).order_by(model_cls.sort_order.asc(), model_cls.id.asc()).all()
            if str(row[0] or "").strip()
        ]

    def custom_reference_item_names(*aliases: str) -> list[str]:
        normalized_aliases = {"".join(str(alias or "").split()).lower() for alias in aliases if str(alias or "").strip()}
        for tab in db.query(models.CustomReferenceTab).order_by(models.CustomReferenceTab.sort_order.asc(), models.CustomReferenceTab.id.asc()).all():
            tab_key = "".join(str(tab.name or "").split()).lower()
            if tab_key not in normalized_aliases:
                continue
            return [
                row[0]
                for row in db.query(models.CustomReferenceItem.name)
                .filter(models.CustomReferenceItem.tab_id == tab.id)
                .order_by(models.CustomReferenceItem.sort_order.asc(), models.CustomReferenceItem.id.asc())
                .all()
                if str(row[0] or "").strip()
            ]
        return []

    def cycle_value(values: list[str], index: int) -> str:
        if not values:
            return ""
        return values[(index - 1) % len(values)]

    categories = ordered_names(models.Category)
    asset_types = ordered_names(models.AssetTypeRef)
    stock_types = ordered_names(models.StockType)
    renewal_cycles = ordered_names(models.RenewalCycleRef)
    statuses = ordered_names(models.AssetStatusRef)
    locations = ordered_names(models.Location)
    work_groups = ordered_names(models.WorkGroup)
    asset_ownerships = custom_reference_item_names("자산소유")
    ownership_refs = custom_reference_item_names("자산소유권", "소유권", "벤더")

    for i in range(1, 21):
        sheet.append(
            [
                f"400-0300-0310-{i:05d}",
                f"ASSET-{i:05d}",
                str(i),
                "N",
                cycle_value(asset_ownerships, i),
                cycle_value(categories, i),
                cycle_value(asset_types, i),
                f"샘플 자산 {i}",
                f"MODEL-{i:03d}",
                f"HOST-{i:03d}",
                cycle_value(work_groups, i),
                f"10.0.0.{i}",
                "",
                "1",
                cycle_value(stock_types, i),
                "",
                "",
                cycle_value(renewal_cycles, i),
                cycle_value(ownership_refs, i),
                "2020-01-01",
                "",
                "",
                "유상",
                cycle_value(statuses, i),
                cycle_value(locations, i),
                "",
                "",
                "",
                "",
                "0",
                "",
                "",
                "",
                "",
                f"SERIAL-{i:05d}",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
            ]
        )

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="asset-import-template.xlsx"'},
    )


@app.post("/api/v1/assets/import-excel", response_model=schemas.AssetExcelImportResult, tags=["Assets"])
async def import_assets_excel(
    file: UploadFile = File(...),
    replace_existing: bool = Form(False),
    sheet_name: str | None = Form(None),
    preview_token: str = Form(...),
    db: Session = Depends(get_db),
    current_user: models.AppUser = Depends(get_current_user),
):
    payload = await file.read()
    _validate_upload_payload(payload)
    verified = _verify_asset_import_preview_token(preview_token)
    if not verified:
        raise HTTPException(status_code=400, detail="사전검증이 필요합니다. 먼저 사전검증을 수행해주세요.")
    file_sha256 = hashlib.sha256(payload).hexdigest()
    normalized_sheet = (sheet_name or "").strip() or None
    if file_sha256 != str(verified.get("file_sha256") or ""):
        raise HTTPException(status_code=400, detail="사전검증 이후 파일이 변경되었습니다. 다시 사전검증을 수행해주세요.")
    if bool(replace_existing) != bool(verified.get("replace_existing")):
        raise HTTPException(status_code=400, detail="사전검증 이후 업로드 옵션이 변경되었습니다. 다시 사전검증을 수행해주세요.")
    if normalized_sheet != (verified.get("sheet_name") or None):
        raise HTTPException(status_code=400, detail="사전검증 이후 시트 선택이 변경되었습니다. 다시 사전검증을 수행해주세요.")
    if str(verified.get("username") or "").strip() != current_user.username:
        raise HTTPException(status_code=400, detail="사전검증을 수행한 사용자와 현재 사용자가 다릅니다. 다시 사전검증을 수행해주세요.")
    return crud.import_assets_from_excel(db, payload, replace_existing=replace_existing, sheet_name=normalized_sheet)


@app.post("/api/v1/assets/import-excel/preview", response_model=schemas.AssetExcelPreviewResult, tags=["Assets"])
async def preview_assets_excel(
    file: UploadFile = File(...),
    replace_existing: bool = Form(False),
    sheet_name: str | None = Form(None),
    db: Session = Depends(get_db),
    current_user: models.AppUser = Depends(get_current_user),
):
    payload = await file.read()
    _validate_upload_payload(payload)
    normalized_sheet = (sheet_name or "").strip() or None
    result = crud.import_assets_from_excel(db, payload, replace_existing=replace_existing, dry_run=True, sheet_name=normalized_sheet)
    token = _create_asset_import_preview_token(
        payload,
        replace_existing=replace_existing,
        sheet_name=normalized_sheet,
        username=current_user.username,
    )
    return schemas.AssetExcelPreviewResult(**result.model_dump(), preview_token=token, sheet_name=normalized_sheet)


@app.post("/api/v1/assets/import-excel/sheets", response_model=schemas.AssetExcelSheetListRead, tags=["Assets"])
async def list_asset_excel_sheets(file: UploadFile = File(...)):
    payload = await file.read()
    _validate_upload_payload(payload)
    try:
        workbook = load_workbook(filename=BytesIO(payload), data_only=True, read_only=True)
    except (BadZipFile, OSError, ValueError):
        raise HTTPException(status_code=400, detail="엑셀 파일을 읽을 수 없습니다.") from None
    return schemas.AssetExcelSheetListRead(sheet_names=list(workbook.sheetnames), default_sheet=workbook.active.title if workbook.active else None)


@app.get("/api/v1/licenses/excel-template", tags=["Licenses"])
def download_license_excel_template(db: Session = Depends(get_db)):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "licenses"
    headers = [
        "소프트웨어명",
        "라이선스 키",
        "총 라이선스 수량",
        "사용 라이선스 수량",
        "벤더명",
        "구입일",
        "구매금액",
        "계약시작일",
        "계약종료일",
        "갱신일",
        "상태",
        "메모",
    ]
    sheet.append(headers)
    vendors = [
        row[0]
        for row in db.query(models.Vendor.name).order_by(models.Vendor.sort_order.asc(), models.Vendor.id.asc()).all()
        if str(row[0] or "").strip()
    ] or [""]
    softwares = ["M365 E3", "Adobe Creative Cloud", "Atlassian Jira Premium", "Zoom Business", "Google Workspace"]
    status_rows = (
        db.query(models.LicenseStatusRef.name)
        .order_by(models.LicenseStatusRef.sort_order.asc(), models.LicenseStatusRef.id.asc())
        .all()
    )
    status_codes = [row[0] for row in status_rows if str(row[0] or "").strip()] or [""]
    start_date = date(2025, 1, 1)
    for i in range(1, 81):
        software_name = softwares[(i - 1) % len(softwares)]
        vendor = vendors[(i - 1) % len(vendors)]
        total = 50 + ((i * 7) % 120)
        used = max(0, total - ((i * 3) % 24))
        purchase_date = start_date + timedelta(days=i * 5)
        contract_start = purchase_date
        contract_end = purchase_date + timedelta(days=365)
        renewal = contract_end
        status = status_codes[(i - 1) % len(status_codes)]
        sheet.append(
            [
                f"{software_name} #{i}",
                f"LIC-{i:05d}-KR",
                total,
                used,
                vendor,
                purchase_date.isoformat(),
                1000000 + (i * 95000),
                contract_start.isoformat(),
                contract_end.isoformat(),
                renewal.isoformat(),
                status,
                f"라이선스 샘플 {i}",
            ]
        )

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="license-import-template.xlsx"'},
    )


@app.post("/api/v1/licenses/import-excel", response_model=schemas.LicenseExcelImportResult, tags=["Licenses"])
async def import_licenses_excel(file: UploadFile = File(...), db: Session = Depends(get_db)):
    payload = await file.read()
    _validate_upload_payload(payload)
    return crud.import_licenses_from_excel(db, payload)


@app.get("/api/v1/licenses/export-excel", tags=["Licenses"])
def export_licenses_excel(
    q: str | None = None,
    status: str | None = None,
    sort_by: str = Query(
        default="id",
        pattern="^(id|software_name|vendor_name|seats_total|seats_used|purchase_date|contract_end_date|renewal_date|status)$",
    ),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
):
    licenses = crud.list_licenses(db, query_text=q, status=status, sort_by=sort_by, sort_order=sort_order)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "licenses"
    headers = [
        "ID",
        "소프트웨어명",
        "라이선스 키",
        "총 라이선스 수량",
        "사용 라이선스 수량",
        "벤더명",
        "구입일",
        "구매금액",
        "계약시작일",
        "계약종료일",
        "갱신일",
        "상태",
        "메모",
    ]
    sheet.append(headers)
    status_label = {
        row.name: (row.description or row.name)
        for row in db.query(models.LicenseStatusRef)
        .order_by(models.LicenseStatusRef.sort_order.asc(), models.LicenseStatusRef.id.asc())
        .all()
    }
    status_label.setdefault("active", "사용중")
    status_label.setdefault("expired", "만료")
    for l in licenses:
        code = l.status.value if hasattr(l.status, "value") else str(l.status)
        sheet.append(
            [
                l.id,
                l.software_name,
                l.license_key,
                l.seats_total,
                l.seats_used,
                l.vendor_name,
                l.purchase_date.isoformat() if l.purchase_date else None,
                l.purchase_cost,
                l.contract_start_date.isoformat() if l.contract_start_date else None,
                l.contract_end_date.isoformat() if l.contract_end_date else None,
                l.renewal_date.isoformat() if l.renewal_date else None,
                status_label.get(code, code),
                l.notes,
            ]
        )
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="licenses-export.xlsx"'},
    )


@app.get("/api/v1/assets/export-excel", tags=["Assets"])
def export_assets_excel(
    q: str | None = None,
    asset_type: str | None = None,
    status: str | None = None,
    category_id: int | None = None,
    vendor_id: int | None = None,
    location_id: int | None = None,
    work_group_id: int | None = None,
    stock_type_id: int | None = None,
    note_filter: list[str] = Query(default=[]),
    sort_by: str = Query(default="id", pattern=ASSET_SORT_QUERY_PATTERN),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
):
    parsed_note_filters: list[tuple[str, str]] = []
    for raw in note_filter:
        line = str(raw or "").strip()
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if key and value:
            parsed_note_filters.append((key, value))
    assets = crud.list_assets(
        db,
        status=status,
        category_id=category_id,
        vendor_id=vendor_id,
        location_id=location_id,
        work_group_id=work_group_id,
        stock_type_id=stock_type_id,
        asset_type=asset_type,
        query_text=q,
        sort_by=sort_by,
        sort_order=sort_order,
        note_filters=parsed_note_filters,
    )

    def parse_structured_notes(asset: models.Asset) -> tuple[dict[str, str], list[str]]:
        note_map = dict(asset.asset_meta or {}) if isinstance(asset.asset_meta, dict) else {}
        notes = asset.notes
        raw = (notes or "").strip()
        free_parts: list[str] = []
        if not raw:
            return note_map, free_parts
        for chunk in raw.split(" | "):
            line = chunk.strip()
            if not line:
                continue
            if ":" not in line:
                free_parts.append(line)
                continue
            key, value = line.split(":", 1)
            key = key.strip()
            value = value.strip()
            if not key or not value:
                free_parts.append(line)
                continue
            if key not in note_map:
                note_map[key] = value
        return note_map, free_parts

    def pick_note_value(note_map: dict[str, str], *keys: str) -> str | None:
        for key in keys:
            value = note_map.get(key)
            if value:
                return value
        return None

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "현재_S2B(수정)"
    template_headers = [
        "고정자산번호",
        "관리번호",
        "번호",
        "인터넷접점\n대상여부",
        "자산소유",
        "자산분류",
        "자산유형",
        "자산명",
        "모델명",
        "HOSTNAME",
        "업무그룹",
        "운영IP",
        "기타IP",
        "수량",
        "수량기준",
        "공제회담당",
        "유지관리담당",
        "임차",
        "자산소유권",
        "도입일\n(무상시작)",
        "유상 시작일",
        "유상 종료",
        "유지보수상태",
        "자산상태",
        "위치",
        "상세위치",
        "RACK",
        "제작사",
        "도입사업명",
        "도입금액",
        "모/자 구분",
        "EOS예정일",
        "OS",
        "SW Version",
        "시리얼",
        "CPU Model",
        "CPU코어",
        "메모리\n(최대)",
        "메모리\n(사용)",
        "메모리\n(최대뱅크)",
        "메모리\n(사용뱅크)",
        "디스크\n(최대)",
        "디스크\n(사용)",
        "NIC1IP",
        "VIP1",
        "MACHINE\nTYPE",
        "비고",
        "담당엔지니어",
        "유지관리업체",
        "사용용도",
    ]
    extra_headers = ["ID", "카테고리ID", "위치ID", "업무그룹ID", "수량기준ID", "원본메모", "등록일시"]
    sheet.append([*template_headers, *extra_headers])
    for a in assets:
        note_map, free_parts = parse_structured_notes(a)
        row = [
            pick_note_value(note_map, "고정자산번호"),
            a.asset_tag,
            pick_note_value(note_map, "번호"),
            pick_note_value(note_map, "인터넷접점대상여부", "인터넷접점 대상여부"),
            pick_note_value(note_map, "자산소유"),
            pick_note_value(note_map, "자산분류") or (a.category.name if getattr(a, "category", None) else None),
            a.asset_type,
            a.name,
            a.model_number,
            pick_note_value(note_map, "HOSTNAME"),
            a.work_group.name if getattr(a, "work_group", None) else None,
            pick_note_value(note_map, "운영IP"),
            pick_note_value(note_map, "기타IP"),
            pick_note_value(note_map, "수량"),
            pick_note_value(note_map, "수량기준") or (a.stock_type.name if getattr(a, "stock_type", None) else None),
            pick_note_value(note_map, "공제회담당"),
            pick_note_value(note_map, "유지관리담당"),
            pick_note_value(note_map, "임차") or a.renewal_cycle,
            pick_note_value(note_map, "자산소유권"),
            a.purchase_date.isoformat() if a.purchase_date else None,
            a.contract_start_date.isoformat() if a.contract_start_date else None,
            a.contract_end_date.isoformat() if a.contract_end_date else None,
            pick_note_value(note_map, "유지보수상태"),
            a.status.value if hasattr(a.status, "value") else str(a.status),
            a.location.name if getattr(a, "location", None) else None,
            pick_note_value(note_map, "상세위치"),
            pick_note_value(note_map, "RACK"),
            pick_note_value(note_map, "제작사"),
            pick_note_value(note_map, "도입사업명"),
            a.purchase_cost,
            pick_note_value(note_map, "모/자 구분"),
            a.warranty_expiry.isoformat() if a.warranty_expiry else None,
            pick_note_value(note_map, "OS"),
            pick_note_value(note_map, "SW Version") or a.license_plan,
            a.serial_number,
            pick_note_value(note_map, "CPU Model"),
            pick_note_value(note_map, "CPU코어"),
            pick_note_value(note_map, "메모리(최대)"),
            pick_note_value(note_map, "메모리(사용)"),
            pick_note_value(note_map, "메모리(최대뱅크)"),
            pick_note_value(note_map, "메모리(사용뱅크)"),
            pick_note_value(note_map, "디스크(최대)"),
            pick_note_value(note_map, "디스크(사용)"),
            pick_note_value(note_map, "NIC1IP"),
            pick_note_value(note_map, "VIP1"),
            pick_note_value(note_map, "MACHINE TYPE"),
            pick_note_value(note_map, "비고"),
            pick_note_value(note_map, "담당엔지니어"),
            pick_note_value(note_map, "유지관리업체"),
            pick_note_value(note_map, "사용용도"),
            a.id,
            a.category_id,
            a.location_id,
            a.work_group_id,
            a.stock_type_id,
            " | ".join(free_parts) if free_parts else a.notes,
            a.created_at.isoformat() if a.created_at else None,
        ]
        sheet.append(row)

    total_columns = len(template_headers) + len(extra_headers)
    last_row = sheet.max_row
    last_col_letter = get_column_letter(total_columns)

    header_fill = PatternFill("solid", fgColor="1F4E78")
    extra_header_fill = PatternFill("solid", fgColor="44546A")
    header_font = Font(color="FFFFFF", bold=True)
    body_font = Font(color="1F2937")
    center_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    left_alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    thin_border = Border(
        left=Side(style="thin", color="D1D5DB"),
        right=Side(style="thin", color="D1D5DB"),
        top=Side(style="thin", color="D1D5DB"),
        bottom=Side(style="thin", color="D1D5DB"),
    )

    # Header styling.
    for col_idx in range(1, total_columns + 1):
        cell = sheet.cell(row=1, column=col_idx)
        cell.fill = header_fill if col_idx <= len(template_headers) else extra_header_fill
        cell.font = header_font
        cell.alignment = center_alignment
        cell.border = thin_border
    sheet.row_dimensions[1].height = 28

    # Body styling and zebra rows.
    zebra_fill = PatternFill("solid", fgColor="F8FBFF")
    tone_fill_map = {
        "default": PatternFill("solid", fgColor="F3F4F6"),
        "info": PatternFill("solid", fgColor="E0F2FE"),
        "success": PatternFill("solid", fgColor="E8F5E9"),
        "warning": PatternFill("solid", fgColor="FFF8E1"),
        "danger": PatternFill("solid", fgColor="FFEBEE"),
    }
    status_tone_map = {
        row.name: crud._asset_status_effective_badge_tone(row)
        for row in db.query(models.AssetStatusRef).order_by(models.AssetStatusRef.sort_order.asc(), models.AssetStatusRef.id.asc()).all()
    }
    status_col_idx = template_headers.index("자산상태") + 1
    for row_idx in range(2, last_row + 1):
        is_zebra = row_idx % 2 == 0
        for col_idx in range(1, total_columns + 1):
            cell = sheet.cell(row=row_idx, column=col_idx)
            cell.font = body_font
            cell.alignment = left_alignment
            cell.border = thin_border
            if is_zebra:
                cell.fill = zebra_fill
        status_value = str(sheet.cell(row=row_idx, column=status_col_idx).value or "").strip()
        status_tone = status_tone_map.get(status_value)
        if status_tone in tone_fill_map:
            status_cell = sheet.cell(row=row_idx, column=status_col_idx)
            status_cell.fill = tone_fill_map[status_tone]
            status_cell.font = Font(color="111827", bold=True)
            status_cell.alignment = center_alignment

    # Number/date formatting.
    date_headers = {"도입일\n(무상시작)", "유상 시작일", "유상 종료", "EOS예정일"}
    money_col_idx = template_headers.index("도입금액") + 1
    date_col_indexes = [idx + 1 for idx, name in enumerate(template_headers) if name in date_headers]
    for row_idx in range(2, last_row + 1):
        sheet.cell(row=row_idx, column=money_col_idx).number_format = '#,##0'
        for col_idx in date_col_indexes:
            sheet.cell(row=row_idx, column=col_idx).number_format = "yyyy-mm-dd"

    # Auto-filter / freeze.
    sheet.auto_filter.ref = f"A1:{last_col_letter}{last_row}"
    sheet.freeze_panes = "A2"

    # Column width optimization.
    width_overrides = {
        "A": 14,  # 고정자산번호
        "B": 14,  # 관리번호
        "H": 24,  # 자산명
        "Y": 14,  # 위치
        "AZ": 16,  # 등록일시
    }
    for col_idx in range(1, total_columns + 1):
        col_letter = get_column_letter(col_idx)
        if col_letter in width_overrides:
            sheet.column_dimensions[col_letter].width = width_overrides[col_letter]
            continue
        max_len = 0
        for row_idx in range(1, min(last_row, 300) + 1):
            value = sheet.cell(row=row_idx, column=col_idx).value
            if value is None:
                continue
            max_len = max(max_len, len(str(value)))
        sheet.column_dimensions[col_letter].width = min(max(10, max_len + 2), 28)

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="assets-export.xlsx"'},
    )


@app.get("/api/v1/assets/{asset_id}", response_model=schemas.AssetRead, tags=["Assets"])
def get_asset(asset_id: int, db: Session = Depends(get_db)):
    return crud.get_asset_or_404(db, asset_id)


@app.patch("/api/v1/assets/{asset_id}", response_model=schemas.AssetRead, tags=["Assets"])
def update_asset(
    asset_id: int,
    payload: schemas.AssetUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.AppUser = Depends(get_current_user),
):
    return crud.update_asset(
        db,
        asset_id,
        payload,
        changed_by=current_user.username,
        source=request.url.path,
        request_id=_request_id(request),
    )


@app.delete("/api/v1/assets/{asset_id}", status_code=204, tags=["Assets"])
def delete_asset(asset_id: int, db: Session = Depends(get_db)):
    crud.delete_asset(db, asset_id)
    return Response(status_code=204)


@app.get("/api/v1/assets/{asset_id}/history", response_model=list[schemas.AssetHistoryRead], tags=["Assets"])
def get_asset_history(asset_id: int, db: Session = Depends(get_db)):
    return crud.list_asset_histories(db, asset_id)


@app.patch("/api/v1/assets/{asset_id}/memo", response_model=schemas.AssetRead, tags=["Assets"])
def update_asset_memo(
    asset_id: int,
    payload: schemas.AssetMemoUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.AppUser = Depends(get_current_user),
):
    return crud.update_asset_memo(
        db,
        asset_id,
        payload.notes,
        changed_by=current_user.username,
        source=request.url.path,
        request_id=_request_id(request),
    )


@app.post("/api/v1/assets/{asset_id}/assign", response_model=schemas.AssignmentRead, tags=["Assets"])
def assign_asset(
    asset_id: int,
    payload: schemas.AssignmentCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.AppUser = Depends(get_current_user),
):
    return crud.assign_asset(
        db,
        asset_id,
        payload,
        changed_by=current_user.username,
        source=request.url.path,
        request_id=_request_id(request),
    )


@app.post("/api/v1/assets/{asset_id}/checkin", response_model=schemas.AssignmentRead, tags=["Assets"])
def checkin_asset(
    asset_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.AppUser = Depends(get_current_user),
):
    return crud.checkin_asset(
        db,
        asset_id,
        changed_by=current_user.username,
        source=request.url.path,
        request_id=_request_id(request),
    )


@app.post("/api/v1/licenses", response_model=schemas.LicenseRead, tags=["Licenses"])
def create_license(
    payload: schemas.LicenseCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.AppUser = Depends(get_current_user),
):
    return crud.create_license(
        db,
        payload,
        changed_by=current_user.username,
        source=request.url.path,
        request_id=_request_id(request),
    )


@app.get("/api/v1/licenses", response_model=list[schemas.LicenseRead], tags=["Licenses"])
def list_licenses(
    q: str | None = None,
    status: str | None = None,
    sort_by: str = Query(
        default="id",
        pattern="^(id|software_name|vendor_name|seats_total|seats_used|purchase_date|contract_end_date|renewal_date|status)$",
    ),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
):
    return crud.list_licenses(db, query_text=q, status=status, sort_by=sort_by, sort_order=sort_order)


@app.get("/api/v1/licenses/{license_id}", response_model=schemas.LicenseRead, tags=["Licenses"])
def get_license(license_id: int, db: Session = Depends(get_db)):
    return crud.get_license_or_404(db, license_id)


@app.patch("/api/v1/licenses/{license_id}", response_model=schemas.LicenseRead, tags=["Licenses"])
def update_license(
    license_id: int,
    payload: schemas.LicenseUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.AppUser = Depends(get_current_user),
):
    return crud.update_license(
        db,
        license_id,
        payload,
        changed_by=current_user.username,
        source=request.url.path,
        request_id=_request_id(request),
    )


@app.get("/api/v1/licenses/{license_id}/history", response_model=list[schemas.LicenseHistoryRead], tags=["Licenses"])
def get_license_history(license_id: int, db: Session = Depends(get_db)):
    return crud.list_license_histories(db, license_id)


@app.patch("/api/v1/licenses/{license_id}/memo", response_model=schemas.LicenseRead, tags=["Licenses"])
def update_license_memo(
    license_id: int,
    payload: schemas.LicenseMemoUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.AppUser = Depends(get_current_user),
):
    return crud.update_license_memo(
        db,
        license_id,
        payload.notes,
        changed_by=current_user.username,
        source=request.url.path,
        request_id=_request_id(request),
    )


@app.get("/api/v1/dashboard/summary", response_model=schemas.DashboardSummary, tags=["Dashboard"])
def get_dashboard_summary(db: Session = Depends(get_db)):
    return crud.dashboard_summary(db)


@app.get("/api/v1/dashboard/monitor", response_model=schemas.DashboardMonitor, tags=["Dashboard"])
def get_dashboard_monitor(db: Session = Depends(get_db)):
    return crud.dashboard_monitor(db, risk_weights=_get_dashboard_risk_weights(db))


@app.get("/api/v1/dashboard/risk-weights", response_model=schemas.DashboardRiskWeightsRead, tags=["Dashboard"])
def get_dashboard_risk_weights(db: Session = Depends(get_db)):
    return _get_dashboard_risk_weights(db)


@app.patch("/api/v1/dashboard/risk-weights", response_model=schemas.DashboardRiskWeightsRead, tags=["Dashboard"])
def update_dashboard_risk_weights(
    payload: schemas.DashboardRiskWeightsUpdate,
    _: models.AppUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return _save_dashboard_risk_weights(db, payload.model_dump(exclude_unset=True, exclude_none=True))
