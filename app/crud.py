from datetime import date, datetime, timedelta, timezone
from difflib import get_close_matches
from io import BytesIO
import json
import logging
from zipfile import BadZipFile

from fastapi import HTTPException
from openpyxl import load_workbook
from sqlalchemy import and_, asc, desc, func, or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app import models, schemas

logger = logging.getLogger(__name__)

ASSET_STATUS_SYSTEM_KEY_ALIASES = {
    "instock": "in_stock",
    "stock": "in_stock",
    "재고": "in_stock",
    "유휴": "in_stock",
    "assigned": "assigned",
    "inuse": "assigned",
    "사용중": "assigned",
    "할당됨": "assigned",
    "운영": "assigned",
    "maintenance": "maintenance",
    "유지보수": "maintenance",
    "수리중": "maintenance",
    "retired": "retired",
    "decommissioned": "retired",
    "퇴역": "retired",
    "disposed": "disposed",
    "폐기": "disposed",
}
ASSET_STATUS_BADGE_TONE_BY_SYSTEM_KEY = {
    "in_stock": "success",
    "assigned": "info",
    "maintenance": "warning",
    "retired": "default",
    "disposed": "danger",
}
STOCK_TYPE_SYSTEM_KEY_ALIASES = {
    "instock": "in_stock",
    "stock": "in_stock",
    "재고": "in_stock",
    "유휴": "in_stock",
    "assigned": "assigned",
    "inuse": "assigned",
    "사용중": "assigned",
    "운영": "assigned",
    "maintenance": "maintenance",
    "수리중": "maintenance",
    "유지보수": "maintenance",
    "retired": "retired",
    "퇴역": "retired",
    "폐기예정": "disposed",
    "disposed": "disposed",
    "폐기": "disposed",
}


def _normalize_reference_lookup_key(value: object | None) -> str:
    normalized = str(value or "").strip().lower().replace("_", " ").replace("-", " ")
    return "".join(normalized.split())


def _canonical_asset_status_system_key(value: object | None) -> str | None:
    normalized = _normalize_reference_lookup_key(value)
    return ASSET_STATUS_SYSTEM_KEY_ALIASES.get(normalized)


def _canonical_stock_type_system_key(value: object | None) -> str | None:
    normalized = _normalize_reference_lookup_key(value)
    return STOCK_TYPE_SYSTEM_KEY_ALIASES.get(normalized)


def _inferred_asset_status_system_key(name: str | None) -> str | None:
    return _canonical_asset_status_system_key(name)


def _inferred_stock_type_system_key(name: str | None) -> str | None:
    return _canonical_stock_type_system_key(name)


def _asset_status_badge_tone_from_system_key(system_key: str | None) -> str:
    return ASSET_STATUS_BADGE_TONE_BY_SYSTEM_KEY.get(str(system_key or "").strip(), "default")


def _asset_status_effective_system_key(item: models.AssetStatusRef) -> str | None:
    return _canonical_asset_status_system_key(item.system_key) or _inferred_asset_status_system_key(item.name)


def _stock_type_effective_system_key(item: models.StockType) -> str | None:
    return _canonical_stock_type_system_key(item.system_key) or _inferred_stock_type_system_key(item.name)


def _asset_status_effective_badge_tone(item: models.AssetStatusRef) -> str:
    tone = str(item.badge_tone or "").strip()
    if tone:
        return tone
    return _asset_status_badge_tone_from_system_key(_asset_status_effective_system_key(item))


def _load_excel_workbook_or_400(file_bytes: bytes):
    try:
        return load_workbook(filename=BytesIO(file_bytes), data_only=True)
    except (BadZipFile, OSError, ValueError):
        raise HTTPException(status_code=400, detail="엑셀 파일을 읽을 수 없습니다.") from None

ASSET_FIELD_LABELS = {
    "asset_tag": "자산태그",
    "fixed_asset_number": "고정자산번호",
    "name": "자산명",
    "asset_type": "자산유형",
    "asset_ownership": "자산소유",
    "ownership_name": "자산소유권",
    "hostname": "HOSTNAME",
    "operating_ip": "운영IP",
    "other_ip": "기타IP",
    "manufacturer": "제작사",
    "maintenance_company": "유지관리업체",
    "serial_number": "시리얼번호",
    "model_number": "모델번호",
    "license_plan": "라이선스/플랜",
    "purchase_date": "구매일",
    "purchase_cost": "구매금액",
    "warranty_expiry": "보증만료일",
    "contract_start_date": "계약시작일",
    "contract_end_date": "계약종료일",
    "renewal_cycle": "갱신주기",
    "status": "상태",
    "notes": "메모",
    "asset_meta": "상세메타",
    "category_id": "카테고리",
    "vendor_id": "벤더",
    "location_id": "위치",
    "work_group_id": "업무그룹",
    "stock_type_id": "재고 형태",
}

LICENSE_FIELD_LABELS = {
    "software_name": "소프트웨어명",
    "license_key": "라이선스 키",
    "seats_total": "총 라이선스 수량",
    "seats_used": "사용 라이선스 수량",
    "vendor_name": "벤더명",
    "purchase_date": "구입일",
    "purchase_cost": "구매금액",
    "contract_start_date": "계약시작일",
    "contract_end_date": "계약종료일",
    "renewal_date": "갱신일",
    "status": "상태",
    "notes": "메모",
}

ASSET_NORMALIZED_META_FIELD_ALIASES = {
    "fixed_asset_number": ["고정자산번호", "자산번호"],
    "asset_ownership": ["자산소유"],
    "ownership_name": ["자산소유권", "소유권", "벤더"],
    "hostname": ["HOSTNAME"],
    "operating_ip": ["운영IP"],
    "other_ip": ["기타IP"],
    "manufacturer": ["제작사"],
    "maintenance_company": ["유지관리업체"],
}

ASSET_NORMALIZED_META_PRIMARY_LABELS = {
    "fixed_asset_number": "고정자산번호",
    "asset_ownership": "자산소유",
    "ownership_name": "자산소유권",
    "hostname": "HOSTNAME",
    "operating_ip": "운영IP",
    "other_ip": "기타IP",
    "manufacturer": "제작사",
    "maintenance_company": "유지관리업체",
}

ASSET_FIELD_ALLOWED_COLUMN_NAMES = {
    "asset_tag",
    "fixed_asset_number",
    "name",
    "asset_type",
    "asset_ownership",
    "ownership_name",
    "hostname",
    "operating_ip",
    "other_ip",
    "manufacturer",
    "maintenance_company",
    "serial_number",
    "model_number",
    "license_plan",
    "purchase_date",
    "purchase_cost",
    "warranty_expiry",
    "contract_start_date",
    "contract_end_date",
    "renewal_cycle",
    "status",
    "notes",
    "category_id",
    "vendor_id",
    "location_id",
    "work_group_id",
    "stock_type_id",
}

DEFAULT_ASSET_FIELD_DEFINITIONS = [
    {
        "field_key": "asset_tag",
        "label": "관리번호",
        "description": "자산의 대표 관리 식별자",
        "section_key": "basic",
        "data_type": "text",
        "input_type": "text",
        "storage_kind": "column",
        "column_name": "asset_tag",
        "options_source": "none",
        "is_required": True,
        "is_unique": True,
        "is_searchable": True,
        "is_filterable": True,
        "is_list_column": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "fixed_asset_number",
        "label": "고정자산번호",
        "description": "회계/관리용 고정자산 번호",
        "section_key": "basic",
        "data_type": "text",
        "input_type": "text",
        "storage_kind": "column",
        "column_name": "fixed_asset_number",
        "options_source": "none",
        "is_searchable": True,
        "is_filterable": True,
        "is_list_column": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "name",
        "label": "자산명",
        "description": "사용자가 식별하는 자산 이름",
        "section_key": "basic",
        "data_type": "text",
        "input_type": "text",
        "storage_kind": "column",
        "column_name": "name",
        "options_source": "none",
        "is_required": True,
        "is_searchable": True,
        "is_filterable": True,
        "is_list_column": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "asset_type",
        "label": "자산유형",
        "description": "기준정보의 자산 유형을 참조합니다.",
        "section_key": "classification",
        "data_type": "reference",
        "input_type": "select",
        "storage_kind": "column",
        "column_name": "asset_type",
        "options_source": "asset_types",
        "is_required": True,
        "is_filterable": True,
        "is_list_column": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "status",
        "label": "자산상태",
        "description": "기준정보의 자산 상태를 참조합니다.",
        "section_key": "classification",
        "data_type": "reference",
        "input_type": "select",
        "storage_kind": "column",
        "column_name": "status",
        "options_source": "asset_statuses",
        "is_required": True,
        "is_filterable": True,
        "is_list_column": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "category_id",
        "label": "카테고리",
        "description": "자산 분류 기준정보",
        "section_key": "classification",
        "data_type": "reference",
        "input_type": "select",
        "storage_kind": "column",
        "column_name": "category_id",
        "options_source": "categories",
        "is_filterable": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "vendor_id",
        "label": "벤더",
        "description": "벤더 기준정보",
        "section_key": "classification",
        "data_type": "reference",
        "input_type": "select",
        "storage_kind": "column",
        "column_name": "vendor_id",
        "options_source": "vendors",
        "is_filterable": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "location_id",
        "label": "위치",
        "description": "위치 기준정보",
        "section_key": "classification",
        "data_type": "reference",
        "input_type": "select",
        "storage_kind": "column",
        "column_name": "location_id",
        "options_source": "locations",
        "is_filterable": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "work_group_id",
        "label": "업무그룹",
        "description": "업무그룹 기준정보",
        "section_key": "classification",
        "data_type": "reference",
        "input_type": "select",
        "storage_kind": "column",
        "column_name": "work_group_id",
        "options_source": "work_groups",
        "is_filterable": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "stock_type_id",
        "label": "재고 형태",
        "description": "재고 형태 기준정보",
        "section_key": "classification",
        "data_type": "reference",
        "input_type": "select",
        "storage_kind": "column",
        "column_name": "stock_type_id",
        "options_source": "stock_types",
        "is_filterable": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "asset_ownership",
        "label": "자산소유",
        "description": "자체/외주 등 자산 소유 구분",
        "section_key": "classification",
        "data_type": "text",
        "input_type": "text",
        "storage_kind": "column",
        "column_name": "asset_ownership",
        "options_source": "none",
        "is_filterable": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "ownership_name",
        "label": "자산소유권",
        "description": "커스텀 기준정보 탭과 연결될 수 있는 필드",
        "section_key": "classification",
        "data_type": "reference",
        "input_type": "select",
        "storage_kind": "column",
        "column_name": "ownership_name",
        "options_source": "custom_reference_items",
        "options_source_key": "자산소유권",
        "is_filterable": True,
        "is_list_column": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "hostname",
        "label": "HOSTNAME",
        "description": "호스트 이름",
        "section_key": "network",
        "data_type": "text",
        "input_type": "text",
        "storage_kind": "column",
        "column_name": "hostname",
        "options_source": "none",
        "is_searchable": True,
        "is_filterable": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "operating_ip",
        "label": "운영IP",
        "description": "주 운영 IP",
        "section_key": "network",
        "data_type": "text",
        "input_type": "text",
        "storage_kind": "column",
        "column_name": "operating_ip",
        "options_source": "none",
        "is_searchable": True,
        "is_filterable": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "other_ip",
        "label": "기타IP",
        "description": "추가 네트워크 정보",
        "section_key": "network",
        "data_type": "text",
        "input_type": "text",
        "storage_kind": "column",
        "column_name": "other_ip",
        "options_source": "none",
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "manufacturer",
        "label": "제작사",
        "description": "제조사/공급사 이름",
        "section_key": "basic",
        "data_type": "text",
        "input_type": "text",
        "storage_kind": "column",
        "column_name": "manufacturer",
        "options_source": "none",
        "is_searchable": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "maintenance_company",
        "label": "유지관리업체",
        "description": "유지보수 담당 업체",
        "section_key": "contract",
        "data_type": "text",
        "input_type": "text",
        "storage_kind": "column",
        "column_name": "maintenance_company",
        "options_source": "none",
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "serial_number",
        "label": "시리얼",
        "description": "장비 시리얼 번호",
        "section_key": "basic",
        "data_type": "text",
        "input_type": "text",
        "storage_kind": "column",
        "column_name": "serial_number",
        "options_source": "none",
        "is_searchable": True,
        "is_list_column": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "model_number",
        "label": "모델명",
        "description": "장비 모델 정보",
        "section_key": "basic",
        "data_type": "text",
        "input_type": "text",
        "storage_kind": "column",
        "column_name": "model_number",
        "options_source": "none",
        "is_searchable": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "license_plan",
        "label": "라이선스/플랜",
        "description": "관련 라이선스나 플랜 정보",
        "section_key": "basic",
        "data_type": "text",
        "input_type": "text",
        "storage_kind": "column",
        "column_name": "license_plan",
        "options_source": "none",
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "purchase_date",
        "label": "도입일",
        "description": "자산 도입 날짜",
        "section_key": "contract",
        "data_type": "date",
        "input_type": "date",
        "storage_kind": "column",
        "column_name": "purchase_date",
        "options_source": "none",
        "is_filterable": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "purchase_cost",
        "label": "도입금액",
        "description": "자산 도입 금액",
        "section_key": "contract",
        "data_type": "number",
        "input_type": "number",
        "storage_kind": "column",
        "column_name": "purchase_cost",
        "options_source": "none",
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "warranty_expiry",
        "label": "EOS예정일",
        "description": "보증 또는 EOS 기준 일자",
        "section_key": "contract",
        "data_type": "date",
        "input_type": "date",
        "storage_kind": "column",
        "column_name": "warranty_expiry",
        "options_source": "none",
        "is_filterable": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "contract_start_date",
        "label": "유상 시작일",
        "description": "계약 시작일",
        "section_key": "contract",
        "data_type": "date",
        "input_type": "date",
        "storage_kind": "column",
        "column_name": "contract_start_date",
        "options_source": "none",
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "contract_end_date",
        "label": "유상 종료",
        "description": "계약 종료일",
        "section_key": "contract",
        "data_type": "date",
        "input_type": "date",
        "storage_kind": "column",
        "column_name": "contract_end_date",
        "options_source": "none",
        "is_filterable": True,
        "is_list_column": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "renewal_cycle",
        "label": "갱신주기",
        "description": "갱신주기 기준정보",
        "section_key": "contract",
        "data_type": "reference",
        "input_type": "select",
        "storage_kind": "column",
        "column_name": "renewal_cycle",
        "options_source": "renewal_cycles",
        "is_filterable": True,
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
    {
        "field_key": "notes",
        "label": "메모",
        "description": "자유 입력 메모",
        "section_key": "misc",
        "data_type": "multiline",
        "input_type": "textarea",
        "storage_kind": "column",
        "column_name": "notes",
        "options_source": "none",
        "is_exportable": True,
        "is_importable": True,
        "is_active": True,
    },
]

DEFAULT_ASSET_FIELD_ALIASES = {
    "asset_tag": ["asset_tag", "관리번호", "자산태그"],
    "fixed_asset_number": ["fixed_asset_number", "고정자산번호"],
    "name": ["name", "자산명"],
    "asset_type": ["asset_type", "자산유형", "자산분류"],
    "status": ["status", "상태", "자산상태"],
    "category_id": ["category_name", "카테고리명"],
    "location_id": ["location_name", "위치", "위치명"],
    "work_group_id": ["work_group_name", "업무그룹", "업무그룹명"],
    "stock_type_id": ["stock_type_name", "재고형태명", "재고 형태", "수량기준"],
    "ownership_name": ["ownership_name", "자산소유권", "소유권"],
    "hostname": ["hostname", "HOSTNAME"],
    "operating_ip": ["operating_ip", "운영IP"],
    "purchase_date": ["purchase_date", "구매일", "도입일"],
    "purchase_cost": ["purchase_cost", "구매금액", "도입금액"],
    "contract_start_date": ["contract_start_date", "계약시작일", "유상 시작일"],
    "contract_end_date": ["contract_end_date", "계약종료일", "유상 종료"],
    "renewal_cycle": ["renewal_cycle", "갱신주기", "임차"],
    "notes": ["notes", "메모", "비고"],
}


def _parse_structured_notes(notes: str | None) -> tuple[dict[str, str], list[str]]:
    raw = str(notes or "").strip()
    note_map: dict[str, str] = {}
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
        note_map[key] = value
    return note_map, free_parts


def _normalize_asset_meta(payload_meta: dict | None, notes: str | None = None) -> dict[str, str] | None:
    normalized: dict[str, str] = {}
    if isinstance(payload_meta, dict):
        for key, value in payload_meta.items():
            k = str(key or "").strip()
            if not k:
                continue
            v = str(value or "").strip()
            if not v:
                continue
            normalized[k] = v
    if notes:
        parsed_map, _ = _parse_structured_notes(notes)
        for k, v in parsed_map.items():
            if k and v and k not in normalized:
                normalized[k] = v
    return normalized or None


def _notes_from_asset_meta(asset_meta: dict | None, fallback_notes: str | None = None) -> str | None:
    if isinstance(asset_meta, dict) and asset_meta:
        parts = []
        for key, value in asset_meta.items():
            k = str(key or "").strip()
            v = str(value or "").strip()
            if not k or not v:
                continue
            parts.append(f"{k}: {v}")
        if parts:
            return " | ".join(parts)
    normalized_fallback = str(fallback_notes or "").strip()
    return normalized_fallback or None


def _normalize_optional_text(value) -> str | None:
    normalized = str(value or "").strip()
    return normalized or None


def _require_trimmed_text(payload: dict, field: str, detail: str) -> str:
    normalized = _normalize_optional_text(payload.get(field))
    if not normalized:
        raise HTTPException(status_code=400, detail=detail)
    payload[field] = normalized
    return normalized


def _normalize_trimmed_optional_text(payload: dict, *fields: str):
    for field in fields:
        if field not in payload:
            continue
        value = payload[field]
        if value is None or isinstance(value, str):
            payload[field] = _normalize_optional_text(value)


def _asset_normalized_fields_from_meta(asset_meta: dict | None, notes: str | None = None) -> dict[str, str | None]:
    parsed_map, _ = _parse_structured_notes(notes)
    source_map = dict(parsed_map)
    if isinstance(asset_meta, dict):
        for key, value in asset_meta.items():
            normalized_key = str(key or "").strip()
            normalized_value = _normalize_optional_text(value)
            if normalized_key and normalized_value:
                source_map[normalized_key] = normalized_value
    normalized_fields: dict[str, str | None] = {}
    for field, aliases in ASSET_NORMALIZED_META_FIELD_ALIASES.items():
        value = None
        for alias in aliases:
            candidate = _normalize_optional_text(source_map.get(alias))
            if candidate:
                value = candidate
                break
        normalized_fields[field] = value
    return normalized_fields


def _sync_asset_payload_normalized_fields(payload_data: dict, existing_asset: models.Asset | None = None) -> dict:
    explicit_fields = {field for field in ASSET_NORMALIZED_META_FIELD_ALIASES if field in payload_data}
    should_sync = bool(explicit_fields) or "asset_meta" in payload_data or "notes" in payload_data
    if not should_sync:
        return payload_data

    base_meta = existing_asset.asset_meta if existing_asset and isinstance(existing_asset.asset_meta, dict) else None
    base_notes = existing_asset.notes if existing_asset else None

    merged_meta = _normalize_asset_meta(
        payload_data.get("asset_meta") if isinstance(payload_data.get("asset_meta"), dict) else base_meta,
        payload_data.get("notes", base_notes),
    )
    mutable_meta = dict(merged_meta or {})

    for field in explicit_fields:
        for alias in ASSET_NORMALIZED_META_FIELD_ALIASES[field]:
            mutable_meta.pop(alias, None)
        normalized_value = _normalize_optional_text(payload_data.get(field))
        payload_data[field] = normalized_value
        if normalized_value:
            mutable_meta[ASSET_NORMALIZED_META_PRIMARY_LABELS[field]] = normalized_value

    normalized_meta = mutable_meta or None
    normalized_notes = _notes_from_asset_meta(normalized_meta, payload_data.get("notes", base_notes))
    payload_data["asset_meta"] = normalized_meta
    payload_data["notes"] = normalized_notes

    for field, value in _asset_normalized_fields_from_meta(normalized_meta, normalized_notes).items():
        payload_data[field] = value
    return payload_data


def sync_asset_normalized_fields(db: Session) -> int:
    updated = 0
    assets = db.query(models.Asset).all()
    for asset in assets:
        derived = _asset_normalized_fields_from_meta(asset.asset_meta, asset.notes)
        changes = {}
        for field, value in derived.items():
            if getattr(asset, field) != value:
                setattr(asset, field, value)
                changes[field] = value
        if changes:
            updated += 1
    if updated:
        db.commit()
    return updated


def _asset_note_filter_condition(key: str, value: str):
    normalized_key = str(key or "").strip()
    normalized_value = str(value or "").strip()
    conditions = [
        models.Asset.asset_meta[normalized_key].as_string() == normalized_value,
        and_(models.Asset.asset_meta.is_(None), models.Asset.notes.ilike(f"%{normalized_key}: {normalized_value}%")),
    ]
    if normalized_key in ASSET_NORMALIZED_META_FIELD_ALIASES["asset_ownership"]:
        conditions.append(models.Asset.asset_ownership == normalized_value)
    if normalized_key in ASSET_NORMALIZED_META_FIELD_ALIASES["ownership_name"]:
        conditions.append(models.Asset.ownership_name == normalized_value)
    if normalized_key in ASSET_NORMALIZED_META_FIELD_ALIASES["fixed_asset_number"]:
        conditions.append(models.Asset.fixed_asset_number == normalized_value)
    if normalized_key in ASSET_NORMALIZED_META_FIELD_ALIASES["hostname"]:
        conditions.append(models.Asset.hostname == normalized_value)
    if normalized_key in ASSET_NORMALIZED_META_FIELD_ALIASES["operating_ip"]:
        conditions.append(models.Asset.operating_ip == normalized_value)
    if normalized_key in ASSET_NORMALIZED_META_FIELD_ALIASES["other_ip"]:
        conditions.append(models.Asset.other_ip == normalized_value)
    if normalized_key in ASSET_NORMALIZED_META_FIELD_ALIASES["manufacturer"]:
        conditions.append(models.Asset.manufacturer == normalized_value)
    if normalized_key in ASSET_NORMALIZED_META_FIELD_ALIASES["maintenance_company"]:
        conditions.append(models.Asset.maintenance_company == normalized_value)
    return or_(*conditions)


def _next_sort_order(db: Session, model_cls) -> int:
    max_order = db.query(func.max(model_cls.sort_order)).scalar()
    return (max_order or 0) + 1


def create_category(db: Session, payload: schemas.CategoryCreate):
    entity = models.Category(**payload.model_dump(), sort_order=_next_sort_order(db, models.Category))
    db.add(entity)
    db.commit()
    db.refresh(entity)
    entity.usage_count = 0
    return entity


def list_categories(db: Session):
    rows = (
        db.query(models.Category, func.count(models.Asset.id).label("usage_count"))
        .outerjoin(models.Asset, models.Asset.category_id == models.Category.id)
        .group_by(models.Category.id)
        .order_by(models.Category.sort_order.asc(), models.Category.id.asc())
        .all()
    )
    result = []
    for item, usage_count in rows:
        item.usage_count = usage_count
        result.append(item)
    return result


def create_vendor(db: Session, payload: schemas.VendorCreate):
    entity = models.Vendor(**payload.model_dump(), sort_order=_next_sort_order(db, models.Vendor))
    db.add(entity)
    db.commit()
    db.refresh(entity)
    entity.usage_count = 0
    return entity


def list_vendors(db: Session):
    rows = (
        db.query(models.Vendor, func.count(models.Asset.id).label("usage_count"))
        .outerjoin(models.Asset, models.Asset.vendor_id == models.Vendor.id)
        .group_by(models.Vendor.id)
        .order_by(models.Vendor.sort_order.asc(), models.Vendor.id.asc())
        .all()
    )
    result = []
    for item, usage_count in rows:
        item.usage_count = usage_count
        result.append(item)
    return result


def create_location(db: Session, payload: schemas.LocationCreate):
    entity = models.Location(**payload.model_dump(), sort_order=_next_sort_order(db, models.Location))
    db.add(entity)
    db.commit()
    db.refresh(entity)
    entity.usage_count = 0
    return entity


def list_locations(db: Session):
    rows = (
        db.query(models.Location, func.count(models.Asset.id).label("usage_count"))
        .outerjoin(models.Asset, models.Asset.location_id == models.Location.id)
        .group_by(models.Location.id)
        .order_by(models.Location.sort_order.asc(), models.Location.id.asc())
        .all()
    )
    result = []
    for item, usage_count in rows:
        item.usage_count = usage_count
        result.append(item)
    return result


def create_work_group(db: Session, payload: schemas.WorkGroupCreate):
    entity = models.WorkGroup(**payload.model_dump(), sort_order=_next_sort_order(db, models.WorkGroup))
    db.add(entity)
    db.commit()
    db.refresh(entity)
    entity.usage_count = 0
    return entity


def list_work_groups(db: Session):
    rows = (
        db.query(models.WorkGroup, func.count(models.Asset.id).label("usage_count"))
        .outerjoin(models.Asset, models.Asset.work_group_id == models.WorkGroup.id)
        .group_by(models.WorkGroup.id)
        .order_by(models.WorkGroup.sort_order.asc(), models.WorkGroup.id.asc())
        .all()
    )
    result = []
    for item, usage_count in rows:
        item.usage_count = usage_count
        result.append(item)
    return result


def create_custom_reference_tab(db: Session, payload: schemas.CustomReferenceTabCreate):
    normalized = payload.name.strip()
    if not normalized:
        raise HTTPException(status_code=400, detail="name is required")
    entity = models.CustomReferenceTab(name=normalized, key="pending", sort_order=_next_sort_order(db, models.CustomReferenceTab))
    db.add(entity)
    try:
        db.flush()
        entity.key = f"custom-{entity.id}"
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="동일한 이름의 탭이 이미 존재합니다.") from None
    db.refresh(entity)
    entity.item_count = 0
    return entity


def list_custom_reference_tabs(db: Session):
    rows = (
        db.query(models.CustomReferenceTab, func.count(models.CustomReferenceItem.id).label("item_count"))
        .outerjoin(models.CustomReferenceItem, models.CustomReferenceItem.tab_id == models.CustomReferenceTab.id)
        .group_by(models.CustomReferenceTab.id)
        .order_by(models.CustomReferenceTab.sort_order.asc(), models.CustomReferenceTab.id.asc())
        .all()
    )
    result = []
    for tab, item_count in rows:
        tab.item_count = item_count
        result.append(tab)
    return result


def list_custom_reference_tab_bundles(db: Session):
    tabs = list_custom_reference_tabs(db)
    items_by_tab_id: dict[int, list[models.CustomReferenceItem]] = {tab.id: [] for tab in tabs}
    tab_name_by_id = {tab.id: tab.name for tab in tabs}
    rows = (
        db.query(models.CustomReferenceItem)
        .order_by(
            models.CustomReferenceItem.tab_id.asc(),
            models.CustomReferenceItem.sort_order.asc(),
            models.CustomReferenceItem.id.asc(),
        )
        .all()
    )
    for item in rows:
        tab_name = tab_name_by_id.get(item.tab_id)
        if tab_name is None:
            continue
        item.usage_count = _count_custom_reference_item_usage(db, tab_name, item.name)
        items_by_tab_id[item.tab_id].append(item)

    result = []
    for tab in tabs:
        result.append(
            {
                "id": tab.id,
                "key": tab.key,
                "name": tab.name,
                "sort_order": tab.sort_order,
                "item_count": int(getattr(tab, "item_count", 0) or 0),
                "items": items_by_tab_id.get(tab.id, []),
            }
        )
    return result


def create_custom_reference_item(db: Session, tab_id: int, payload: schemas.CustomReferenceItemCreate):
    tab = db.query(models.CustomReferenceTab).filter(models.CustomReferenceTab.id == tab_id).first()
    if not tab:
        raise HTTPException(status_code=404, detail="Tab not found")
    normalized = payload.name.strip()
    if not normalized:
        raise HTTPException(status_code=400, detail="name is required")
    next_order = (
        db.query(func.max(models.CustomReferenceItem.sort_order))
        .filter(models.CustomReferenceItem.tab_id == tab_id)
        .scalar()
        or 0
    ) + 1
    entity = models.CustomReferenceItem(
        tab_id=tab_id,
        name=normalized,
        description=payload.description,
        sort_order=next_order,
    )
    db.add(entity)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="동일한 이름이 이미 존재합니다.") from None
    db.refresh(entity)
    entity.usage_count = 0
    return entity


def _count_custom_reference_item_usage(db: Session, tab_name: str, item_name: str) -> int:
    tab_raw = str(tab_name or "").strip()
    item_raw = str(item_name or "").strip()
    if not tab_raw or not item_raw:
        return 0

    def _norm(value: str) -> str:
        return "".join(str(value or "").split()).lower()

    alias_groups = {
        "category_class": ["자산분류", "카테고리"],
        "ownership": ["자산소유권", "소유권", "벤더"],
        "asset_ownership": ["자산소유"],
        "quantity_basis": ["수량기준", "재고형태", "재고 형태"],
        "lease_type": ["임차", "갱신주기"],
        "internet_contact": ["인터넷접점 대상여부", "인터넷접점대상여부", "인터넷접점"],
    }
    matched_aliases = [tab_raw]
    tab_norm = _norm(tab_raw)
    for names in alias_groups.values():
        normalized_names = {_norm(name) for name in names}
        if tab_norm in normalized_names:
            for name in names:
                if name not in matched_aliases:
                    matched_aliases.append(name)
            break

    conditions = []
    for key in matched_aliases:
        conditions.append(models.Asset.asset_meta[key].as_string() == item_raw)
        conditions.append(and_(models.Asset.asset_meta.is_(None), models.Asset.notes.ilike(f"%{key}: {item_raw}%")))

    if any(tab_norm == _norm(name) for name in alias_groups["quantity_basis"]):
        conditions.append(models.Asset.stock_type.has(models.StockType.name == item_raw))
    if any(tab_norm == _norm(name) for name in alias_groups["category_class"]):
        conditions.append(models.Asset.category.has(models.Category.name == item_raw))
    if any(tab_norm == _norm(name) for name in alias_groups["lease_type"]):
        conditions.append(models.Asset.renewal_cycle == item_raw)

    if not conditions:
        return 0
    return db.query(func.count(func.distinct(models.Asset.id))).filter(or_(*conditions)).scalar() or 0


def list_custom_reference_items(db: Session, tab_id: int):
    tab = db.query(models.CustomReferenceTab.id).filter(models.CustomReferenceTab.id == tab_id).first()
    if not tab:
        raise HTTPException(status_code=404, detail="Tab not found")
    rows = (
        db.query(models.CustomReferenceItem)
        .filter(models.CustomReferenceItem.tab_id == tab_id)
        .order_by(models.CustomReferenceItem.sort_order.asc(), models.CustomReferenceItem.id.asc())
        .all()
    )
    tab_name = (
        db.query(models.CustomReferenceTab.name).filter(models.CustomReferenceTab.id == tab_id).scalar()
        or ""
    )
    for item in rows:
        item.usage_count = _count_custom_reference_item_usage(db, tab_name, item.name)
    return rows


def move_custom_reference_item(db: Session, tab_id: int, item_id: int, direction: str):
    current = (
        db.query(models.CustomReferenceItem)
        .filter(models.CustomReferenceItem.id == item_id, models.CustomReferenceItem.tab_id == tab_id)
        .first()
    )
    if not current:
        raise HTTPException(status_code=404, detail="Item not found")
    if direction not in {"up", "down"}:
        raise HTTPException(status_code=400, detail="direction must be up or down")
    if direction == "up":
        target = (
            db.query(models.CustomReferenceItem)
            .filter(
                models.CustomReferenceItem.tab_id == tab_id,
                models.CustomReferenceItem.sort_order < current.sort_order,
            )
            .order_by(models.CustomReferenceItem.sort_order.desc(), models.CustomReferenceItem.id.desc())
            .first()
        )
    else:
        target = (
            db.query(models.CustomReferenceItem)
            .filter(
                models.CustomReferenceItem.tab_id == tab_id,
                models.CustomReferenceItem.sort_order > current.sort_order,
            )
            .order_by(models.CustomReferenceItem.sort_order.asc(), models.CustomReferenceItem.id.asc())
            .first()
        )
    if not target:
        current.usage_count = 0
        return current
    current.sort_order, target.sort_order = target.sort_order, current.sort_order
    db.commit()
    db.refresh(current)
    current.usage_count = 0
    return current


def reorder_custom_reference_items(db: Session, tab_id: int, ids: list[int]):
    if not ids:
        raise HTTPException(status_code=400, detail="ids is required")
    existing = (
        db.query(models.CustomReferenceItem.id)
        .filter(models.CustomReferenceItem.tab_id == tab_id, models.CustomReferenceItem.id.in_(ids))
        .all()
    )
    existing_ids = {row[0] for row in existing}
    missing = [item_id for item_id in ids if item_id not in existing_ids]
    if missing:
        raise HTTPException(status_code=404, detail=f"not found ids: {missing}")
    for order, item_id in enumerate(ids, start=1):
        db.query(models.CustomReferenceItem).filter(models.CustomReferenceItem.id == item_id).update(
            {models.CustomReferenceItem.sort_order: order}
        )
    db.commit()


def update_custom_reference_item_name(db: Session, tab_id: int, item_id: int, name: str):
    item = (
        db.query(models.CustomReferenceItem)
        .filter(models.CustomReferenceItem.id == item_id, models.CustomReferenceItem.tab_id == tab_id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    normalized = name.strip()
    if not normalized:
        raise HTTPException(status_code=400, detail="name is required")
    item.name = normalized
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="동일한 이름이 이미 존재합니다.") from None
    db.refresh(item)
    tab_name = db.query(models.CustomReferenceTab.name).filter(models.CustomReferenceTab.id == tab_id).scalar() or ""
    item.usage_count = _count_custom_reference_item_usage(db, tab_name, item.name)
    return item


def delete_custom_reference_item(db: Session, tab_id: int, item_id: int):
    item = (
        db.query(models.CustomReferenceItem)
        .filter(models.CustomReferenceItem.id == item_id, models.CustomReferenceItem.tab_id == tab_id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    tab_name = db.query(models.CustomReferenceTab.name).filter(models.CustomReferenceTab.id == tab_id).scalar() or ""
    usage_count = _count_custom_reference_item_usage(db, tab_name, item.name)
    if usage_count > 0:
        raise HTTPException(status_code=400, detail=f"사용중인 기준정보입니다. 사용 수: {usage_count}")
    db.delete(item)
    db.commit()


def create_stock_type(db: Session, payload: schemas.StockTypeCreate):
    payload_data = payload.model_dump(exclude_none=True)
    payload_data["name"] = str(payload_data.get("name") or "").strip()
    if not payload_data["name"]:
        raise HTTPException(status_code=400, detail="name is required")
    payload_data["description"] = _normalize_optional_text(payload_data.get("description"))
    payload_data["system_key"] = _canonical_stock_type_system_key(payload_data.get("system_key")) or _inferred_stock_type_system_key(
        payload_data["name"]
    )
    entity = models.StockType(**payload_data, sort_order=_next_sort_order(db, models.StockType))
    db.add(entity)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="동일한 이름이 이미 존재합니다.") from None
    db.refresh(entity)
    entity.usage_count = 0
    return entity


def list_stock_types(db: Session):
    rows = (
        db.query(models.StockType, func.count(models.Asset.id).label("usage_count"))
        .outerjoin(models.Asset, models.Asset.stock_type_id == models.StockType.id)
        .group_by(models.StockType.id)
        .order_by(models.StockType.sort_order.asc(), models.StockType.id.asc())
        .all()
    )
    result = []
    for item, usage_count in rows:
        if not str(item.system_key or "").strip():
            item.system_key = _inferred_stock_type_system_key(item.name)
        item.usage_count = usage_count
        result.append(item)
    return result


def create_asset_type_ref(db: Session, payload: schemas.AssetTypeCreate):
    entity = models.AssetTypeRef(**payload.model_dump(), sort_order=_next_sort_order(db, models.AssetTypeRef))
    db.add(entity)
    db.commit()
    db.refresh(entity)
    entity.usage_count = 0
    return entity


def list_asset_type_refs(db: Session):
    rows = (
        db.query(models.AssetTypeRef, func.count(models.Asset.id).label("usage_count"))
        .outerjoin(models.Asset, models.Asset.asset_type == models.AssetTypeRef.name)
        .group_by(models.AssetTypeRef.id)
        .order_by(models.AssetTypeRef.sort_order.asc(), models.AssetTypeRef.id.asc())
        .all()
    )
    result = []
    for item, usage_count in rows:
        item.usage_count = usage_count
        result.append(item)
    return result


def create_asset_status_ref(db: Session, payload: schemas.AssetStatusCreate):
    payload_data = payload.model_dump(exclude_none=True)
    payload_data["name"] = str(payload_data.get("name") or "").strip()
    if not payload_data["name"]:
        raise HTTPException(status_code=400, detail="name is required")
    payload_data["description"] = _normalize_optional_text(payload_data.get("description"))
    inferred_system_key = _inferred_asset_status_system_key(payload_data["name"])
    if "system_key" in payload.model_fields_set:
        payload_data["system_key"] = _canonical_asset_status_system_key(payload_data.get("system_key")) or inferred_system_key
    else:
        payload_data["system_key"] = inferred_system_key
    if "badge_tone" in payload.model_fields_set:
        payload_data["badge_tone"] = str(payload_data.get("badge_tone") or "").strip() or _asset_status_badge_tone_from_system_key(
            payload_data["system_key"]
        )
    else:
        payload_data["badge_tone"] = _asset_status_badge_tone_from_system_key(payload_data["system_key"])
    entity = models.AssetStatusRef(**payload_data, sort_order=_next_sort_order(db, models.AssetStatusRef))
    db.add(entity)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="동일한 이름이 이미 존재합니다.") from None
    db.refresh(entity)
    entity.usage_count = 0
    return entity


def list_asset_status_refs(db: Session):
    rows = (
        db.query(models.AssetStatusRef, func.count(models.Asset.id).label("usage_count"))
        .outerjoin(models.Asset, models.Asset.status == models.AssetStatusRef.name)
        .group_by(models.AssetStatusRef.id)
        .order_by(models.AssetStatusRef.sort_order.asc(), models.AssetStatusRef.id.asc())
        .all()
    )
    result = []
    for item, usage_count in rows:
        if not str(item.system_key or "").strip():
            item.system_key = _inferred_asset_status_system_key(item.name)
        if not str(item.badge_tone or "").strip():
            item.badge_tone = _asset_status_badge_tone_from_system_key(item.system_key)
        item.usage_count = usage_count
        result.append(item)
    return result


def update_stock_type(db: Session, item_id: int, payload: schemas.StockTypeUpdate):
    item = db.query(models.StockType).filter(models.StockType.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        item.usage_count = db.query(func.count(models.Asset.id)).filter(models.Asset.stock_type_id == item.id).scalar() or 0
        return item

    old_name = item.name
    old_system_key = item.system_key
    if "name" in updates:
        normalized_name = str(updates["name"] or "").strip()
        if not normalized_name:
            raise HTTPException(status_code=400, detail="name is required")
        item.name = normalized_name
    if "description" in updates:
        item.description = _normalize_optional_text(updates["description"])
    if "system_key" in updates:
        item.system_key = _canonical_stock_type_system_key(updates["system_key"])
    elif "name" in updates and (not old_system_key or old_system_key == _inferred_stock_type_system_key(old_name)):
        item.system_key = _inferred_stock_type_system_key(item.name)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="동일한 이름이 이미 존재합니다.") from None
    db.refresh(item)
    item.usage_count = db.query(func.count(models.Asset.id)).filter(models.Asset.stock_type_id == item.id).scalar() or 0
    return item


def create_renewal_cycle_ref(db: Session, payload: schemas.RenewalCycleCreate):
    entity = models.RenewalCycleRef(**payload.model_dump(), sort_order=_next_sort_order(db, models.RenewalCycleRef))
    db.add(entity)
    db.commit()
    db.refresh(entity)
    entity.usage_count = 0
    return entity


def list_renewal_cycle_refs(db: Session):
    rows = (
        db.query(models.RenewalCycleRef, func.count(models.Asset.id).label("usage_count"))
        .outerjoin(models.Asset, models.Asset.renewal_cycle == models.RenewalCycleRef.name)
        .group_by(models.RenewalCycleRef.id)
        .order_by(models.RenewalCycleRef.sort_order.asc(), models.RenewalCycleRef.id.asc())
        .all()
    )
    result = []
    for item, usage_count in rows:
        item.usage_count = usage_count
        result.append(item)
    return result


def create_license_status_ref(db: Session, payload: schemas.LicenseStatusCreate):
    entity = models.LicenseStatusRef(**payload.model_dump(), sort_order=_next_sort_order(db, models.LicenseStatusRef))
    db.add(entity)
    db.commit()
    db.refresh(entity)
    entity.usage_count = 0
    return entity


def list_license_status_refs(db: Session):
    rows = (
        db.query(models.LicenseStatusRef, func.count(models.SoftwareLicense.id).label("usage_count"))
        .outerjoin(models.SoftwareLicense, models.SoftwareLicense.status == models.LicenseStatusRef.name)
        .group_by(models.LicenseStatusRef.id)
        .order_by(models.LicenseStatusRef.sort_order.asc(), models.LicenseStatusRef.id.asc())
        .all()
    )
    result = []
    for item, usage_count in rows:
        item.usage_count = usage_count
        result.append(item)
    return result


def move_reference_order(db: Session, model_cls, item_id: int, direction: str):
    current = db.query(model_cls).filter(model_cls.id == item_id).first()
    if not current:
        raise HTTPException(status_code=404, detail="Item not found")

    if direction not in {"up", "down"}:
        raise HTTPException(status_code=400, detail="direction must be up or down")

    if direction == "up":
        target = (
            db.query(model_cls)
            .filter(model_cls.sort_order < current.sort_order)
            .order_by(model_cls.sort_order.desc(), model_cls.id.desc())
            .first()
        )
    else:
        target = (
            db.query(model_cls)
            .filter(model_cls.sort_order > current.sort_order)
            .order_by(model_cls.sort_order.asc(), model_cls.id.asc())
            .first()
        )

    if not target:
        return current

    current.sort_order, target.sort_order = target.sort_order, current.sort_order
    db.commit()
    db.refresh(current)
    current.usage_count = 0
    return current


def delete_reference_if_unused(db: Session, model_cls, fk_column, item_id: int):
    item = db.query(model_cls).filter(model_cls.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    usage_count = db.query(func.count(models.Asset.id)).filter(fk_column == item_id).scalar() or 0
    if usage_count > 0:
        raise HTTPException(status_code=400, detail=f"사용중인 기준정보입니다. 사용 수: {usage_count}")

    db.delete(item)
    db.commit()


def delete_asset_type_if_unused(db: Session, item_id: int):
    item = db.query(models.AssetTypeRef).filter(models.AssetTypeRef.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    usage_count = db.query(func.count(models.Asset.id)).filter(models.Asset.asset_type == item.name).scalar() or 0
    if usage_count > 0:
        raise HTTPException(status_code=400, detail=f"사용중인 기준정보입니다. 사용 수: {usage_count}")

    db.delete(item)
    db.commit()


def delete_asset_status_if_unused(db: Session, item_id: int):
    item = db.query(models.AssetStatusRef).filter(models.AssetStatusRef.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    usage_count = db.query(func.count(models.Asset.id)).filter(models.Asset.status == item.name).scalar() or 0
    if usage_count > 0:
        raise HTTPException(status_code=400, detail=f"사용중인 기준정보입니다. 사용 수: {usage_count}")

    db.delete(item)
    db.commit()


def delete_renewal_cycle_if_unused(db: Session, item_id: int):
    item = db.query(models.RenewalCycleRef).filter(models.RenewalCycleRef.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    usage_count = db.query(func.count(models.Asset.id)).filter(models.Asset.renewal_cycle == item.name).scalar() or 0
    if usage_count > 0:
        raise HTTPException(status_code=400, detail=f"사용중인 기준정보입니다. 사용 수: {usage_count}")

    db.delete(item)
    db.commit()


def delete_license_status_if_unused(db: Session, item_id: int):
    item = db.query(models.LicenseStatusRef).filter(models.LicenseStatusRef.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    usage_count = db.query(func.count(models.SoftwareLicense.id)).filter(models.SoftwareLicense.status == item.name).scalar() or 0
    if usage_count > 0:
        raise HTTPException(status_code=400, detail=f"사용중인 기준정보입니다. 사용 수: {usage_count}")

    db.delete(item)
    db.commit()


def update_reference_name(db: Session, model_cls, item_id: int, name: str):
    item = db.query(model_cls).filter(model_cls.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    normalized = name.strip()
    if not normalized:
        raise HTTPException(status_code=400, detail="name is required")
    item.name = normalized
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="동일한 이름이 이미 존재합니다.") from None
    db.refresh(item)
    item.usage_count = 0
    return item


def update_asset_type_name(db: Session, item_id: int, name: str):
    item = db.query(models.AssetTypeRef).filter(models.AssetTypeRef.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    normalized = name.strip().lower()
    if not normalized:
        raise HTTPException(status_code=400, detail="name is required")
    old_name = item.name
    item.name = normalized
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="동일한 이름이 이미 존재합니다.") from None
    if old_name != normalized:
        db.query(models.Asset).filter(models.Asset.asset_type == old_name).update({models.Asset.asset_type: normalized})
    db.commit()
    db.refresh(item)
    item.usage_count = db.query(func.count(models.Asset.id)).filter(models.Asset.asset_type == item.name).scalar() or 0
    return item


def update_asset_status_ref(db: Session, item_id: int, payload: schemas.AssetStatusUpdate):
    item = db.query(models.AssetStatusRef).filter(models.AssetStatusRef.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    old_name = item.name
    old_system_key = item.system_key
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        item.usage_count = db.query(func.count(models.Asset.id)).filter(models.Asset.status == item.name).scalar() or 0
        return item

    if "name" in updates:
        normalized = str(updates["name"] or "").strip()
        if not normalized:
            raise HTTPException(status_code=400, detail="name is required")
        item.name = normalized
    if "description" in updates:
        item.description = _normalize_optional_text(updates["description"])
    if "system_key" in updates:
        item.system_key = _canonical_asset_status_system_key(updates["system_key"])
    elif "name" in updates and (not old_system_key or old_system_key == _inferred_asset_status_system_key(old_name)):
        item.system_key = _inferred_asset_status_system_key(item.name)
    if "badge_tone" in updates:
        item.badge_tone = str(updates["badge_tone"] or "").strip() or _asset_status_badge_tone_from_system_key(item.system_key)
    elif "name" in updates and (not str(item.badge_tone or "").strip()):
        item.badge_tone = _asset_status_badge_tone_from_system_key(item.system_key)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="동일한 이름이 이미 존재합니다.") from None
    if old_name != item.name:
        db.query(models.Asset).filter(models.Asset.status == old_name).update({models.Asset.status: item.name})
    db.commit()
    db.refresh(item)
    item.usage_count = db.query(func.count(models.Asset.id)).filter(models.Asset.status == item.name).scalar() or 0
    return item


def update_renewal_cycle_name(db: Session, item_id: int, name: str):
    item = db.query(models.RenewalCycleRef).filter(models.RenewalCycleRef.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    normalized = name.strip()
    if not normalized:
        raise HTTPException(status_code=400, detail="name is required")
    old_name = item.name
    item.name = normalized
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="동일한 이름이 이미 존재합니다.") from None
    if old_name != normalized:
        db.query(models.Asset).filter(models.Asset.renewal_cycle == old_name).update({models.Asset.renewal_cycle: normalized})
    db.commit()
    db.refresh(item)
    item.usage_count = db.query(func.count(models.Asset.id)).filter(models.Asset.renewal_cycle == item.name).scalar() or 0
    return item


def update_license_status_name(db: Session, item_id: int, name: str):
    item = db.query(models.LicenseStatusRef).filter(models.LicenseStatusRef.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    normalized = name.strip()
    if not normalized:
        raise HTTPException(status_code=400, detail="name is required")
    old_name = item.name
    item.name = normalized
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="동일한 이름이 이미 존재합니다.") from None
    if old_name != normalized:
        db.query(models.SoftwareLicense).filter(models.SoftwareLicense.status == old_name).update(
            {models.SoftwareLicense.status: normalized}
        )
    db.commit()
    db.refresh(item)
    item.usage_count = db.query(func.count(models.SoftwareLicense.id)).filter(models.SoftwareLicense.status == item.name).scalar() or 0
    return item


def update_license_status_style(db: Session, item_id: int, badge_tone: str):
    item = db.query(models.LicenseStatusRef).filter(models.LicenseStatusRef.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    item.badge_tone = badge_tone
    db.commit()
    db.refresh(item)
    item.usage_count = db.query(func.count(models.SoftwareLicense.id)).filter(models.SoftwareLicense.status == item.name).scalar() or 0
    return item


def reorder_reference(db: Session, model_cls, ids: list[int]):
    if not ids:
        raise HTTPException(status_code=400, detail="ids is required")

    existing = db.query(model_cls.id).filter(model_cls.id.in_(ids)).all()
    existing_ids = {row[0] for row in existing}
    missing = [item_id for item_id in ids if item_id not in existing_ids]
    if missing:
        raise HTTPException(status_code=404, detail=f"not found ids: {missing}")

    for order, item_id in enumerate(ids, start=1):
        db.query(model_cls).filter(model_cls.id == item_id).update({model_cls.sort_order: order})
    db.commit()


def _asset_field_definition_query(db: Session):
    return (
        db.query(models.AssetFieldDefinition)
        .options(selectinload(models.AssetFieldDefinition.aliases))
        .order_by(models.AssetFieldDefinition.sort_order.asc(), models.AssetFieldDefinition.id.asc())
    )


def _normalize_asset_field_definition_strings(payload_data: dict):
    for field in ("field_key", "label", "description", "section_key", "column_name", "meta_key", "options_source_key"):
        if field in payload_data:
            payload_data[field] = _normalize_optional_text(payload_data[field])


def _prepare_asset_field_definition_storage(payload_data: dict, *, field_key: str):
    storage_kind = str(payload_data.get("storage_kind") or "meta").strip()
    if storage_kind == "column":
        column_name = _normalize_optional_text(payload_data.get("column_name")) or field_key
        if column_name not in ASSET_FIELD_ALLOWED_COLUMN_NAMES:
            raise HTTPException(status_code=400, detail="지원하지 않는 자산 컬럼입니다.")
        payload_data["column_name"] = column_name
        payload_data["meta_key"] = None
        return

    meta_key = _normalize_optional_text(payload_data.get("meta_key")) or field_key
    if not meta_key:
        raise HTTPException(status_code=400, detail="meta_key is required")
    payload_data["meta_key"] = meta_key
    payload_data["column_name"] = None


def _validate_asset_field_definition_storage_uniqueness(
    db: Session,
    *,
    storage_kind: str,
    column_name: str | None,
    meta_key: str | None,
    exclude_id: int | None = None,
):
    query = db.query(models.AssetFieldDefinition)
    if exclude_id is not None:
        query = query.filter(models.AssetFieldDefinition.id != exclude_id)
    if storage_kind == "column":
        existing = query.filter(
            models.AssetFieldDefinition.storage_kind == "column",
            models.AssetFieldDefinition.column_name == column_name,
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail="동일한 자산 컬럼을 사용하는 필드가 이미 존재합니다.")
        return

    existing = query.filter(
        models.AssetFieldDefinition.storage_kind == "meta",
        models.AssetFieldDefinition.meta_key == meta_key,
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="동일한 메타 키를 사용하는 필드가 이미 존재합니다.")


def ensure_default_asset_field_definitions(db: Session) -> int:
    created = 0
    existing_by_key = {row.field_key: row for row in db.query(models.AssetFieldDefinition).all()}

    for order, definition in enumerate(DEFAULT_ASSET_FIELD_DEFINITIONS, start=1):
        if definition["field_key"] in existing_by_key:
            continue
        row = models.AssetFieldDefinition(
            **definition,
            is_system=True,
            sort_order=order,
        )
        db.add(row)
        db.flush()
        existing_by_key[row.field_key] = row
        created += 1

    existing_aliases = {
        (row.field_definition_id, row.alias, row.source)
        for row in db.query(models.AssetFieldAlias.field_definition_id, models.AssetFieldAlias.alias, models.AssetFieldAlias.source).all()
    }
    for field_key, aliases in DEFAULT_ASSET_FIELD_ALIASES.items():
        definition = existing_by_key.get(field_key)
        if not definition:
            continue
        for order, alias in enumerate(aliases, start=1):
            normalized_alias = _normalize_optional_text(alias)
            if not normalized_alias:
                continue
            identity = (definition.id, normalized_alias, "excel")
            if identity in existing_aliases:
                continue
            db.add(
                models.AssetFieldAlias(
                    field_definition_id=definition.id,
                    alias=normalized_alias,
                    source="excel",
                    sort_order=order,
                )
            )
            existing_aliases.add(identity)

    if created or existing_aliases:
        db.commit()
    return created


def list_asset_field_definitions(db: Session, *, include_inactive: bool = True):
    query = _asset_field_definition_query(db)
    if not include_inactive:
        query = query.filter(models.AssetFieldDefinition.is_active.is_(True))
    return query.all()


def create_asset_field_definition(db: Session, payload: schemas.AssetFieldDefinitionCreate):
    payload_data = payload.model_dump(exclude_none=True)
    _normalize_asset_field_definition_strings(payload_data)
    field_key = str(payload_data.get("field_key") or "").strip()
    label = str(payload_data.get("label") or "").strip()
    section_key = str(payload_data.get("section_key") or "").strip() or "general"
    if not field_key:
        raise HTTPException(status_code=400, detail="field_key is required")
    if not label:
        raise HTTPException(status_code=400, detail="label is required")
    payload_data["field_key"] = field_key
    payload_data["label"] = label
    payload_data["section_key"] = section_key
    _prepare_asset_field_definition_storage(payload_data, field_key=field_key)
    _validate_asset_field_definition_storage_uniqueness(
        db,
        storage_kind=str(payload_data.get("storage_kind") or "meta"),
        column_name=payload_data.get("column_name"),
        meta_key=payload_data.get("meta_key"),
    )

    entity = models.AssetFieldDefinition(
        **payload_data,
        is_system=False,
        sort_order=_next_sort_order(db, models.AssetFieldDefinition),
    )
    db.add(entity)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="동일한 field_key가 이미 존재합니다.") from None
    return _asset_field_definition_query(db).filter(models.AssetFieldDefinition.id == entity.id).first()


def update_asset_field_definition(db: Session, field_definition_id: int, payload: schemas.AssetFieldDefinitionUpdate):
    entity = _asset_field_definition_query(db).filter(models.AssetFieldDefinition.id == field_definition_id).first()
    if not entity:
        raise HTTPException(status_code=404, detail="Field definition not found")

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return entity
    _normalize_asset_field_definition_strings(updates)

    if "label" in updates:
        label = str(updates.get("label") or "").strip()
        if not label:
            raise HTTPException(status_code=400, detail="label is required")
        updates["label"] = label
    if "section_key" in updates:
        section_key = str(updates.get("section_key") or "").strip()
        if not section_key:
            raise HTTPException(status_code=400, detail="section_key is required")
        updates["section_key"] = section_key

    if {"storage_kind", "column_name", "meta_key"} & set(updates):
        storage_payload = {
            "storage_kind": updates.get("storage_kind", entity.storage_kind),
            "column_name": updates.get("column_name", entity.column_name),
            "meta_key": updates.get("meta_key", entity.meta_key),
        }
        _prepare_asset_field_definition_storage(storage_payload, field_key=entity.field_key)
        _validate_asset_field_definition_storage_uniqueness(
            db,
            storage_kind=str(storage_payload.get("storage_kind") or entity.storage_kind),
            column_name=storage_payload.get("column_name"),
            meta_key=storage_payload.get("meta_key"),
            exclude_id=entity.id,
        )
        updates.update(storage_payload)

    for key, value in updates.items():
        setattr(entity, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="자산 필드 정의 저장 중 중복 값이 발생했습니다.") from None
    return _asset_field_definition_query(db).filter(models.AssetFieldDefinition.id == entity.id).first()


def create_asset(db: Session, payload: schemas.AssetCreate):
    payload_data = payload.model_dump(exclude_none=True)
    _require_trimmed_text(payload_data, "asset_tag", "자산태그는 비워둘 수 없습니다.")
    _require_trimmed_text(payload_data, "name", "자산명은 비워둘 수 없습니다.")
    _normalize_trimmed_optional_text(
        payload_data,
        "fixed_asset_number",
        "asset_type",
        "asset_ownership",
        "ownership_name",
        "hostname",
        "operating_ip",
        "other_ip",
        "manufacturer",
        "maintenance_company",
        "serial_number",
        "model_number",
        "license_plan",
        "renewal_cycle",
        "status",
    )
    asset_type_name = (payload.asset_type or "").strip()
    if not asset_type_name:
        default_asset_type = db.query(models.AssetTypeRef).order_by(models.AssetTypeRef.sort_order.asc(), models.AssetTypeRef.id.asc()).first()
        if not default_asset_type:
            raise HTTPException(status_code=400, detail="기준정보에 등록된 자산 유형이 없습니다.")
        asset_type_name = default_asset_type.name
    status_name = (payload.status or "").strip()
    if not status_name:
        default_asset_status = (
            db.query(models.AssetStatusRef).order_by(models.AssetStatusRef.sort_order.asc(), models.AssetStatusRef.id.asc()).first()
        )
        if not default_asset_status:
            raise HTTPException(status_code=400, detail="기준정보에 등록된 자산 상태가 없습니다.")
        status_name = default_asset_status.name

    asset_type_ref = db.query(models.AssetTypeRef).filter(models.AssetTypeRef.name == asset_type_name).first()
    if not asset_type_ref:
        raise HTTPException(status_code=400, detail="기준정보에 등록된 자산 유형만 선택할 수 있습니다.")
    asset_status_ref = db.query(models.AssetStatusRef).filter(models.AssetStatusRef.name == status_name).first()
    if not asset_status_ref:
        raise HTTPException(status_code=400, detail="기준정보에 등록된 자산 상태만 선택할 수 있습니다.")
    if payload.renewal_cycle:
        renewal_cycle_ref = db.query(models.RenewalCycleRef).filter(models.RenewalCycleRef.name == payload.renewal_cycle).first()
        if not renewal_cycle_ref:
            raise HTTPException(status_code=400, detail="기준정보에 등록된 갱신주기만 선택할 수 있습니다.")
    if payload.work_group_id is not None:
        work_group_ref = db.query(models.WorkGroup).filter(models.WorkGroup.id == payload.work_group_id).first()
        if not work_group_ref:
            raise HTTPException(status_code=400, detail="기준정보에 등록된 업무그룹만 선택할 수 있습니다.")
    payload_data["asset_type"] = asset_type_name
    payload_data["status"] = status_name
    _validate_asset_reference_values(db, payload_data)
    payload_data = _sync_asset_payload_normalized_fields(payload_data)
    _validate_asset_create_field_definitions(db, payload_data)
    entity = models.Asset(**payload_data)
    db.add(entity)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="중복된 자산태그이거나 유효하지 않은 값입니다.") from None
    db.refresh(entity)
    return entity


def _validate_asset_reference_values(db: Session, payload: dict):
    if "category_id" in payload and payload["category_id"] is not None:
        category_ref = db.query(models.Category).filter(models.Category.id == payload["category_id"]).first()
        if not category_ref:
            raise HTTPException(status_code=400, detail="기준정보에 등록된 카테고리만 선택할 수 있습니다.")
    if "asset_type" in payload and payload["asset_type"] is not None:
        asset_type_ref = db.query(models.AssetTypeRef).filter(models.AssetTypeRef.name == payload["asset_type"]).first()
        if not asset_type_ref:
            raise HTTPException(status_code=400, detail="기준정보에 등록된 자산 유형만 선택할 수 있습니다.")
    if "status" in payload and payload["status"] is not None:
        asset_status_ref = db.query(models.AssetStatusRef).filter(models.AssetStatusRef.name == payload["status"]).first()
        if not asset_status_ref:
            raise HTTPException(status_code=400, detail="기준정보에 등록된 자산 상태만 선택할 수 있습니다.")
    if "renewal_cycle" in payload and payload["renewal_cycle"]:
        renewal_cycle_ref = db.query(models.RenewalCycleRef).filter(models.RenewalCycleRef.name == payload["renewal_cycle"]).first()
        if not renewal_cycle_ref:
            raise HTTPException(status_code=400, detail="기준정보에 등록된 갱신주기만 선택할 수 있습니다.")
    if "work_group_id" in payload and payload["work_group_id"] is not None:
        work_group_ref = db.query(models.WorkGroup).filter(models.WorkGroup.id == payload["work_group_id"]).first()
        if not work_group_ref:
            raise HTTPException(status_code=400, detail="기준정보에 등록된 업무그룹만 선택할 수 있습니다.")
    if "vendor_id" in payload and payload["vendor_id"] is not None:
        vendor_ref = db.query(models.Vendor).filter(models.Vendor.id == payload["vendor_id"]).first()
        if not vendor_ref:
            raise HTTPException(status_code=400, detail="기준정보에 등록된 벤더만 선택할 수 있습니다.")
    if "location_id" in payload and payload["location_id"] is not None:
        location_ref = db.query(models.Location).filter(models.Location.id == payload["location_id"]).first()
        if not location_ref:
            raise HTTPException(status_code=400, detail="기준정보에 등록된 위치만 선택할 수 있습니다.")
    if "stock_type_id" in payload and payload["stock_type_id"] is not None:
        stock_type_ref = db.query(models.StockType).filter(models.StockType.id == payload["stock_type_id"]).first()
        if not stock_type_ref:
            raise HTTPException(status_code=400, detail="기준정보에 등록된 재고 형태만 선택할 수 있습니다.")


def _normalize_reference_lookup_name(value: str | None) -> str:
    return (
        str(value or "")
        .strip()
        .lower()
        .replace("_", "")
        .replace("-", "")
        .replace("(", "")
        .replace(")", "")
        .replace(" ", "")
    )


def _asset_reference_option_names(
    db: Session,
    options_source: str,
    options_source_key: str | None,
    cache: dict[tuple[str, str], set[str] | None],
) -> set[str] | None:
    cache_key = (str(options_source or "").strip(), str(options_source_key or "").strip())
    if cache_key in cache:
        return cache[cache_key]

    option_source = cache_key[0]
    if not option_source or option_source == "none":
        cache[cache_key] = None
        return None

    query_map = {
        "asset_types": models.AssetTypeRef.name,
        "asset_statuses": models.AssetStatusRef.name,
        "renewal_cycles": models.RenewalCycleRef.name,
        "categories": models.Category.name,
        "vendors": models.Vendor.name,
        "locations": models.Location.name,
        "work_groups": models.WorkGroup.name,
        "stock_types": models.StockType.name,
    }
    lookup_column = query_map.get(option_source)
    if lookup_column is not None:
        cache[cache_key] = {row[0] for row in db.query(lookup_column).all()}
        return cache[cache_key]

    if option_source != "custom_reference_items":
        cache[cache_key] = None
        return None

    target = _normalize_reference_lookup_name(options_source_key)
    if not target:
        cache[cache_key] = None
        return None

    tabs = (
        db.query(models.CustomReferenceTab)
        .order_by(models.CustomReferenceTab.sort_order.asc(), models.CustomReferenceTab.id.asc())
        .all()
    )
    matched_tabs: list[models.CustomReferenceTab] = []
    for tab in tabs:
        if _normalize_reference_lookup_name(tab.name) == target:
            matched_tabs.append(tab)
    for tab in tabs:
        normalized_tab_name = _normalize_reference_lookup_name(tab.name)
        if not normalized_tab_name or tab in matched_tabs:
            continue
        if normalized_tab_name in target or target in normalized_tab_name:
            matched_tabs.append(tab)
    if not matched_tabs:
        cache[cache_key] = None
        return None

    cache[cache_key] = {
        row[0]
        for row in db.query(models.CustomReferenceItem.name)
        .filter(models.CustomReferenceItem.tab_id.in_([tab.id for tab in matched_tabs]))
        .all()
    }
    return cache[cache_key]


def _asset_field_definition_value(field_definition: models.AssetFieldDefinition, payload: dict):
    if field_definition.storage_kind == "meta":
        asset_meta = payload.get("asset_meta")
        if not isinstance(asset_meta, dict):
            return None
        meta_key = str(field_definition.meta_key or field_definition.field_key or "").strip()
        return _normalize_optional_text(asset_meta.get(meta_key))

    column_name = str(field_definition.column_name or field_definition.field_key or "").strip()
    if not column_name or column_name not in payload:
        return None
    raw_value = payload.get(column_name)
    if raw_value is None or isinstance(raw_value, str):
        return _normalize_optional_text(raw_value)
    return raw_value


def _validate_asset_create_field_definitions(db: Session, payload: dict):
    field_definitions = (
        db.query(models.AssetFieldDefinition)
        .filter(models.AssetFieldDefinition.is_active.is_(True))
        .order_by(models.AssetFieldDefinition.sort_order.asc(), models.AssetFieldDefinition.id.asc())
        .all()
    )
    option_cache: dict[tuple[str, str], set[str] | None] = {}

    for field_definition in field_definitions:
        value = _asset_field_definition_value(field_definition, payload)
        if field_definition.is_required and (value is None or value == ""):
            raise HTTPException(status_code=400, detail=f"{field_definition.label}은(는) 필수 입력입니다.")

        if value is None or value == "" or field_definition.options_source == "none":
            continue

        should_validate_reference_name = field_definition.storage_kind == "meta" or (
            field_definition.column_name in {"ownership_name", "asset_type", "status", "renewal_cycle"}
        )
        if not should_validate_reference_name or not isinstance(value, str):
            continue

        allowed_names = _asset_reference_option_names(
            db,
            field_definition.options_source,
            field_definition.options_source_key,
            option_cache,
        )
        if allowed_names is None or value in allowed_names:
            continue
        raise HTTPException(status_code=400, detail=f"기준정보에 등록된 {field_definition.label}만 선택할 수 있습니다.")


def _ordered_asset_status_refs(db: Session) -> list[models.AssetStatusRef]:
    return db.query(models.AssetStatusRef).order_by(models.AssetStatusRef.sort_order.asc(), models.AssetStatusRef.id.asc()).all()


def _asset_status_name_for_system_key(db: Session, *system_keys: str) -> str | None:
    candidates = {str(key or "").strip() for key in system_keys if str(key or "").strip()}
    rows = _ordered_asset_status_refs(db)
    for row in rows:
        if _asset_status_effective_system_key(row) in candidates:
            return row.name
    return rows[0].name if rows else None


def _asset_status_names_for_system_keys(db: Session, *system_keys: str) -> set[str]:
    candidates = {str(key or "").strip() for key in system_keys if str(key or "").strip()}
    matched: set[str] = set()
    for row in _ordered_asset_status_refs(db):
        if _asset_status_effective_system_key(row) in candidates:
            matched.add(row.name)
    return matched


def _asset_status_system_key_for_name(db: Session, name: str | None) -> str | None:
    normalized_name = str(name or "").strip()
    if not normalized_name:
        return None
    row = db.query(models.AssetStatusRef).filter(models.AssetStatusRef.name == normalized_name).first()
    if row:
        return _asset_status_effective_system_key(row)
    return _inferred_asset_status_system_key(normalized_name)


def _serialize_asset_field_value(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _collect_asset_changes(asset: models.Asset, payload: dict) -> dict[str, dict[str, object]]:
    changes: dict[str, dict[str, object]] = {}
    for field, new_value in payload.items():
        if not hasattr(asset, field):
            continue
        old_value = getattr(asset, field)
        if old_value != new_value:
            changes[field] = {
                "label": ASSET_FIELD_LABELS.get(field, field),
                "from": _serialize_asset_field_value(old_value),
                "to": _serialize_asset_field_value(new_value),
            }
    return changes


def _make_asset_history_change(label: str, from_value=None, to_value=None) -> dict[str, object]:
    return {
        "label": label,
        "from": _serialize_asset_field_value(from_value),
        "to": _serialize_asset_field_value(to_value),
    }


def _save_asset_history(
    db: Session,
    asset_id: int,
    changes: dict[str, dict[str, object]],
    *,
    event_type: str = "update",
    changed_by: str | None = None,
    source: str | None = None,
    comment: str | None = None,
    request_id: str | None = None,
    changed_summary: str | None = None,
):
    if not changes:
        return
    summary = changed_summary
    if not summary:
        labels = [str(change.get("label") or "").strip() for change in changes.values() if str(change.get("label") or "").strip()]
        summary = ", ".join(labels[:6])
        if len(labels) > 6:
            summary += f" 외 {len(labels) - 6}건"
    db.add(
        models.AssetHistory(
            asset_id=asset_id,
            event_type=event_type,
            changed_by=changed_by,
            source=source,
            comment=comment,
            request_id=request_id,
            changed_summary=summary,
            changed_fields=json.dumps(changes, ensure_ascii=False),
        )
    )


def update_asset(
    db: Session,
    asset_id: int,
    payload: schemas.AssetUpdate,
    *,
    changed_by: str | None = None,
    source: str | None = None,
    request_id: str | None = None,
):
    asset = get_asset_or_404(db, asset_id)
    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        return asset

    if "asset_tag" in update_data and not str(update_data["asset_tag"]).strip():
        raise HTTPException(status_code=400, detail="자산태그는 비워둘 수 없습니다.")
    if "name" in update_data and not str(update_data["name"]).strip():
        raise HTTPException(status_code=400, detail="자산명은 비워둘 수 없습니다.")
    if "asset_tag" in update_data:
        update_data["asset_tag"] = str(update_data["asset_tag"]).strip()
    if "name" in update_data:
        update_data["name"] = str(update_data["name"]).strip()
    _normalize_trimmed_optional_text(
        update_data,
        "fixed_asset_number",
        "asset_type",
        "asset_ownership",
        "ownership_name",
        "hostname",
        "operating_ip",
        "other_ip",
        "manufacturer",
        "maintenance_company",
        "serial_number",
        "model_number",
        "license_plan",
        "renewal_cycle",
        "status",
    )

    _validate_asset_reference_values(db, update_data)
    update_data = _sync_asset_payload_normalized_fields(update_data, existing_asset=asset)
    changes = _collect_asset_changes(asset, update_data)
    if not changes:
        return asset

    for field, value in update_data.items():
        setattr(asset, field, value)
    _save_asset_history(
        db,
        asset.id,
        changes,
        event_type="update",
        changed_by=changed_by,
        source=source,
        request_id=request_id,
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="중복된 자산태그이거나 유효하지 않은 값입니다.") from None
    db.refresh(asset)
    return asset


def _asset_list_base_query(db: Session):
    return (
        db.query(models.Asset)
        .outerjoin(models.Category, models.Asset.category_id == models.Category.id)
        .outerjoin(models.Vendor, models.Asset.vendor_id == models.Vendor.id)
        .outerjoin(models.Location, models.Asset.location_id == models.Location.id)
        .outerjoin(models.WorkGroup, models.Asset.work_group_id == models.WorkGroup.id)
        .outerjoin(models.StockType, models.Asset.stock_type_id == models.StockType.id)
    )


def _apply_asset_list_filters(
    query,
    *,
    status: str | None = None,
    category_id: int | None = None,
    vendor_id: int | None = None,
    location_id: int | None = None,
    work_group_id: int | None = None,
    stock_type_id: int | None = None,
    asset_type: str | None = None,
    query_text: str | None = None,
    note_filters: list[tuple[str, str]] | None = None,
):
    if status:
        query = query.filter(models.Asset.status == status)
    if category_id:
        query = query.filter(models.Asset.category_id == category_id)
    if vendor_id:
        query = query.filter(models.Asset.vendor_id == vendor_id)
    if location_id:
        query = query.filter(models.Asset.location_id == location_id)
    if work_group_id:
        query = query.filter(models.Asset.work_group_id == work_group_id)
    if stock_type_id:
        query = query.filter(models.Asset.stock_type_id == stock_type_id)
    if asset_type:
        query = query.filter(models.Asset.asset_type == asset_type)
    if query_text:
        pattern = f"%{query_text.strip()}%"
        query = query.filter(
            or_(
                models.Asset.asset_tag.ilike(pattern),
                models.Asset.fixed_asset_number.ilike(pattern),
                models.Asset.name.ilike(pattern),
                models.Asset.asset_type.ilike(pattern),
                models.Asset.asset_ownership.ilike(pattern),
                models.Asset.ownership_name.ilike(pattern),
                models.Asset.hostname.ilike(pattern),
                models.Asset.operating_ip.ilike(pattern),
                models.Asset.other_ip.ilike(pattern),
                models.Asset.manufacturer.ilike(pattern),
                models.Asset.maintenance_company.ilike(pattern),
                models.Asset.serial_number.ilike(pattern),
                models.Asset.model_number.ilike(pattern),
                models.Asset.license_plan.ilike(pattern),
                models.Asset.renewal_cycle.ilike(pattern),
                models.Asset.notes.ilike(pattern),
                models.Category.name.ilike(pattern),
                models.Vendor.name.ilike(pattern),
                models.Location.name.ilike(pattern),
                models.WorkGroup.name.ilike(pattern),
                models.StockType.name.ilike(pattern),
            )
        )
    if note_filters:
        for key, value in note_filters:
            key_norm = str(key or "").strip()
            value_norm = str(value or "").strip()
            if not key_norm or not value_norm:
                continue
            query = query.filter(_asset_note_filter_condition(key_norm, value_norm))
    return query


def _asset_sortable_columns():
    return {
        "id": models.Asset.id,
        "fixed_asset_number": models.Asset.fixed_asset_number,
        "asset_tag": models.Asset.asset_tag,
        "name": models.Asset.name,
        "serial_number": models.Asset.serial_number,
        "model_number": models.Asset.model_number,
        "asset_type": models.Asset.asset_type,
        "status": models.Asset.status,
        "category": models.Category.name,
        "vendor": models.Vendor.name,
        "ownership_ref": models.Asset.ownership_name,
        "asset_ownership": models.Asset.asset_ownership,
        "location": models.Location.name,
        "work_group": models.WorkGroup.name,
        "stock_type": models.StockType.name,
        "purchase_date": models.Asset.purchase_date,
        "purchase_cost": models.Asset.purchase_cost,
        "contract_end_date": models.Asset.contract_end_date,
        "created_at": models.Asset.created_at,
    }


def _apply_asset_sort(query, sort_by: str = "id", sort_order: str = "desc"):
    sortable_columns = _asset_sortable_columns()
    sort_column = sortable_columns.get(sort_by, models.Asset.id)
    if sort_order == "asc":
        return query.order_by(asc(sort_column), asc(models.Asset.id))
    return query.order_by(desc(sort_column), desc(models.Asset.id))


def list_assets(
    db: Session,
    status: str | None = None,
    category_id: int | None = None,
    vendor_id: int | None = None,
    location_id: int | None = None,
    work_group_id: int | None = None,
    stock_type_id: int | None = None,
    asset_type: str | None = None,
    query_text: str | None = None,
    sort_by: str = "id",
    sort_order: str = "desc",
    note_filters: list[tuple[str, str]] | None = None,
    limit: int | None = None,
    offset: int | None = None,
):
    query = _apply_asset_list_filters(
        _asset_list_base_query(db),
        status=status,
        category_id=category_id,
        vendor_id=vendor_id,
        location_id=location_id,
        work_group_id=work_group_id,
        stock_type_id=stock_type_id,
        asset_type=asset_type,
        query_text=query_text,
        note_filters=note_filters,
    )
    ordered = _apply_asset_sort(query, sort_by=sort_by, sort_order=sort_order)
    if offset is not None and int(offset) > 0:
        ordered = ordered.offset(int(offset))
    if limit is not None:
        ordered = ordered.limit(max(1, int(limit)))
    return ordered.all()


def list_assets_paginated(
    db: Session,
    status: str | None = None,
    category_id: int | None = None,
    vendor_id: int | None = None,
    location_id: int | None = None,
    work_group_id: int | None = None,
    stock_type_id: int | None = None,
    asset_type: str | None = None,
    query_text: str | None = None,
    sort_by: str = "id",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 50,
    note_filters: list[tuple[str, str]] | None = None,
) -> tuple[int, list[models.Asset]]:
    query = _apply_asset_list_filters(
        _asset_list_base_query(db),
        status=status,
        category_id=category_id,
        vendor_id=vendor_id,
        location_id=location_id,
        work_group_id=work_group_id,
        stock_type_id=stock_type_id,
        asset_type=asset_type,
        query_text=query_text,
        note_filters=note_filters,
    )
    total = query.count()
    safe_page = max(1, int(page or 1))
    safe_size = min(200, max(10, int(page_size or 50)))
    offset = (safe_page - 1) * safe_size
    items = _apply_asset_sort(query, sort_by=sort_by, sort_order=sort_order).offset(offset).limit(safe_size).all()
    return total, items


def get_asset_or_404(db: Session, asset_id: int):
    entity = db.query(models.Asset).filter(models.Asset.id == asset_id).first()
    if not entity:
        raise HTTPException(status_code=404, detail="Asset not found")
    return entity


def update_asset_memo(
    db: Session,
    asset_id: int,
    notes: str | None,
    *,
    changed_by: str | None = None,
    source: str | None = None,
    request_id: str | None = None,
):
    asset = get_asset_or_404(db, asset_id)
    normalized = notes.strip() if isinstance(notes, str) else None
    if normalized == "":
        normalized = None
    next_meta = dict(asset.asset_meta or {}) if isinstance(asset.asset_meta, dict) else {}
    if normalized:
        next_meta["메모"] = normalized
    else:
        next_meta.pop("메모", None)
    normalized_meta = next_meta or None
    normalized_notes = _notes_from_asset_meta(normalized_meta, normalized)
    update_data = _sync_asset_payload_normalized_fields(
        {"notes": normalized_notes, "asset_meta": normalized_meta},
        existing_asset=asset,
    )
    changes = _collect_asset_changes(asset, update_data)
    for field, value in update_data.items():
        setattr(asset, field, value)
    _save_asset_history(
        db,
        asset.id,
        changes,
        event_type="memo_update",
        changed_by=changed_by,
        source=source,
        comment="자산 메모 수정",
        request_id=request_id,
        changed_summary="메모 수정",
    )
    db.commit()
    db.refresh(asset)
    return asset


def delete_asset(db: Session, asset_id: int):
    asset = get_asset_or_404(db, asset_id)
    try:
        db.delete(asset)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to delete asset", extra={"asset_id": asset_id})
        raise HTTPException(status_code=500, detail="자산 삭제 중 DB 오류가 발생했습니다.") from exc


def list_asset_histories(db: Session, asset_id: int):
    get_asset_or_404(db, asset_id)
    rows = (
        db.query(models.AssetHistory)
        .filter(models.AssetHistory.asset_id == asset_id)
        .order_by(models.AssetHistory.changed_at.desc(), models.AssetHistory.id.desc())
        .all()
    )
    results = []
    for row in rows:
        try:
            parsed = json.loads(row.changed_fields)
        except json.JSONDecodeError:
            parsed = {}
        results.append(
            schemas.AssetHistoryRead(
                id=row.id,
                asset_id=row.asset_id,
                changed_at=row.changed_at,
                event_type=row.event_type,
                changed_by=row.changed_by,
                source=row.source,
                comment=row.comment,
                request_id=row.request_id,
                changed_summary=row.changed_summary,
                changes=parsed,
            )
        )
    return results


def assign_asset(
    db: Session,
    asset_id: int,
    payload: schemas.AssignmentCreate,
    *,
    changed_by: str | None = None,
    source: str | None = None,
    request_id: str | None = None,
):
    asset = get_asset_or_404(db, asset_id)
    active_assignment = (
        db.query(models.Assignment.id)
        .filter(models.Assignment.asset_id == asset.id, models.Assignment.checkin_at.is_(None))
        .first()
    )
    if active_assignment:
        raise HTTPException(status_code=400, detail="이미 반출 중인 자산입니다. 먼저 반납 처리하세요.")
    if _asset_status_system_key_for_name(db, asset.status) in {"retired", "disposed"}:
        raise HTTPException(status_code=400, detail="Retired or disposed asset cannot be assigned")
    assign_status = _asset_status_name_for_system_key(db, "assigned")
    if not assign_status:
        raise HTTPException(status_code=400, detail="자산상태 기준정보가 없습니다. 먼저 기준정보를 등록하세요.")

    previous_status = asset.status
    assignment = models.Assignment(asset_id=asset.id, **payload.model_dump())
    asset.status = assign_status
    db.add(assignment)
    assign_changes = {
        "status": _make_asset_history_change("상태", previous_status, assign_status),
        "assignee_name": _make_asset_history_change("사용자", None, payload.assignee_name),
    }
    if payload.assignee_email:
        assign_changes["assignee_email"] = _make_asset_history_change("이메일", None, payload.assignee_email)
    if payload.department:
        assign_changes["department"] = _make_asset_history_change("부서", None, payload.department)
    if payload.purpose:
        assign_changes["purpose"] = _make_asset_history_change("사용용도", None, payload.purpose)
    comment_parts = [payload.assignee_name]
    if payload.department:
        comment_parts.append(payload.department)
    if payload.purpose:
        comment_parts.append(payload.purpose)
    _save_asset_history(
        db,
        asset.id,
        assign_changes,
        event_type="assign",
        changed_by=changed_by,
        source=source,
        comment=" / ".join(comment_parts),
        request_id=request_id,
        changed_summary="자산 반출",
    )
    db.commit()
    db.refresh(assignment)
    return assignment


def checkin_asset(
    db: Session,
    asset_id: int,
    *,
    changed_by: str | None = None,
    source: str | None = None,
    request_id: str | None = None,
):
    asset = get_asset_or_404(db, asset_id)
    assignment = (
        db.query(models.Assignment)
        .filter(models.Assignment.asset_id == asset.id, models.Assignment.checkin_at.is_(None))
        .order_by(models.Assignment.checkout_at.desc())
        .first()
    )
    if not assignment:
        raise HTTPException(status_code=400, detail="No active assignment found")
    checkin_status = _asset_status_name_for_system_key(db, "in_stock")
    if not checkin_status:
        raise HTTPException(status_code=400, detail="자산상태 기준정보가 없습니다. 먼저 기준정보를 등록하세요.")

    previous_status = asset.status
    assignment.checkin_at = datetime.now(timezone.utc)
    asset.status = checkin_status
    checkin_changes = {
        "status": _make_asset_history_change("상태", previous_status, checkin_status),
        "checkin_at": _make_asset_history_change("반납일시", None, assignment.checkin_at),
    }
    if assignment.assignee_name:
        checkin_changes["assignee_name"] = _make_asset_history_change("사용자", assignment.assignee_name, None)
    _save_asset_history(
        db,
        asset.id,
        checkin_changes,
        event_type="checkin",
        changed_by=changed_by,
        source=source,
        comment=assignment.assignee_name or "반납 처리",
        request_id=request_id,
        changed_summary="자산 반납",
    )
    db.commit()
    db.refresh(assignment)
    return assignment


def create_license(
    db: Session,
    payload: schemas.LicenseCreate,
    *,
    changed_by: str | None = None,
    source: str | None = None,
    request_id: str | None = None,
):
    payload_data = payload.model_dump()
    _require_trimmed_text(payload_data, "software_name", "소프트웨어명은 비워둘 수 없습니다.")
    _require_trimmed_text(payload_data, "license_key", "라이선스 키는 비워둘 수 없습니다.")
    _normalize_trimmed_optional_text(payload_data, "vendor_name", "status")
    requested_status = (payload_data.get("status") or "").strip()
    if payload.seats_used > payload.seats_total:
        raise HTTPException(status_code=400, detail="seats_used cannot exceed seats_total")
    if not requested_status:
        default_status = (
            db.query(models.LicenseStatusRef).order_by(models.LicenseStatusRef.sort_order.asc(), models.LicenseStatusRef.id.asc()).first()
        )
        if not default_status:
            raise HTTPException(status_code=400, detail="라이선스 상태 기준정보가 없습니다. 먼저 기준정보를 등록하세요.")
        requested_status = default_status.name
    status_ref = db.query(models.LicenseStatusRef).filter(models.LicenseStatusRef.name == requested_status).first()
    if not status_ref:
        raise HTTPException(status_code=400, detail="기준정보에 등록된 라이선스 상태만 선택할 수 있습니다.")
    payload_data["status"] = requested_status
    entity = models.SoftwareLicense(**payload_data)
    db.add(entity)
    db.flush()
    _save_license_history(
        db,
        entity.id,
        {},
        event_type="create",
        changed_by=changed_by,
        source=source,
        comment="라이선스 등록",
        request_id=request_id,
        changed_summary="라이선스 등록",
    )
    db.commit()
    db.refresh(entity)
    return entity


def list_licenses(
    db: Session,
    query_text: str | None = None,
    status: str | None = None,
    sort_by: str = "id",
    sort_order: str = "desc",
):
    query = db.query(models.SoftwareLicense)
    if status:
        query = query.filter(models.SoftwareLicense.status == status)
    if query_text:
        pattern = f"%{query_text.strip()}%"
        query = query.filter(
            or_(
                models.SoftwareLicense.software_name.ilike(pattern),
                models.SoftwareLicense.license_key.ilike(pattern),
                models.SoftwareLicense.vendor_name.ilike(pattern),
                models.SoftwareLicense.notes.ilike(pattern),
            )
        )
    sortable_columns = {
        "id": models.SoftwareLicense.id,
        "software_name": models.SoftwareLicense.software_name,
        "vendor_name": models.SoftwareLicense.vendor_name,
        "seats_total": models.SoftwareLicense.seats_total,
        "seats_used": models.SoftwareLicense.seats_used,
        "purchase_date": models.SoftwareLicense.purchase_date,
        "contract_end_date": models.SoftwareLicense.contract_end_date,
        "renewal_date": models.SoftwareLicense.renewal_date,
        "status": models.SoftwareLicense.status,
    }
    sort_column = sortable_columns.get(sort_by, models.SoftwareLicense.id)
    order_clause = asc(sort_column) if sort_order == "asc" else desc(sort_column)
    return query.order_by(order_clause, models.SoftwareLicense.id.desc()).all()


def get_license_or_404(db: Session, license_id: int):
    entity = db.query(models.SoftwareLicense).filter(models.SoftwareLicense.id == license_id).first()
    if not entity:
        raise HTTPException(status_code=404, detail="License not found")
    return entity


def update_license_memo(
    db: Session,
    license_id: int,
    notes: str | None,
    *,
    changed_by: str | None = None,
    source: str | None = None,
    request_id: str | None = None,
):
    license_item = get_license_or_404(db, license_id)
    normalized = notes.strip() if isinstance(notes, str) else None
    if normalized == "":
        normalized = None
    changes = _collect_license_changes(license_item, {"notes": normalized})
    license_item.notes = normalized
    _save_license_history(
        db,
        license_item.id,
        changes,
        event_type="memo_update",
        changed_by=changed_by,
        source=source,
        comment="라이선스 메모 수정",
        request_id=request_id,
        changed_summary="메모 수정",
    )
    db.commit()
    db.refresh(license_item)
    return license_item


def _collect_license_changes(license_item: models.SoftwareLicense, payload: dict) -> dict[str, dict[str, object]]:
    changes: dict[str, dict[str, object]] = {}
    for field, new_value in payload.items():
        if not hasattr(license_item, field):
            continue
        old_value = getattr(license_item, field)
        if old_value != new_value:
            changes[field] = {
                "label": LICENSE_FIELD_LABELS.get(field, field),
                "from": _serialize_asset_field_value(old_value),
                "to": _serialize_asset_field_value(new_value),
            }
    return changes


def _save_license_history(
    db: Session,
    license_id: int,
    changes: dict[str, dict[str, object]],
    *,
    event_type: str = "update",
    changed_by: str | None = None,
    source: str | None = None,
    comment: str | None = None,
    request_id: str | None = None,
    changed_summary: str | None = None,
):
    if not changes and not changed_summary and not comment:
        return
    labels = [change["label"] for change in changes.values()]
    summary = changed_summary
    if not summary:
        summary = ", ".join(labels[:6])
        if len(labels) > 6:
            summary += f" 외 {len(labels) - 6}건"
    db.add(
        models.SoftwareLicenseHistory(
            license_id=license_id,
            event_type=event_type,
            changed_by=changed_by,
            source=source,
            comment=comment,
            request_id=request_id,
            changed_summary=summary,
            changed_fields=json.dumps(changes, ensure_ascii=False),
        )
    )


def update_license(
    db: Session,
    license_id: int,
    payload: schemas.LicenseUpdate,
    *,
    changed_by: str | None = None,
    source: str | None = None,
    request_id: str | None = None,
):
    license_item = get_license_or_404(db, license_id)
    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        return license_item

    if "software_name" in update_data and not str(update_data["software_name"]).strip():
        raise HTTPException(status_code=400, detail="소프트웨어명은 비워둘 수 없습니다.")
    if "license_key" in update_data and not str(update_data["license_key"]).strip():
        raise HTTPException(status_code=400, detail="라이선스 키는 비워둘 수 없습니다.")
    if "software_name" in update_data:
        update_data["software_name"] = str(update_data["software_name"]).strip()
    if "license_key" in update_data:
        update_data["license_key"] = str(update_data["license_key"]).strip()
    _normalize_trimmed_optional_text(update_data, "vendor_name", "status")

    next_total = update_data.get("seats_total", license_item.seats_total)
    next_used = update_data.get("seats_used", license_item.seats_used)
    if next_used > next_total:
        raise HTTPException(status_code=400, detail="사용 라이선스 수량은 총 라이선스 수량보다 클 수 없습니다.")
    if "status" in update_data and update_data["status"] is not None:
        status_ref = db.query(models.LicenseStatusRef).filter(models.LicenseStatusRef.name == update_data["status"]).first()
        if not status_ref:
            raise HTTPException(status_code=400, detail="기준정보에 등록된 라이선스 상태만 선택할 수 있습니다.")

    changes = _collect_license_changes(license_item, update_data)
    if not changes:
        return license_item

    for field, value in update_data.items():
        setattr(license_item, field, value)
    _save_license_history(
        db,
        license_item.id,
        changes,
        event_type="update",
        changed_by=changed_by,
        source=source,
        request_id=request_id,
    )
    db.commit()
    db.refresh(license_item)
    return license_item


def list_license_histories(db: Session, license_id: int):
    get_license_or_404(db, license_id)
    rows = (
        db.query(models.SoftwareLicenseHistory)
        .filter(models.SoftwareLicenseHistory.license_id == license_id)
        .order_by(models.SoftwareLicenseHistory.changed_at.desc(), models.SoftwareLicenseHistory.id.desc())
        .all()
    )
    results = []
    for row in rows:
        try:
            parsed = json.loads(row.changed_fields)
        except json.JSONDecodeError:
            parsed = {}
        results.append(
            schemas.LicenseHistoryRead(
                id=row.id,
                license_id=row.license_id,
                changed_at=row.changed_at,
                event_type=row.event_type,
                changed_by=row.changed_by,
                source=row.source,
                comment=row.comment,
                request_id=row.request_id,
                changed_summary=row.changed_summary,
                changes=parsed,
            )
        )
    return results


def _normalize_text(value: object) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None


def _parse_excel_date(value: object) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        candidate = value.strip()
        if not candidate:
            return None
        for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
            try:
                return datetime.strptime(candidate, fmt).date()
            except ValueError:
                continue
    raise ValueError("유효한 날짜 형식이 아닙니다. 예: 2026-02-08")


def _parse_asset_status(value: object, status_name_by_system_key: dict[str, str] | None = None) -> str | None:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    system_key = _canonical_asset_status_system_key(raw)
    if system_key and status_name_by_system_key and status_name_by_system_key.get(system_key):
        return status_name_by_system_key[system_key]
    return raw


def _parse_asset_type(value: object, default_asset_type: str | None = None) -> str:
    if value is None:
        return default_asset_type or ""
    raw = str(value).strip()
    normalized = raw.lower()
    if not normalized:
        return default_asset_type or ""
    type_alias = {
        "hardware": "하드웨어",
        "software": "소프트웨어",
        "subscription": "서브스크립션",
        "other": "기타",
        "하드웨어": "하드웨어",
        "소프트웨어": "소프트웨어",
        "서브스크립션": "서브스크립션",
        "구독": "서브스크립션",
        "기타": "기타",
    }
    return type_alias.get(normalized, raw)


def _parse_license_status(value: object) -> str | None:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    normalized = raw.lower()
    status_map = {
        "active": "사용중",
        "expired": "만료",
        "사용중": "사용중",
        "만료": "만료",
    }
    if normalized in status_map:
        return status_map[normalized]
    return raw


def _get_or_create_by_name(db: Session, model_cls, name: str | None):
    if not name:
        return None
    found = db.query(model_cls).filter(model_cls.name == name).first()
    if found:
        return found.id
    entity = model_cls(name=name)
    db.add(entity)
    db.flush()
    return entity.id


def import_assets_from_excel(
    db: Session,
    file_bytes: bytes,
    replace_existing: bool = False,
    dry_run: bool = False,
    sheet_name: str | None = None,
) -> schemas.AssetExcelImportResult:
    workbook = _load_excel_workbook_or_400(file_bytes)
    target_sheet = (sheet_name or "").strip()
    if target_sheet:
        if target_sheet not in workbook.sheetnames:
            raise HTTPException(status_code=400, detail=f"선택한 시트를 찾을 수 없습니다: {target_sheet}")
        sheet = workbook[target_sheet]
    else:
        sheet = workbook.active
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        raise HTTPException(status_code=400, detail="엑셀 파일이 비어 있습니다.")

    raw_headers = [str(col).strip() if col is not None else "" for col in rows[0]]

    def _normalize_header_name(value: str | None) -> str:
        return "".join(str(value or "").split()).lower()

    normalized_header_to_index: dict[str, int] = {}
    for idx, header in enumerate(raw_headers):
        key = _normalize_header_name(header)
        if key and key not in normalized_header_to_index:
            normalized_header_to_index[key] = idx
    header_aliases = {
        "asset_tag": ["asset_tag", "자산태그"],
        "name": ["name", "자산명"],
        "asset_type": ["asset_type", "자산유형"],
        "stock_type_name": ["stock_type_name", "재고형태명", "재고 형태"],
        "serial_number": ["serial_number", "시리얼번호"],
        "model_number": ["model_number", "모델번호"],
        "license_plan": ["license_plan", "라이선스/플랜"],
        "purchase_date": ["purchase_date", "구매일"],
        "purchase_cost": ["purchase_cost", "구매금액"],
        "warranty_expiry": ["warranty_expiry", "보증만료일"],
        "contract_start_date": ["contract_start_date", "계약시작일"],
        "contract_end_date": ["contract_end_date", "계약종료일"],
        "renewal_cycle": ["renewal_cycle", "갱신주기"],
        "status": ["status", "상태"],
        "category_name": ["category_name", "카테고리명"],
        "ownership_name": ["ownership_name", "자산소유권"],
        "location_name": ["location_name", "위치명"],
        "work_group_name": ["work_group_name", "업무그룹명", "업무그룹"],
        "notes": ["notes", "비고"],
    }
    s2b_header_aliases = {
        "asset_tag": ["관리번호"],
        "fixed_asset_number": ["고정자산번호"],
        "name": ["자산명", "모델명"],
        "asset_type": ["자산유형", "자산분류"],
        "stock_type_name": ["수량기준"],
        "serial_number": ["시리얼"],
        "model_number": ["모델명"],
        "purchase_date": ["도입일\n(무상시작)", "도입일(무상시작)"],
        "purchase_cost": ["도입금액"],
        "warranty_expiry": ["EOS예정일"],
        "contract_start_date": ["유상 시작일"],
        "contract_end_date": ["유상 종료"],
        "renewal_cycle": ["임차"],
        "status": ["자산상태"],
        "category_name": ["자산분류"],
        "ownership_name": ["자산소유권"],
        "location_name": ["위치"],
        "work_group_name": ["업무그룹"],
    }

    is_s2b_layout = (
        _normalize_header_name("자산유형") in normalized_header_to_index
        and _normalize_header_name("자산명") in normalized_header_to_index
        and (
            _normalize_header_name("관리번호") in normalized_header_to_index
            or _normalize_header_name("고정자산번호") in normalized_header_to_index
        )
    )
    active_header_aliases = s2b_header_aliases if is_s2b_layout else header_aliases
    header_index: dict[str, int] = {}
    for canonical, aliases in active_header_aliases.items():
        for alias in aliases:
            found_index = normalized_header_to_index.get(_normalize_header_name(alias))
            if found_index is not None:
                header_index[canonical] = found_index
                break

    required_headers = ["asset_tag", "name"] if not is_s2b_layout else []
    missing = [required for required in required_headers if required not in header_index]
    if missing:
        raise HTTPException(status_code=400, detail=f"필수 컬럼 누락: {', '.join(missing)}")
    errors: list[str] = []
    warnings: list[str] = []
    existing_tags = set() if replace_existing else {row[0] for row in db.query(models.Asset.asset_tag).all()}
    asset_type_rows = db.query(models.AssetTypeRef.name).order_by(models.AssetTypeRef.sort_order.asc(), models.AssetTypeRef.id.asc()).all()
    valid_asset_types = {row[0] for row in asset_type_rows}
    valid_asset_types_lower = {name.lower(): name for name in valid_asset_types}
    valid_asset_type_candidates = list(valid_asset_types_lower.keys())
    default_asset_type = asset_type_rows[0][0] if asset_type_rows else None
    status_rows = _ordered_asset_status_refs(db)
    valid_statuses = {row.name for row in status_rows}
    valid_statuses_lower = {name.lower(): name for name in valid_statuses}
    default_status = status_rows[0].name if status_rows else None
    status_name_by_system_key: dict[str, str] = {}
    for row in status_rows:
        system_key = _asset_status_effective_system_key(row)
        if system_key and system_key not in status_name_by_system_key:
            status_name_by_system_key[system_key] = row.name
    renewal_rows = (
        db.query(models.RenewalCycleRef.name).order_by(models.RenewalCycleRef.sort_order.asc(), models.RenewalCycleRef.id.asc()).all()
    )
    valid_renewal_cycles = {row[0] for row in renewal_rows}
    valid_renewal_cycles_lower = {name.lower(): name for name in valid_renewal_cycles}
    prepared_assets: list[models.Asset] = []
    ownership_note_key = "자산소유권"
    ownership_tab = None
    custom_tabs = db.query(models.CustomReferenceTab).order_by(models.CustomReferenceTab.sort_order.asc(), models.CustomReferenceTab.id.asc()).all()
    for preferred_name in ("자산소유권", "소유권", "벤더"):
        preferred_key = _normalize_header_name(preferred_name)
        ownership_tab = next((tab for tab in custom_tabs if _normalize_header_name(tab.name) == preferred_key), None)
        if ownership_tab:
            ownership_note_key = ownership_tab.name
            break
    ownership_items_lower: dict[str, str] = {}
    if ownership_tab:
        for row in db.query(models.CustomReferenceItem.name).filter(models.CustomReferenceItem.tab_id == ownership_tab.id).all():
            item_name = _normalize_text(row[0])
            if item_name:
                ownership_items_lower[item_name.lower()] = item_name
    ownership_next_sort_order = 1
    if ownership_tab:
        ownership_next_sort_order = (
            db.query(func.max(models.CustomReferenceItem.sort_order))
            .filter(models.CustomReferenceItem.tab_id == ownership_tab.id)
            .scalar()
            or 0
        ) + 1

    try:
        for line_no, row in enumerate(rows[1:], start=2):
            if row is None or all(cell is None or str(cell).strip() == "" for cell in row):
                continue

            def col(name: str):
                i = header_index.get(name)
                return row[i] if i is not None and i < len(row) else None

            fixed_asset_number = _normalize_text(col("fixed_asset_number")) if is_s2b_layout else None
            management_number = _normalize_text(col("asset_tag"))
            asset_tag = management_number or fixed_asset_number
            if is_s2b_layout and not asset_tag:
                asset_tag = f"OUTSRC-{line_no:05d}"
                warnings.append(f"{line_no}행: 관리번호/고정자산번호 공란 -> {asset_tag} 자동 생성")
            name = _normalize_text(col("name"))
            if not name and is_s2b_layout:
                model_fallback = _normalize_text(col("model_number"))
                if model_fallback:
                    name = model_fallback
                    warnings.append(f"{line_no}행: 자산명 공란 -> 모델명({model_fallback})으로 보정")
                elif str(_normalize_text(col("asset_type")) or "").lower() == "pc":
                    name = "PC"
                    warnings.append(f"{line_no}행: 자산명 공란(PC 유형) -> PC로 보정")

            if not asset_tag or not name:
                errors.append(f"{line_no}행: asset_tag 또는 name 누락")
                continue
            if asset_tag in existing_tags:
                base_tag = asset_tag
                suffix = 1
                while asset_tag in existing_tags:
                    suffix += 1
                    asset_tag = f"{base_tag}-DUP{suffix}"
                warnings.append(f"{line_no}행: 중복 asset_tag({base_tag}) -> {asset_tag}로 자동 변경")

            try:
                purchase_cost_raw = col("purchase_cost")
                if purchase_cost_raw in (None, ""):
                    purchase_cost = None
                else:
                    purchase_cost = float(str(purchase_cost_raw).replace(",", ""))
                parsed_status = _parse_asset_status(col("status"), status_name_by_system_key=status_name_by_system_key) or default_status
                if not parsed_status:
                    raise ValueError("자산 상태 기준정보가 없습니다. 기준정보를 먼저 등록하세요.")
                if parsed_status not in valid_statuses:
                    parsed_status_lower = parsed_status.lower()
                    if parsed_status_lower in valid_statuses_lower:
                        parsed_status = valid_statuses_lower[parsed_status_lower]
                        warnings.append(f"{line_no}행: 자산 상태 대소문자/표기 보정 -> {parsed_status}")
                    else:
                        raise ValueError(f"등록되지 않은 자산 상태입니다: {parsed_status}")
                parsed_asset_type = _parse_asset_type(col("asset_type"), default_asset_type=default_asset_type)
                if not parsed_asset_type:
                    raise ValueError("자산 유형 기준정보가 없습니다. 기준정보를 먼저 등록하세요.")
                if parsed_asset_type not in valid_asset_types:
                    parsed_asset_type_lower = parsed_asset_type.lower()
                    if parsed_asset_type_lower in valid_asset_types_lower:
                        parsed_asset_type = valid_asset_types_lower[parsed_asset_type_lower]
                        warnings.append(f"{line_no}행: 자산 유형 대소문자/표기 보정 -> {parsed_asset_type}")
                    else:
                        matches = get_close_matches(parsed_asset_type_lower, valid_asset_type_candidates, n=1, cutoff=0.72)
                        if matches:
                            parsed_asset_type = valid_asset_types_lower[matches[0]]
                            warnings.append(f"{line_no}행: 자산 유형 유사매칭 보정 -> {parsed_asset_type}")
                        else:
                            raise ValueError(f"등록되지 않은 자산 유형입니다: {parsed_asset_type}")
                parsed_renewal_cycle = _normalize_text(col("renewal_cycle"))
                if parsed_renewal_cycle and parsed_renewal_cycle not in valid_renewal_cycles:
                    parsed_renewal_cycle_lower = parsed_renewal_cycle.lower()
                    if parsed_renewal_cycle_lower in valid_renewal_cycles_lower:
                        parsed_renewal_cycle = valid_renewal_cycles_lower[parsed_renewal_cycle_lower]
                        warnings.append(f"{line_no}행: 갱신주기 대소문자/표기 보정 -> {parsed_renewal_cycle}")
                    else:
                        raise ValueError(f"등록되지 않은 갱신주기입니다: {parsed_renewal_cycle}")

                notes = _normalize_text(col("notes"))
                ownership_name = _normalize_text(col("ownership_name"))
                if ownership_name and ownership_tab:
                    canonical_ownership = ownership_items_lower.get(ownership_name.lower())
                    if not canonical_ownership:
                        canonical_ownership = ownership_name
                        ownership_items_lower[canonical_ownership.lower()] = canonical_ownership
                        db.add(
                            models.CustomReferenceItem(
                                tab_id=ownership_tab.id,
                                name=canonical_ownership,
                                sort_order=ownership_next_sort_order,
                            )
                        )
                        ownership_next_sort_order += 1
                        warnings.append(f"{line_no}행: 자산소유권 기준정보 자동 추가 -> {canonical_ownership}")
                    ownership_name = canonical_ownership
                s2b_parts = []
                if is_s2b_layout:
                    s2b_note_labels = {
                        "번호": "번호",
                        "인터넷접점\n대상여부": "인터넷접점대상여부",
                        "자산소유": "자산소유",
                        "자산소유권": ownership_note_key,
                        "HOSTNAME": "HOSTNAME",
                        "업무그룹": "업무그룹",
                        "운영IP": "운영IP",
                        "기타IP": "기타IP",
                        "수량": "수량",
                        "공제회담당": "공제회담당",
                        "유지관리담당": "유지관리담당",
                        "유지보수상태": "유지보수상태",
                        "상세위치": "상세위치",
                        "RACK": "RACK",
                        "제작사": "제작사",
                        "도입사업명": "도입사업명",
                        "OS": "OS",
                        "SW Version": "SW Version",
                        "CPU Model": "CPU Model",
                        "CPU코어": "CPU코어",
                        "메모리\n(최대)": "메모리(최대)",
                        "메모리\n(사용)": "메모리(사용)",
                        "메모리\n(최대뱅크)": "메모리(최대뱅크)",
                        "메모리\n(사용뱅크)": "메모리(사용뱅크)",
                        "디스크\n(최대)": "디스크(최대)",
                        "디스크\n(사용)": "디스크(사용)",
                        "NIC1IP": "NIC1IP",
                        "VIP1": "VIP1",
                        "MACHINE\nTYPE": "MACHINE TYPE",
                        "비고": "비고",
                        "담당엔지니어": "담당엔지니어",
                        "유지관리업체": "유지관리업체",
                        "사용용도": "사용용도",
                    }
                    if fixed_asset_number:
                        s2b_parts.append(f"고정자산번호: {fixed_asset_number}")
                    for header_name, label in s2b_note_labels.items():
                        index = normalized_header_to_index.get(_normalize_header_name(header_name))
                        if index is not None:
                            val = row[index] if index < len(row) else None
                            normalized = _normalize_text(val)
                            if normalized:
                                s2b_parts.append(f"{label}: {normalized}")
                if s2b_parts:
                    notes = " | ".join(s2b_parts)
                if ownership_name:
                    note_map, _ = _parse_structured_notes(notes)
                    if not note_map.get(ownership_note_key):
                        notes = f"{notes} | {ownership_note_key}: {ownership_name}" if notes else f"{ownership_note_key}: {ownership_name}"
                asset_meta = _normalize_asset_meta(None, notes)

                purchase_date = _parse_excel_date(col("purchase_date"))
                contract_start_date = _parse_excel_date(col("contract_start_date"))
                contract_end_date = _parse_excel_date(col("contract_end_date"))
                try:
                    warranty_expiry = _parse_excel_date(col("warranty_expiry"))
                except ValueError:
                    if is_s2b_layout:
                        warranty_expiry = date(2026, 12, 6)
                        warnings.append(f"{line_no}행: EOS예정일 형식 오류 -> 2026-12-06으로 보정")
                    else:
                        raise

                asset_payload = _sync_asset_payload_normalized_fields(
                    {
                        "asset_tag": asset_tag,
                        "fixed_asset_number": fixed_asset_number,
                        "name": name,
                        "asset_type": parsed_asset_type,
                        "ownership_name": ownership_name,
                        "serial_number": _normalize_text(col("serial_number")),
                        "model_number": _normalize_text(col("model_number")),
                        "license_plan": _normalize_text(col("license_plan")),
                        "purchase_date": purchase_date,
                        "purchase_cost": purchase_cost,
                        "warranty_expiry": warranty_expiry,
                        "contract_start_date": contract_start_date,
                        "contract_end_date": contract_end_date,
                        "renewal_cycle": parsed_renewal_cycle,
                        "status": parsed_status,
                        "notes": notes,
                        "asset_meta": asset_meta,
                        "category_id": _get_or_create_by_name(db, models.Category, _normalize_text(col("category_name"))),
                        "vendor_id": None,
                        "location_id": _get_or_create_by_name(db, models.Location, _normalize_text(col("location_name"))),
                        "work_group_id": _get_or_create_by_name(db, models.WorkGroup, _normalize_text(col("work_group_name"))),
                        "stock_type_id": _get_or_create_by_name(db, models.StockType, _normalize_text(col("stock_type_name"))),
                    }
                )
                asset = models.Asset(**asset_payload)
                prepared_assets.append(asset)
                existing_tags.add(asset_tag)
            except HTTPException as exc:
                detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
                errors.append(f"{line_no}행: {detail}")
            except (ValueError, TypeError) as exc:
                errors.append(f"{line_no}행: {exc}")

        if errors:
            db.rollback()
            return schemas.AssetExcelImportResult(
                imported_count=0,
                skipped_count=0,
                errors=errors[:200],
                warnings=warnings[:200],
            )
        if dry_run:
            db.rollback()
        else:
            if replace_existing:
                db.query(models.Assignment).delete(synchronize_session=False)
                db.query(models.AssetHistory).delete(synchronize_session=False)
                db.query(models.Asset).delete(synchronize_session=False)
                db.flush()
            for asset in prepared_assets:
                db.add(asset)
            db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to import assets from excel")
        raise HTTPException(status_code=500, detail="자산 엑셀 처리 중 DB 오류가 발생했습니다.") from exc

    return schemas.AssetExcelImportResult(
        imported_count=len(prepared_assets),
        skipped_count=0,
        errors=[],
        warnings=warnings[:200],
    )


def import_licenses_from_excel(db: Session, file_bytes: bytes) -> schemas.LicenseExcelImportResult:
    workbook = _load_excel_workbook_or_400(file_bytes)
    sheet = workbook.active
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        raise HTTPException(status_code=400, detail="엑셀 파일이 비어 있습니다.")

    raw_headers = [str(col).strip() if col is not None else "" for col in rows[0]]
    header_aliases = {
        "software_name": ["software_name", "소프트웨어명"],
        "license_key": ["license_key", "라이선스키", "라이선스 키"],
        "seats_total": ["seats_total", "총라이선스수량", "총 라이선스 수량"],
        "seats_used": ["seats_used", "사용라이선스수량", "사용 라이선스 수량"],
        "vendor_name": ["vendor_name", "벤더명"],
        "purchase_date": ["purchase_date", "구입일"],
        "purchase_cost": ["purchase_cost", "구매금액"],
        "contract_start_date": ["contract_start_date", "계약시작일"],
        "contract_end_date": ["contract_end_date", "계약종료일"],
        "renewal_date": ["renewal_date", "갱신일"],
        "status": ["status", "상태"],
        "notes": ["notes", "메모", "비고"],
    }
    header_index: dict[str, int] = {}
    for canonical, aliases in header_aliases.items():
        for alias in aliases:
            if alias in raw_headers:
                header_index[canonical] = raw_headers.index(alias)
                break

    required_headers = ["software_name", "license_key", "seats_total"]
    missing = [required for required in required_headers if required not in header_index]
    if missing:
        raise HTTPException(status_code=400, detail=f"필수 컬럼 누락: {', '.join(missing)}")

    imported_count = 0
    skipped_count = 0
    errors: list[str] = []
    existing_keys = {row[0] for row in db.query(models.SoftwareLicense.license_key).all()}
    license_status_rows = (
        db.query(models.LicenseStatusRef.name)
        .order_by(models.LicenseStatusRef.sort_order.asc(), models.LicenseStatusRef.id.asc())
        .all()
    )
    valid_license_statuses = {row[0] for row in license_status_rows}
    default_license_status = license_status_rows[0][0] if license_status_rows else None

    def col(row, name: str):
        i = header_index.get(name)
        return row[i] if i is not None and i < len(row) else None

    try:
        for line_no, row in enumerate(rows[1:], start=2):
            if row is None or all(cell is None or str(cell).strip() == "" for cell in row):
                continue

            software_name = _normalize_text(col(row, "software_name"))
            license_key = _normalize_text(col(row, "license_key"))
            if not software_name or not license_key:
                skipped_count += 1
                errors.append(f"{line_no}행: 소프트웨어명 또는 라이선스 키 누락")
                continue
            if license_key in existing_keys:
                skipped_count += 1
                errors.append(f"{line_no}행: 중복 라이선스 키({license_key})")
                continue

            try:
                seats_total_raw = col(row, "seats_total")
                seats_total = int(seats_total_raw) if seats_total_raw not in (None, "") else 0
                if seats_total <= 0:
                    raise ValueError("총 라이선스 수량은 1 이상이어야 합니다.")
                seats_used_raw = col(row, "seats_used")
                seats_used = int(seats_used_raw) if seats_used_raw not in (None, "") else 0
                if seats_used < 0:
                    raise ValueError("사용 라이선스 수량은 0 이상이어야 합니다.")
                if seats_used > seats_total:
                    raise ValueError("사용 라이선스 수량은 총 라이선스 수량보다 클 수 없습니다.")

                purchase_cost_raw = col(row, "purchase_cost")
                purchase_cost = float(purchase_cost_raw) if purchase_cost_raw not in (None, "") else None

                parsed_status = _parse_license_status(col(row, "status")) or default_license_status
                if not parsed_status:
                    raise ValueError("라이선스 상태 기준정보가 없습니다. 기준정보에서 상태를 먼저 등록하세요.")
                if parsed_status not in valid_license_statuses:
                    raise ValueError(f"등록되지 않은 라이선스 상태입니다: {parsed_status}")

                entity = models.SoftwareLicense(
                    software_name=software_name,
                    license_key=license_key,
                    seats_total=seats_total,
                    seats_used=seats_used,
                    vendor_name=_normalize_text(col(row, "vendor_name")),
                    purchase_date=_parse_excel_date(col(row, "purchase_date")),
                    purchase_cost=purchase_cost,
                    contract_start_date=_parse_excel_date(col(row, "contract_start_date")),
                    contract_end_date=_parse_excel_date(col(row, "contract_end_date")),
                    renewal_date=_parse_excel_date(col(row, "renewal_date")),
                    status=parsed_status,
                    notes=_normalize_text(col(row, "notes")),
                )
                db.add(entity)
                existing_keys.add(license_key)
                imported_count += 1
            except (ValueError, TypeError) as exc:
                skipped_count += 1
                errors.append(f"{line_no}행: {exc}")
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise

    return schemas.LicenseExcelImportResult(
        imported_count=imported_count,
        skipped_count=skipped_count,
        errors=errors[:30],
    )


def dashboard_summary(db: Session) -> schemas.DashboardSummary:
    total_assets = db.query(func.count(models.Asset.id)).scalar() or 0

    def count_by_status_names(status_names: set[str]) -> int:
        if not status_names:
            return 0
        return db.query(func.count(models.Asset.id)).filter(models.Asset.status.in_(status_names)).scalar() or 0

    assigned_aliases = _asset_status_names_for_system_keys(db, "assigned")
    in_stock_aliases = _asset_status_names_for_system_keys(db, "in_stock")
    maintenance_aliases = _asset_status_names_for_system_keys(db, "maintenance")
    retired_aliases = _asset_status_names_for_system_keys(db, "retired", "disposed")

    in_30_days = date.today() + timedelta(days=30)
    expiring_licenses = (
        db.query(func.count(models.SoftwareLicense.id))
        .filter(models.SoftwareLicense.renewal_date.is_not(None))
        .filter(models.SoftwareLicense.renewal_date <= in_30_days)
        .scalar()
        or 0
    )

    return schemas.DashboardSummary(
        total_assets=total_assets,
        assigned_assets=count_by_status_names(assigned_aliases),
        in_stock_assets=count_by_status_names(in_stock_aliases),
        maintenance_assets=count_by_status_names(maintenance_aliases),
        retired_assets=count_by_status_names(retired_aliases),
        expiring_licenses_30d=expiring_licenses,
    )


def _shift_month(base_month: date, delta: int) -> date:
    total = (base_month.year * 12) + (base_month.month - 1) + delta
    year = total // 12
    month = (total % 12) + 1
    return date(year, month, 1)


def _dashboard_meta_value(asset: models.Asset, *keys: str) -> str | None:
    attribute_by_label = {
        "고정자산번호": "fixed_asset_number",
        "자산번호": "fixed_asset_number",
        "자산소유": "asset_ownership",
        "자산소유권": "ownership_name",
        "소유권": "ownership_name",
        "벤더": "ownership_name",
        "HOSTNAME": "hostname",
        "운영IP": "operating_ip",
        "기타IP": "other_ip",
        "제작사": "manufacturer",
        "유지관리업체": "maintenance_company",
    }
    for key in keys:
        attr_name = attribute_by_label.get(key)
        if not attr_name:
            continue
        value = _normalize_optional_text(getattr(asset, attr_name, None))
        if value:
            return value
    if isinstance(asset.asset_meta, dict):
        for key in keys:
            value = str(asset.asset_meta.get(key) or "").strip()
            if value:
                return value
    note_map, _ = _parse_structured_notes(asset.notes)
    for key in keys:
        value = str(note_map.get(key) or "").strip()
        if value:
            return value
    return None


def _dashboard_has_ownership(asset: models.Asset) -> bool:
    if _normalize_optional_text(asset.asset_ownership):
        return True
    if _normalize_optional_text(asset.ownership_name):
        return True
    return _dashboard_meta_value(asset, "자산소유", "자산소유권", "소유권", "벤더") is not None


def _dashboard_rate(count: int, total: int) -> int:
    if total <= 0:
        return 0
    return round((count / total) * 100)


def _dashboard_risk_weight_values(risk_weights: dict[str, int] | None) -> dict[str, int]:
    defaults = {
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
    merged = dict(defaults)
    if not isinstance(risk_weights, dict):
        return merged
    for key, default in defaults.items():
        try:
            merged[key] = max(0, min(100, int(risk_weights.get(key, default))))
        except (TypeError, ValueError):
            merged[key] = default
    return merged


def dashboard_monitor(db: Session, risk_weights: dict[str, int] | None = None) -> schemas.DashboardMonitor:
    summary = dashboard_summary(db)
    weights = _dashboard_risk_weight_values(risk_weights)

    status_count = func.count(models.Asset.id).label("cnt")
    status_rows = (
        db.query(models.AssetStatusRef, status_count)
        .outerjoin(models.Asset, models.Asset.status == models.AssetStatusRef.name)
        .group_by(models.AssetStatusRef.id)
        .order_by(models.AssetStatusRef.sort_order.asc(), models.AssetStatusRef.id.asc())
        .all()
    )
    status_distribution = [
        schemas.DashboardCountItem(
            key=row.name,
            label=row.name,
            count=cnt,
            tone=_asset_status_effective_badge_tone(row),
        )
        for row, cnt in status_rows
    ]

    type_count = func.count(models.Asset.id).label("cnt")
    type_rows = (
        db.query(models.AssetTypeRef.name, type_count)
        .outerjoin(models.Asset, models.Asset.asset_type == models.AssetTypeRef.name)
        .group_by(models.AssetTypeRef.id)
        .order_by(models.AssetTypeRef.sort_order.asc(), models.AssetTypeRef.id.asc())
        .all()
    )
    asset_type_distribution = [
        schemas.DashboardCountItem(key=name, label=name, count=cnt) for name, cnt in type_rows
    ]

    category_count = func.count(models.Asset.id).label("cnt")
    top_categories_rows = (
        db.query(models.Category.name, category_count)
        .join(models.Asset, models.Asset.category_id == models.Category.id)
        .group_by(models.Category.id)
        .order_by(desc(category_count))
        .limit(5)
        .all()
    )
    top_categories = [schemas.DashboardCountItem(key=name, label=name, count=cnt) for name, cnt in top_categories_rows]

    location_count = func.count(models.Asset.id).label("cnt")
    top_locations_rows = (
        db.query(models.Location.name, location_count)
        .join(models.Asset, models.Asset.location_id == models.Location.id)
        .group_by(models.Location.id)
        .order_by(desc(location_count))
        .limit(5)
        .all()
    )
    top_locations = [schemas.DashboardCountItem(key=name, label=name, count=cnt) for name, cnt in top_locations_rows]

    due_limit = date.today() + timedelta(days=60)
    due_items: list[schemas.DashboardDueItem] = []

    warranty_rows = (
        db.query(models.Asset.name, models.Asset.warranty_expiry)
        .filter(models.Asset.warranty_expiry.is_not(None))
        .filter(models.Asset.warranty_expiry <= due_limit)
        .all()
    )
    for name, due_date in warranty_rows:
        if due_date is None:
            continue
        due_items.append(
            schemas.DashboardDueItem(
                due_type="warranty",
                name=name,
                due_date=due_date,
                days_left=(due_date - date.today()).days,
            )
        )

    contract_rows = (
        db.query(models.Asset.name, models.Asset.contract_end_date)
        .filter(models.Asset.contract_end_date.is_not(None))
        .filter(models.Asset.contract_end_date <= due_limit)
        .all()
    )
    for name, due_date in contract_rows:
        if due_date is None:
            continue
        due_items.append(
            schemas.DashboardDueItem(
                due_type="contract",
                name=name,
                due_date=due_date,
                days_left=(due_date - date.today()).days,
            )
        )

    license_rows = (
        db.query(models.SoftwareLicense.software_name, models.SoftwareLicense.renewal_date)
        .filter(models.SoftwareLicense.renewal_date.is_not(None))
        .filter(models.SoftwareLicense.renewal_date <= due_limit)
        .all()
    )
    for name, due_date in license_rows:
        if due_date is None:
            continue
        due_items.append(
            schemas.DashboardDueItem(
                due_type="license",
                name=name,
                due_date=due_date,
                days_left=(due_date - date.today()).days,
            )
        )

    overdue_due_items = sum(1 for item in due_items if item.days_left < 0)
    due_in_30_days = sum(1 for item in due_items if 0 <= item.days_left <= 30)
    due_after_30_days = sum(1 for item in due_items if item.days_left > 30)
    due_soon = sorted(due_items, key=lambda item: (item.days_left, item.due_date))[:12]

    month_start = date.today().replace(day=1)
    month_keys = [_shift_month(month_start, -i) for i in range(5, -1, -1)]
    month_counts = {m.strftime("%Y-%m"): 0 for m in month_keys}
    oldest = month_keys[0]
    created_rows = db.query(models.Asset.created_at).filter(models.Asset.created_at >= oldest).all()
    for (created_at,) in created_rows:
        key = created_at.strftime("%Y-%m")
        if key in month_counts:
            month_counts[key] += 1
    monthly_registrations = [schemas.DashboardMonthlyPoint(month=key, count=month_counts[key]) for key in month_counts]

    assets = (
        db.query(models.Asset)
        .order_by(models.Asset.created_at.desc(), models.Asset.id.desc())
        .all()
    )
    total_assets = len(assets)
    today = date.today()
    in_30_days = today + timedelta(days=30)
    in_90_days = today + timedelta(days=90)

    with_location = 0
    with_work_group = 0
    with_contract_end = 0
    with_warranty = 0
    with_serial = 0
    with_ownership = 0
    missing_critical = 0
    contracts_due_90d = 0
    eos_due_90d = 0
    recent_assets_30d = 0
    total_purchase_age_days = 0
    assets_with_purchase_date = 0
    stale_assets = 0
    missing_ownership = 0
    by_location: dict[str, int] = {}
    risky_assets: list[schemas.DashboardRiskAssetItem] = []

    for asset in assets:
        if asset.location_id is not None:
            with_location += 1
            location_key = str(asset.location_id)
            by_location[location_key] = by_location.get(location_key, 0) + 1
        else:
            by_location["none"] = by_location.get("none", 0) + 1

        if asset.work_group_id is not None:
            with_work_group += 1
        serial_number = str(asset.serial_number or "").strip()
        if serial_number:
            with_serial += 1
        if asset.contract_end_date is not None:
            with_contract_end += 1
            if today <= asset.contract_end_date <= in_90_days:
                contracts_due_90d += 1
        if asset.warranty_expiry is not None:
            with_warranty += 1
            if today <= asset.warranty_expiry <= in_90_days:
                eos_due_90d += 1

        has_ownership = _dashboard_has_ownership(asset)
        if has_ownership:
            with_ownership += 1
        else:
            missing_ownership += 1

        if asset.created_at.date() >= today - timedelta(days=30):
            recent_assets_30d += 1

        purchase_age_days: int | None = None
        if asset.purchase_date is not None:
            purchase_age_days = max(0, (today - asset.purchase_date).days)
            total_purchase_age_days += purchase_age_days
            assets_with_purchase_date += 1
            if purchase_age_days >= 365 * 5:
                stale_assets += 1

        missing_location = asset.location_id is None
        missing_work_group = asset.work_group_id is None
        missing_serial_value = not serial_number
        missing_model_value = not str(asset.model_number or "").strip()
        if missing_location or missing_work_group or missing_serial_value:
            missing_critical += 1

        score = 0
        reasons: list[str] = []
        if asset.contract_end_date is not None and asset.contract_end_date < today:
            score += weights["contract_overdue"]
            reasons.append("계약종료 경과")
        elif asset.contract_end_date is not None and asset.contract_end_date <= in_30_days:
            score += weights["contract_due_30d"]
            reasons.append("계약종료 임박")

        if asset.warranty_expiry is not None and asset.warranty_expiry < today:
            score += weights["eos_overdue"]
            reasons.append("EOS 경과")
        elif asset.warranty_expiry is not None and asset.warranty_expiry <= in_30_days:
            score += weights["eos_due_30d"]
            reasons.append("EOS 임박")

        if missing_location:
            score += weights["missing_location"]
            reasons.append("위치 미입력")
        if missing_work_group:
            score += weights["missing_work_group"]
            reasons.append("업무그룹 미입력")
        if missing_serial_value:
            score += weights["missing_serial"]
            reasons.append("시리얼 미입력")
        if missing_model_value:
            score += weights["missing_model"]
            reasons.append("모델 미입력")
        if not has_ownership:
            score += weights["missing_ownership"]
            reasons.append("자산소유 미입력")
        if purchase_age_days is not None and purchase_age_days >= 365 * 5:
            score += weights["age_over_5y"]
            reasons.append("노후자산")
        if str(asset.status or "") in {"폐기", "퇴역"}:
            score -= weights["retired_discount"]

        if score > 0:
            risky_assets.append(
                schemas.DashboardRiskAssetItem(
                    id=asset.id,
                    score=score,
                    name=asset.name or "-",
                    asset_tag=asset.asset_tag or "-",
                    status=asset.status or "-",
                    reason=", ".join(reasons[:2]) or "정상",
                )
            )

    average_purchase_age_years = None
    if assets_with_purchase_date:
        average_purchase_age_years = round((total_purchase_age_days / assets_with_purchase_date) / 365, 1)

    location_concentration_pct = 0
    if total_assets > 0 and by_location:
        location_concentration_pct = round((max(by_location.values()) / total_assets) * 100)

    exposure_pct = 0
    if total_assets > 0:
        exposure_pct = round(((overdue_due_items + due_in_30_days + missing_critical + missing_ownership) / total_assets) * 100)

    health_penalty = ((missing_critical * 1.1) + (overdue_due_items * 1.4) + (due_in_30_days * 0.8)) / max(total_assets, 1) * 100
    health_score = max(0, min(100, round(100 - health_penalty)))
    if health_score >= 80:
        health_tone = "좋음"
    elif health_score >= 60:
        health_tone = "주의"
    else:
        health_tone = "긴급"

    recent_assets = [
        schemas.DashboardRecentAssetItem(
            id=asset.id,
            fixed_asset_number=_dashboard_meta_value(asset, "고정자산번호", "자산번호"),
            asset_tag=asset.asset_tag,
            name=asset.name,
            asset_type=asset.asset_type,
            status=asset.status,
            created_at=asset.created_at,
        )
        for asset in assets[:10]
    ]

    risky_assets = sorted(risky_assets, key=lambda row: row.score, reverse=True)[:10]

    return schemas.DashboardMonitor(
        summary=summary,
        status_distribution=status_distribution,
        asset_type_distribution=asset_type_distribution,
        top_categories=top_categories,
        top_locations=top_locations,
        due_soon=due_soon,
        monthly_registrations=monthly_registrations,
        health_summary=schemas.DashboardHealthSummary(
            score=health_score,
            tone=health_tone,
            missing_critical=missing_critical,
            overdue_due_items=overdue_due_items,
            due_in_30_days=due_in_30_days,
        ),
        operational_insights=schemas.DashboardOperationalInsights(
            average_purchase_age_years=average_purchase_age_years,
            contracts_due_90d=contracts_due_90d,
            eos_due_90d=eos_due_90d,
            recent_assets_30d=recent_assets_30d,
        ),
        data_quality=schemas.DashboardDataQuality(
            location_rate=_dashboard_rate(with_location, total_assets),
            work_group_rate=_dashboard_rate(with_work_group, total_assets),
            contract_end_rate=_dashboard_rate(with_contract_end, total_assets),
            eos_rate=_dashboard_rate(with_warranty, total_assets),
            serial_rate=_dashboard_rate(with_serial, total_assets),
            ownership_rate=_dashboard_rate(with_ownership, total_assets),
            missing_critical=missing_critical,
        ),
        risk_metrics=schemas.DashboardRiskMetrics(
            overdue_due_items=overdue_due_items,
            due_in_30_days=due_in_30_days,
            due_after_30_days=due_after_30_days,
            missing_critical=missing_critical,
            stale_assets=stale_assets,
            missing_ownership=missing_ownership,
            location_concentration_pct=location_concentration_pct,
            exposure_pct=exposure_pct,
        ),
        recent_assets=recent_assets,
        risky_assets=risky_assets,
    )
