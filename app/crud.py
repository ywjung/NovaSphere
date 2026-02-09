from datetime import date, datetime, timedelta
from io import BytesIO
import json

from fastapi import HTTPException
from openpyxl import load_workbook
from sqlalchemy import asc, desc, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas

ASSET_FIELD_LABELS = {
    "asset_tag": "자산태그",
    "name": "자산명",
    "asset_type": "자산유형",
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
    "category_id": "카테고리",
    "vendor_id": "벤더",
    "location_id": "위치",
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


def create_stock_type(db: Session, payload: schemas.StockTypeCreate):
    entity = models.StockType(**payload.model_dump(), sort_order=_next_sort_order(db, models.StockType))
    db.add(entity)
    db.commit()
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
    entity = models.AssetStatusRef(**payload.model_dump(), sort_order=_next_sort_order(db, models.AssetStatusRef))
    db.add(entity)
    db.commit()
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
        item.usage_count = usage_count
        result.append(item)
    return result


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


def update_asset_status_name(db: Session, item_id: int, name: str):
    item = db.query(models.AssetStatusRef).filter(models.AssetStatusRef.id == item_id).first()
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
        db.query(models.Asset).filter(models.Asset.status == old_name).update({models.Asset.status: normalized})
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


def create_asset(db: Session, payload: schemas.AssetCreate):
    asset_type_ref = db.query(models.AssetTypeRef).filter(models.AssetTypeRef.name == payload.asset_type).first()
    if not asset_type_ref:
        raise HTTPException(status_code=400, detail="기준정보에 등록된 자산 유형만 선택할 수 있습니다.")
    asset_status_ref = db.query(models.AssetStatusRef).filter(models.AssetStatusRef.name == payload.status).first()
    if not asset_status_ref:
        raise HTTPException(status_code=400, detail="기준정보에 등록된 자산 상태만 선택할 수 있습니다.")
    if payload.renewal_cycle:
        renewal_cycle_ref = db.query(models.RenewalCycleRef).filter(models.RenewalCycleRef.name == payload.renewal_cycle).first()
        if not renewal_cycle_ref:
            raise HTTPException(status_code=400, detail="기준정보에 등록된 갱신주기만 선택할 수 있습니다.")
    entity = models.Asset(**payload.model_dump())
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return entity


def _validate_asset_reference_values(db: Session, payload: dict):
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


def _save_asset_history(db: Session, asset_id: int, changes: dict[str, dict[str, object]]):
    if not changes:
        return
    labels = [change["label"] for change in changes.values()]
    summary = ", ".join(labels[:6])
    if len(labels) > 6:
        summary += f" 외 {len(labels) - 6}건"
    db.add(
        models.AssetHistory(
            asset_id=asset_id,
            changed_summary=summary,
            changed_fields=json.dumps(changes, ensure_ascii=False),
        )
    )


def update_asset(db: Session, asset_id: int, payload: schemas.AssetUpdate):
    asset = get_asset_or_404(db, asset_id)
    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        return asset

    if "asset_tag" in update_data and not str(update_data["asset_tag"]).strip():
        raise HTTPException(status_code=400, detail="자산태그는 비워둘 수 없습니다.")
    if "name" in update_data and not str(update_data["name"]).strip():
        raise HTTPException(status_code=400, detail="자산명은 비워둘 수 없습니다.")

    _validate_asset_reference_values(db, update_data)
    changes = _collect_asset_changes(asset, update_data)
    if not changes:
        return asset

    for field, value in update_data.items():
        setattr(asset, field, value)
    _save_asset_history(db, asset.id, changes)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="중복된 자산태그이거나 유효하지 않은 값입니다.") from None
    db.refresh(asset)
    return asset


def list_assets(
    db: Session,
    status: str | None = None,
    category_id: int | None = None,
    vendor_id: int | None = None,
    location_id: int | None = None,
    stock_type_id: int | None = None,
    asset_type: str | None = None,
    query_text: str | None = None,
    sort_by: str = "id",
    sort_order: str = "desc",
):
    query = db.query(models.Asset)
    if status:
        query = query.filter(models.Asset.status == status)
    if category_id:
        query = query.filter(models.Asset.category_id == category_id)
    if vendor_id:
        query = query.filter(models.Asset.vendor_id == vendor_id)
    if location_id:
        query = query.filter(models.Asset.location_id == location_id)
    if stock_type_id:
        query = query.filter(models.Asset.stock_type_id == stock_type_id)
    if asset_type:
        query = query.filter(models.Asset.asset_type == asset_type)
    if query_text:
        pattern = f"%{query_text.strip()}%"
        query = query.filter(
            or_(
                models.Asset.asset_tag.ilike(pattern),
                models.Asset.name.ilike(pattern),
                models.Asset.asset_type.ilike(pattern),
                models.Asset.serial_number.ilike(pattern),
                models.Asset.model_number.ilike(pattern),
                models.Asset.license_plan.ilike(pattern),
                models.Asset.renewal_cycle.ilike(pattern),
                models.Asset.notes.ilike(pattern),
            )
        )

    sortable_columns = {
        "id": models.Asset.id,
        "asset_tag": models.Asset.asset_tag,
        "name": models.Asset.name,
        "asset_type": models.Asset.asset_type,
        "status": models.Asset.status,
        "purchase_date": models.Asset.purchase_date,
        "purchase_cost": models.Asset.purchase_cost,
        "contract_end_date": models.Asset.contract_end_date,
        "created_at": models.Asset.created_at,
    }
    sort_column = sortable_columns.get(sort_by, models.Asset.id)
    order_clause = asc(sort_column) if sort_order == "asc" else desc(sort_column)
    return query.order_by(order_clause, models.Asset.id.desc()).all()


def get_asset_or_404(db: Session, asset_id: int):
    entity = db.query(models.Asset).filter(models.Asset.id == asset_id).first()
    if not entity:
        raise HTTPException(status_code=404, detail="Asset not found")
    return entity


def update_asset_memo(db: Session, asset_id: int, notes: str | None):
    asset = get_asset_or_404(db, asset_id)
    normalized = notes.strip() if isinstance(notes, str) else None
    if normalized == "":
        normalized = None
    changes = _collect_asset_changes(asset, {"notes": normalized})
    asset.notes = normalized
    _save_asset_history(db, asset.id, changes)
    db.commit()
    db.refresh(asset)
    return asset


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
        except Exception:  # noqa: BLE001
            parsed = {}
        results.append(
            schemas.AssetHistoryRead(
                id=row.id,
                asset_id=row.asset_id,
                changed_at=row.changed_at,
                changed_summary=row.changed_summary,
                changes=parsed,
            )
        )
    return results


def assign_asset(db: Session, asset_id: int, payload: schemas.AssignmentCreate):
    asset = get_asset_or_404(db, asset_id)
    if asset.status in {"retired", "disposed"}:
        raise HTTPException(status_code=400, detail="Retired or disposed asset cannot be assigned")

    assignment = models.Assignment(asset_id=asset.id, **payload.model_dump())
    asset.status = "assigned"
    db.add(assignment)
    db.commit()
    db.refresh(assignment)
    return assignment


def checkin_asset(db: Session, asset_id: int):
    asset = get_asset_or_404(db, asset_id)
    assignment = (
        db.query(models.Assignment)
        .filter(models.Assignment.asset_id == asset.id, models.Assignment.checkin_at.is_(None))
        .order_by(models.Assignment.checkout_at.desc())
        .first()
    )
    if not assignment:
        raise HTTPException(status_code=400, detail="No active assignment found")

    assignment.checkin_at = datetime.utcnow()
    asset.status = "재고"
    db.commit()
    db.refresh(assignment)
    return assignment


def create_license(db: Session, payload: schemas.LicenseCreate):
    if payload.seats_used > payload.seats_total:
        raise HTTPException(status_code=400, detail="seats_used cannot exceed seats_total")
    requested_status = (payload.status or "").strip()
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
    payload_data = payload.model_dump()
    payload_data["status"] = requested_status
    entity = models.SoftwareLicense(**payload_data)
    db.add(entity)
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


def update_license_memo(db: Session, license_id: int, notes: str | None):
    license_item = get_license_or_404(db, license_id)
    normalized = notes.strip() if isinstance(notes, str) else None
    if normalized == "":
        normalized = None
    changes = _collect_license_changes(license_item, {"notes": normalized})
    license_item.notes = normalized
    _save_license_history(db, license_item.id, changes)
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


def _save_license_history(db: Session, license_id: int, changes: dict[str, dict[str, object]]):
    if not changes:
        return
    labels = [change["label"] for change in changes.values()]
    summary = ", ".join(labels[:6])
    if len(labels) > 6:
        summary += f" 외 {len(labels) - 6}건"
    db.add(
        models.SoftwareLicenseHistory(
            license_id=license_id,
            changed_summary=summary,
            changed_fields=json.dumps(changes, ensure_ascii=False),
        )
    )


def update_license(db: Session, license_id: int, payload: schemas.LicenseUpdate):
    license_item = get_license_or_404(db, license_id)
    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        return license_item

    if "software_name" in update_data and not str(update_data["software_name"]).strip():
        raise HTTPException(status_code=400, detail="소프트웨어명은 비워둘 수 없습니다.")
    if "license_key" in update_data and not str(update_data["license_key"]).strip():
        raise HTTPException(status_code=400, detail="라이선스 키는 비워둘 수 없습니다.")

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
    _save_license_history(db, license_item.id, changes)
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
        except Exception:  # noqa: BLE001
            parsed = {}
        results.append(
            schemas.LicenseHistoryRead(
                id=row.id,
                license_id=row.license_id,
                changed_at=row.changed_at,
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


def _parse_asset_status(value: object) -> str:
    if value is None:
        return "재고"
    normalized = str(value).strip().lower()
    status_map = {
        "in_stock": "재고",
        "assigned": "할당됨",
        "maintenance": "유지보수",
        "retired": "퇴역",
        "disposed": "폐기",
        "재고": "재고",
        "할당됨": "할당됨",
        "유지보수": "유지보수",
        "퇴역": "퇴역",
        "폐기": "폐기",
    }
    if normalized in status_map:
        return status_map[normalized]
    raise ValueError(f"알 수 없는 status 값입니다: {value}")


def _parse_asset_type(value: object) -> str:
    if value is None:
        return "하드웨어"
    normalized = str(value).strip().lower()
    if not normalized:
        return "하드웨어"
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
    return type_alias.get(normalized, normalized)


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


def import_assets_from_excel(db: Session, file_bytes: bytes) -> schemas.AssetExcelImportResult:
    workbook = load_workbook(filename=BytesIO(file_bytes), data_only=True)
    sheet = workbook.active
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        raise HTTPException(status_code=400, detail="엑셀 파일이 비어 있습니다.")

    raw_headers = [str(col).strip() if col is not None else "" for col in rows[0]]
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
        "vendor_name": ["vendor_name", "벤더명"],
        "location_name": ["location_name", "위치명"],
        "notes": ["notes", "비고"],
    }
    header_index: dict[str, int] = {}
    for canonical, aliases in header_aliases.items():
        for alias in aliases:
            if alias in raw_headers:
                header_index[canonical] = raw_headers.index(alias)
                break

    required_headers = ["asset_tag", "name"]
    missing = [required for required in required_headers if required not in header_index]
    if missing:
        raise HTTPException(status_code=400, detail=f"필수 컬럼 누락: {', '.join(missing)}")
    imported_count = 0
    skipped_count = 0
    errors: list[str] = []
    existing_tags = {row[0] for row in db.query(models.Asset.asset_tag).all()}
    valid_statuses = {row[0] for row in db.query(models.AssetStatusRef.name).all()}
    valid_renewal_cycles = {row[0] for row in db.query(models.RenewalCycleRef.name).all()}

    try:
        for line_no, row in enumerate(rows[1:], start=2):
            if row is None or all(cell is None or str(cell).strip() == "" for cell in row):
                continue

            def col(name: str):
                i = header_index.get(name)
                return row[i] if i is not None and i < len(row) else None

            asset_tag = _normalize_text(col("asset_tag"))
            name = _normalize_text(col("name"))

            if not asset_tag or not name:
                skipped_count += 1
                errors.append(f"{line_no}행: asset_tag 또는 name 누락")
                continue
            if asset_tag in existing_tags:
                skipped_count += 1
                errors.append(f"{line_no}행: 중복 asset_tag({asset_tag})")
                continue

            try:
                purchase_cost_raw = col("purchase_cost")
                purchase_cost = float(purchase_cost_raw) if purchase_cost_raw not in (None, "") else None
                parsed_status = _parse_asset_status(col("status"))
                if parsed_status not in valid_statuses:
                    raise ValueError(f"등록되지 않은 자산 상태입니다: {parsed_status}")
                parsed_renewal_cycle = _normalize_text(col("renewal_cycle"))
                if parsed_renewal_cycle and parsed_renewal_cycle not in valid_renewal_cycles:
                    raise ValueError(f"등록되지 않은 갱신주기입니다: {parsed_renewal_cycle}")

                asset = models.Asset(
                    asset_tag=asset_tag,
                    name=name,
                    asset_type=_parse_asset_type(col("asset_type")),
                    serial_number=_normalize_text(col("serial_number")),
                    model_number=_normalize_text(col("model_number")),
                    license_plan=_normalize_text(col("license_plan")),
                    purchase_date=_parse_excel_date(col("purchase_date")),
                    purchase_cost=purchase_cost,
                    warranty_expiry=_parse_excel_date(col("warranty_expiry")),
                    contract_start_date=_parse_excel_date(col("contract_start_date")),
                    contract_end_date=_parse_excel_date(col("contract_end_date")),
                    renewal_cycle=parsed_renewal_cycle,
                    status=parsed_status,
                    notes=_normalize_text(col("notes")),
                    category_id=_get_or_create_by_name(db, models.Category, _normalize_text(col("category_name"))),
                    vendor_id=_get_or_create_by_name(db, models.Vendor, _normalize_text(col("vendor_name"))),
                    location_id=_get_or_create_by_name(db, models.Location, _normalize_text(col("location_name"))),
                    stock_type_id=_get_or_create_by_name(db, models.StockType, _normalize_text(col("stock_type_name"))),
                )
                db.add(asset)
                existing_tags.add(asset_tag)
                imported_count += 1
            except Exception as exc:  # noqa: BLE001
                skipped_count += 1
                errors.append(f"{line_no}행: {exc}")

        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()
        raise

    return schemas.AssetExcelImportResult(
        imported_count=imported_count,
        skipped_count=skipped_count,
        errors=errors[:30],
    )


def import_licenses_from_excel(db: Session, file_bytes: bytes) -> schemas.LicenseExcelImportResult:
    workbook = load_workbook(filename=BytesIO(file_bytes), data_only=True)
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
            except Exception as exc:  # noqa: BLE001
                skipped_count += 1
                errors.append(f"{line_no}행: {exc}")
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()
        raise

    return schemas.LicenseExcelImportResult(
        imported_count=imported_count,
        skipped_count=skipped_count,
        errors=errors[:30],
    )


def dashboard_summary(db: Session) -> schemas.DashboardSummary:
    total_assets = db.query(func.count(models.Asset.id)).scalar() or 0

    def count_by_status(status: str) -> int:
        return db.query(func.count(models.Asset.id)).filter(models.Asset.status == status).scalar() or 0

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
        assigned_assets=count_by_status("할당됨"),
        in_stock_assets=count_by_status("재고"),
        maintenance_assets=count_by_status("유지보수"),
        retired_assets=count_by_status("퇴역"),
        expiring_licenses_30d=expiring_licenses,
    )


def _shift_month(base_month: date, delta: int) -> date:
    total = (base_month.year * 12) + (base_month.month - 1) + delta
    year = total // 12
    month = (total % 12) + 1
    return date(year, month, 1)


def dashboard_monitor(db: Session) -> schemas.DashboardMonitor:
    summary = dashboard_summary(db)

    status_desc = {row.name: (row.description or row.name) for row in db.query(models.AssetStatusRef).all()}
    status_rows = db.query(models.Asset.status, func.count(models.Asset.id)).group_by(models.Asset.status).all()
    status_distribution = [
        schemas.DashboardCountItem(key=row[0], label=status_desc.get(row[0], row[0]), count=row[1]) for row in status_rows
    ]

    asset_type_desc = {row.name: row.description for row in db.query(models.AssetTypeRef).all()}
    type_rows = db.query(models.Asset.asset_type, func.count(models.Asset.id)).group_by(models.Asset.asset_type).all()
    asset_type_distribution = [
        schemas.DashboardCountItem(
            key=row[0],
            label=asset_type_desc.get(row[0]) or row[0],
            count=row[1],
        )
        for row in type_rows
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

    return schemas.DashboardMonitor(
        summary=summary,
        status_distribution=status_distribution,
        asset_type_distribution=asset_type_distribution,
        top_categories=top_categories,
        top_locations=top_locations,
        due_soon=due_soon,
        monthly_registrations=monthly_registrations,
    )
