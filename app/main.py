from datetime import date, timedelta
from pathlib import Path
from io import BytesIO

from fastapi import Depends, FastAPI, File, Query, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openpyxl import Workbook
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app import crud, models, schemas
from app.config import settings
from app.database import Base, engine, get_db


app = FastAPI(title=settings.app_name)
static_dir = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")

SAMPLE_REFERENCE_DATA = {
    "categories": ["Laptop", "Desktop", "Server", "Network", "Mobile", "Software", "Subscription", "Security"],
    "vendors": ["Lenovo", "Dell", "HP", "Apple", "Microsoft", "Adobe", "Cisco", "Atlassian", "Google", "VMware"],
    "locations": ["서울 본사", "부산 지사", "대전 연구소", "광주 센터", "클라우드"],
    "stock_types": ["재고", "사용중", "수리중", "폐기 예정"],
    "asset_types": ["하드웨어", "소프트웨어", "서브스크립션", "기타"],
    "asset_statuses": ["재고", "할당됨", "유지보수", "퇴역", "폐기"],
    "license_statuses": ["사용중", "만료"],
    "renewal_cycles": ["월간", "분기", "반기", "연간", "1회"],
}


def ensure_schema_updates():
    statements = [
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS asset_type VARCHAR(30) DEFAULT '하드웨어' NOT NULL",
        "ALTER TABLE assets ALTER COLUMN asset_type SET DEFAULT '하드웨어'",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS license_plan VARCHAR(120)",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS contract_start_date DATE",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS contract_end_date DATE",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS renewal_cycle VARCHAR(30)",
        "ALTER TABLE categories ADD COLUMN IF NOT EXISTS sort_order INTEGER DEFAULT 1000 NOT NULL",
        "ALTER TABLE vendors ADD COLUMN IF NOT EXISTS sort_order INTEGER DEFAULT 1000 NOT NULL",
        "ALTER TABLE locations ADD COLUMN IF NOT EXISTS sort_order INTEGER DEFAULT 1000 NOT NULL",
        "ALTER TABLE assets ADD COLUMN IF NOT EXISTS stock_type_id INTEGER",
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
        "UPDATE categories SET sort_order = id WHERE sort_order = 1000",
        "UPDATE vendors SET sort_order = id WHERE sort_order = 1000",
        "UPDATE locations SET sort_order = id WHERE sort_order = 1000",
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


def ensure_default_references():
    with Session(bind=engine) as db:
        _normalize_asset_type_status_to_korean(db)
        _seed_reference_rows(db, models.Category, SAMPLE_REFERENCE_DATA["categories"])
        _seed_reference_rows(db, models.Vendor, SAMPLE_REFERENCE_DATA["vendors"])
        _seed_reference_rows(db, models.Location, SAMPLE_REFERENCE_DATA["locations"])
        _seed_reference_rows(db, models.StockType, SAMPLE_REFERENCE_DATA["stock_types"])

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
            if found:
                if not found.description:
                    found.description = status_desc.get(name)
                continue
            db.add(models.AssetStatusRef(name=name, description=status_desc.get(name), sort_order=order))

        license_status_desc = {
            "사용중": "현재 사용 가능한 상태",
            "만료": "계약/라이선스가 만료된 상태",
        }
        for order, name in enumerate(SAMPLE_REFERENCE_DATA["license_statuses"], start=1):
            found = db.query(models.LicenseStatusRef).filter(models.LicenseStatusRef.name == name).first()
            if found:
                if not found.description:
                    found.description = license_status_desc.get(name)
                continue
            db.add(models.LicenseStatusRef(name=name, description=license_status_desc.get(name), sort_order=order))

        for order, name in enumerate(SAMPLE_REFERENCE_DATA["renewal_cycles"], start=1):
            found = db.query(models.RenewalCycleRef).filter(models.RenewalCycleRef.name == name).first()
            if found:
                continue
            db.add(models.RenewalCycleRef(name=name, description=name, sort_order=order))

        # Backfill legacy rows where stock_type_id is empty so stock-type filter works on existing data.
        stock_type_ids = {item.name: item.id for item in db.query(models.StockType).all()}
        status_to_stock_name = {
            "in_stock": "재고",
            "assigned": "사용중",
            "maintenance": "수리중",
            "retired": "폐기 예정",
            "disposed": "폐기 예정",
            "재고": "재고",
            "할당됨": "사용중",
            "유지보수": "수리중",
            "퇴역": "폐기 예정",
            "폐기": "폐기 예정",
        }
        assets_without_stock_type = db.query(models.Asset).filter(models.Asset.stock_type_id.is_(None)).all()
        for asset in assets_without_stock_type:
            mapped_name = status_to_stock_name.get(asset.status or "")
            mapped_id = stock_type_ids.get(mapped_name or "")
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


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
    ensure_schema_updates()
    ensure_default_references()


@app.get("/health")
def health_check():
    return {"status": "ok", "service": settings.app_name, "env": settings.app_env}


@app.get("/")
def root_page():
    return FileResponse(static_dir / "landing.html")


@app.get("/app")
def app_page():
    return FileResponse(static_dir / "app_dashboard.html")


@app.get("/app/dashboard")
def app_dashboard_page():
    return FileResponse(static_dir / "app_dashboard.html")


@app.get("/app/reference")
def app_reference_page():
    return FileResponse(static_dir / "app_reference.html")


@app.get("/app/assets/new")
def app_asset_create_page():
    return FileResponse(static_dir / "app_asset_create.html")


@app.get("/app/assets")
def app_assets_page():
    return FileResponse(static_dir / "app_asset_list.html")


@app.get("/app/excel")
def app_excel_page():
    return FileResponse(static_dir / "app_excel.html")


@app.get("/app/licenses")
def app_licenses_page():
    return FileResponse(static_dir / "app_licenses.html")


@app.get("/app/licenses/list")
def app_licenses_list_page():
    return FileResponse(static_dir / "app_license_list.html")


@app.get("/app/licenses/excel")
def app_licenses_excel_page():
    return FileResponse(static_dir / "app_license_excel.html")


@app.get("/landing")
def landing_page():
    return FileResponse(static_dir / "landing.html")


@app.get("/help")
def help_page():
    return FileResponse(static_dir / "app_help.html")


@app.get("/app/help")
def app_help_page():
    return FileResponse(static_dir / "app_help.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)


@app.post("/api/v1/categories", response_model=schemas.CategoryRead)
def create_category(payload: schemas.CategoryCreate, db: Session = Depends(get_db)):
    return crud.create_category(db, payload)


@app.get("/api/v1/categories", response_model=list[schemas.CategoryRead])
def list_categories(db: Session = Depends(get_db)):
    return crud.list_categories(db)


@app.patch("/api/v1/categories/{category_id}", response_model=schemas.CategoryRead)
def update_category_name(category_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    return crud.update_reference_name(db, models.Category, category_id, payload.name)


@app.post("/api/v1/categories/{category_id}/move", response_model=schemas.CategoryRead)
def move_category(category_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.Category, category_id, direction)


@app.delete("/api/v1/categories/{category_id}", status_code=204)
def delete_category(category_id: int, db: Session = Depends(get_db)):
    crud.delete_reference_if_unused(db, models.Category, models.Asset.category_id, category_id)
    return Response(status_code=204)


@app.post("/api/v1/categories/reorder", status_code=204)
def reorder_categories(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.Category, payload.ids)
    return Response(status_code=204)


@app.post("/api/v1/vendors", response_model=schemas.VendorRead)
def create_vendor(payload: schemas.VendorCreate, db: Session = Depends(get_db)):
    return crud.create_vendor(db, payload)


@app.get("/api/v1/vendors", response_model=list[schemas.VendorRead])
def list_vendors(db: Session = Depends(get_db)):
    return crud.list_vendors(db)


@app.patch("/api/v1/vendors/{vendor_id}", response_model=schemas.VendorRead)
def update_vendor_name(vendor_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    return crud.update_reference_name(db, models.Vendor, vendor_id, payload.name)


@app.post("/api/v1/vendors/{vendor_id}/move", response_model=schemas.VendorRead)
def move_vendor(vendor_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.Vendor, vendor_id, direction)


@app.delete("/api/v1/vendors/{vendor_id}", status_code=204)
def delete_vendor(vendor_id: int, db: Session = Depends(get_db)):
    crud.delete_reference_if_unused(db, models.Vendor, models.Asset.vendor_id, vendor_id)
    return Response(status_code=204)


@app.post("/api/v1/vendors/reorder", status_code=204)
def reorder_vendors(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.Vendor, payload.ids)
    return Response(status_code=204)


@app.post("/api/v1/locations", response_model=schemas.LocationRead)
def create_location(payload: schemas.LocationCreate, db: Session = Depends(get_db)):
    return crud.create_location(db, payload)


@app.get("/api/v1/locations", response_model=list[schemas.LocationRead])
def list_locations(db: Session = Depends(get_db)):
    return crud.list_locations(db)


@app.patch("/api/v1/locations/{location_id}", response_model=schemas.LocationRead)
def update_location_name(location_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    return crud.update_reference_name(db, models.Location, location_id, payload.name)


@app.post("/api/v1/locations/{location_id}/move", response_model=schemas.LocationRead)
def move_location(location_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.Location, location_id, direction)


@app.delete("/api/v1/locations/{location_id}", status_code=204)
def delete_location(location_id: int, db: Session = Depends(get_db)):
    crud.delete_reference_if_unused(db, models.Location, models.Asset.location_id, location_id)
    return Response(status_code=204)


@app.post("/api/v1/locations/reorder", status_code=204)
def reorder_locations(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.Location, payload.ids)
    return Response(status_code=204)


@app.post("/api/v1/stock-types", response_model=schemas.StockTypeRead)
def create_stock_type(payload: schemas.StockTypeCreate, db: Session = Depends(get_db)):
    return crud.create_stock_type(db, payload)


@app.get("/api/v1/stock-types", response_model=list[schemas.StockTypeRead])
def list_stock_types(db: Session = Depends(get_db)):
    return crud.list_stock_types(db)


@app.patch("/api/v1/stock-types/{stock_type_id}", response_model=schemas.StockTypeRead)
def update_stock_type_name(stock_type_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    return crud.update_reference_name(db, models.StockType, stock_type_id, payload.name)


@app.post("/api/v1/stock-types/{stock_type_id}/move", response_model=schemas.StockTypeRead)
def move_stock_type(stock_type_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.StockType, stock_type_id, direction)


@app.delete("/api/v1/stock-types/{stock_type_id}", status_code=204)
def delete_stock_type(stock_type_id: int, db: Session = Depends(get_db)):
    crud.delete_reference_if_unused(db, models.StockType, models.Asset.stock_type_id, stock_type_id)
    return Response(status_code=204)


@app.post("/api/v1/stock-types/reorder", status_code=204)
def reorder_stock_types(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.StockType, payload.ids)
    return Response(status_code=204)


@app.post("/api/v1/asset-types", response_model=schemas.AssetTypeRead)
def create_asset_type(payload: schemas.AssetTypeCreate, db: Session = Depends(get_db)):
    return crud.create_asset_type_ref(db, payload)


@app.get("/api/v1/asset-types", response_model=list[schemas.AssetTypeRead])
def list_asset_types(db: Session = Depends(get_db)):
    return crud.list_asset_type_refs(db)


@app.patch("/api/v1/asset-types/{asset_type_id}", response_model=schemas.AssetTypeRead)
def update_asset_type_name(asset_type_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    return crud.update_asset_type_name(db, asset_type_id, payload.name)


@app.post("/api/v1/asset-types/{asset_type_id}/move", response_model=schemas.AssetTypeRead)
def move_asset_type(asset_type_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.AssetTypeRef, asset_type_id, direction)


@app.delete("/api/v1/asset-types/{asset_type_id}", status_code=204)
def delete_asset_type(asset_type_id: int, db: Session = Depends(get_db)):
    crud.delete_asset_type_if_unused(db, asset_type_id)
    return Response(status_code=204)


@app.post("/api/v1/asset-types/reorder", status_code=204)
def reorder_asset_types(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.AssetTypeRef, payload.ids)
    return Response(status_code=204)


@app.post("/api/v1/asset-statuses", response_model=schemas.AssetStatusRead)
def create_asset_status(payload: schemas.AssetStatusCreate, db: Session = Depends(get_db)):
    return crud.create_asset_status_ref(db, payload)


@app.get("/api/v1/asset-statuses", response_model=list[schemas.AssetStatusRead])
def list_asset_statuses(db: Session = Depends(get_db)):
    return crud.list_asset_status_refs(db)


@app.patch("/api/v1/asset-statuses/{asset_status_id}", response_model=schemas.AssetStatusRead)
def update_asset_status_name(asset_status_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    return crud.update_asset_status_name(db, asset_status_id, payload.name)


@app.post("/api/v1/asset-statuses/{asset_status_id}/move", response_model=schemas.AssetStatusRead)
def move_asset_status(asset_status_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.AssetStatusRef, asset_status_id, direction)


@app.delete("/api/v1/asset-statuses/{asset_status_id}", status_code=204)
def delete_asset_status(asset_status_id: int, db: Session = Depends(get_db)):
    crud.delete_asset_status_if_unused(db, asset_status_id)
    return Response(status_code=204)


@app.post("/api/v1/asset-statuses/reorder", status_code=204)
def reorder_asset_statuses(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.AssetStatusRef, payload.ids)
    return Response(status_code=204)


@app.post("/api/v1/renewal-cycles", response_model=schemas.RenewalCycleRead)
def create_renewal_cycle(payload: schemas.RenewalCycleCreate, db: Session = Depends(get_db)):
    return crud.create_renewal_cycle_ref(db, payload)


@app.get("/api/v1/renewal-cycles", response_model=list[schemas.RenewalCycleRead])
def list_renewal_cycles(db: Session = Depends(get_db)):
    return crud.list_renewal_cycle_refs(db)


@app.patch("/api/v1/renewal-cycles/{renewal_cycle_id}", response_model=schemas.RenewalCycleRead)
def update_renewal_cycle_name(renewal_cycle_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    return crud.update_renewal_cycle_name(db, renewal_cycle_id, payload.name)


@app.post("/api/v1/renewal-cycles/{renewal_cycle_id}/move", response_model=schemas.RenewalCycleRead)
def move_renewal_cycle(renewal_cycle_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.RenewalCycleRef, renewal_cycle_id, direction)


@app.delete("/api/v1/renewal-cycles/{renewal_cycle_id}", status_code=204)
def delete_renewal_cycle(renewal_cycle_id: int, db: Session = Depends(get_db)):
    crud.delete_renewal_cycle_if_unused(db, renewal_cycle_id)
    return Response(status_code=204)


@app.post("/api/v1/renewal-cycles/reorder", status_code=204)
def reorder_renewal_cycles(payload: schemas.ReferenceReorderRequest, db: Session = Depends(get_db)):
    crud.reorder_reference(db, models.RenewalCycleRef, payload.ids)
    return Response(status_code=204)


@app.post("/api/v1/license-statuses", response_model=schemas.LicenseStatusRead)
def create_license_status(payload: schemas.LicenseStatusCreate, db: Session = Depends(get_db)):
    return crud.create_license_status_ref(db, payload)


@app.get("/api/v1/license-statuses", response_model=list[schemas.LicenseStatusRead])
def list_license_statuses(db: Session = Depends(get_db)):
    return crud.list_license_status_refs(db)


@app.patch("/api/v1/license-statuses/{license_status_id}", response_model=schemas.LicenseStatusRead)
def update_license_status_name(license_status_id: int, payload: schemas.ReferenceNameUpdate, db: Session = Depends(get_db)):
    return crud.update_license_status_name(db, license_status_id, payload.name)


@app.post("/api/v1/license-statuses/{license_status_id}/move", response_model=schemas.LicenseStatusRead)
def move_license_status(license_status_id: int, direction: str = Query(pattern="^(up|down)$"), db: Session = Depends(get_db)):
    return crud.move_reference_order(db, models.LicenseStatusRef, license_status_id, direction)


@app.delete("/api/v1/license-statuses/{license_status_id}", status_code=204)
def delete_license_status(license_status_id: int, db: Session = Depends(get_db)):
    crud.delete_license_status_if_unused(db, license_status_id)
    return Response(status_code=204)


@app.post("/api/v1/license-statuses/reorder", status_code=204)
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


@app.post("/api/v1/references/seed-from-sample", response_model=schemas.SampleReferenceSeedResult)
def seed_references_from_sample(db: Session = Depends(get_db)):
    created_categories = _seed_reference_rows(db, models.Category, SAMPLE_REFERENCE_DATA["categories"])
    created_vendors = _seed_reference_rows(db, models.Vendor, SAMPLE_REFERENCE_DATA["vendors"])
    created_locations = _seed_reference_rows(db, models.Location, SAMPLE_REFERENCE_DATA["locations"])
    created_stock_types = _seed_reference_rows(db, models.StockType, SAMPLE_REFERENCE_DATA["stock_types"])
    created_asset_types = _seed_reference_rows(db, models.AssetTypeRef, SAMPLE_REFERENCE_DATA["asset_types"])
    created_asset_statuses = _seed_reference_rows(db, models.AssetStatusRef, SAMPLE_REFERENCE_DATA["asset_statuses"])
    created_license_statuses = _seed_reference_rows(db, models.LicenseStatusRef, SAMPLE_REFERENCE_DATA["license_statuses"])
    created_renewal_cycles = _seed_reference_rows(db, models.RenewalCycleRef, SAMPLE_REFERENCE_DATA["renewal_cycles"])
    db.commit()
    return schemas.SampleReferenceSeedResult(
        created_categories=created_categories,
        created_vendors=created_vendors,
        created_locations=created_locations,
        created_stock_types=created_stock_types,
        created_asset_types=created_asset_types,
        created_asset_statuses=created_asset_statuses,
        created_license_statuses=created_license_statuses,
        created_renewal_cycles=created_renewal_cycles,
    )


@app.post("/api/v1/assets", response_model=schemas.AssetRead)
def create_asset(payload: schemas.AssetCreate, db: Session = Depends(get_db)):
    return crud.create_asset(db, payload)


@app.get("/api/v1/assets", response_model=list[schemas.AssetRead])
def list_assets(
    q: str | None = None,
    asset_type: str | None = None,
    status: str | None = None,
    category_id: int | None = None,
    vendor_id: int | None = None,
    location_id: int | None = None,
    stock_type_id: int | None = None,
    sort_by: str = Query(default="id", pattern="^(id|asset_tag|name|asset_type|status|purchase_date|purchase_cost|contract_end_date|created_at)$"),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
):
    return crud.list_assets(
        db,
        status=status,
        category_id=category_id,
        vendor_id=vendor_id,
        location_id=location_id,
        stock_type_id=stock_type_id,
        asset_type=asset_type,
        query_text=q,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@app.get("/api/v1/assets/excel-template")
def download_asset_excel_template():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "assets"
    headers = [
        "자산태그",
        "자산명",
        "자산유형",
        "재고 형태",
        "시리얼번호",
        "모델번호",
        "라이선스/플랜",
        "구매일",
        "구매금액",
        "보증만료일",
        "계약시작일",
        "계약종료일",
        "갱신주기",
        "상태",
        "카테고리명",
        "벤더명",
        "위치명",
        "비고",
    ]
    sheet.append(headers)
    categories = SAMPLE_REFERENCE_DATA["categories"]
    vendors = SAMPLE_REFERENCE_DATA["vendors"]
    locations = SAMPLE_REFERENCE_DATA["locations"]
    stock_types = SAMPLE_REFERENCE_DATA["stock_types"]
    status_list = SAMPLE_REFERENCE_DATA["asset_statuses"]
    asset_type_codes = SAMPLE_REFERENCE_DATA["asset_types"]
    models_by_type = {
        "하드웨어": ["ThinkPad T14", "Dell OptiPlex 7000", "HP ProLiant DL380", "Cisco Catalyst 9300", "iPhone 15"],
        "소프트웨어": ["Windows 11 Pro", "M365 Apps", "Adobe Creative Cloud", "JetBrains All Products", "VMware vSphere"],
        "서브스크립션": ["M365 E3", "Google Workspace Business", "Atlassian Jira Premium", "Zoom Business", "AWS Support Plan"],
        "기타": ["전자서명 토큰", "보안키", "테스트장비", "회의실 패널", "기타 SaaS"],
    }

    start_date = date(2025, 1, 1)
    for i in range(1, 121):
        asset_type = asset_type_codes[(i - 1) % len(asset_type_codes)]
        category = categories[(i - 1) % len(categories)]
        vendor = vendors[(i - 1) % len(vendors)]
        location = locations[(i - 1) % len(locations)]
        status = status_list[(i - 1) % len(status_list)]
        stock_type = stock_types[(i - 1) % len(stock_types)]
        model_name = models_by_type[asset_type][(i - 1) % len(models_by_type[asset_type])]

        purchase_date = start_date + timedelta(days=i * 3)
        warranty_expiry = purchase_date + timedelta(days=365 * 3) if asset_type == "하드웨어" else ""
        contract_start = purchase_date if asset_type in {"서브스크립션", "소프트웨어"} else ""
        contract_end = purchase_date + timedelta(days=365) if asset_type in {"서브스크립션", "소프트웨어"} else ""
        renewal_cycle = "연간" if asset_type in {"서브스크립션", "소프트웨어"} else ""
        license_plan = f"{model_name} Plan {(i % 4) + 1}" if asset_type in {"서브스크립션", "소프트웨어"} else ""
        serial_number = f"SN-{i:05d}" if asset_type in {"하드웨어", "기타"} else ""
        price = 300000 + (i * 17500)

        tag_prefix = {
            "하드웨어": "HW",
            "소프트웨어": "SW",
            "서브스크립션": "SUB",
            "기타": "ETC",
        }[asset_type]

        sheet.append(
            [
                f"{tag_prefix}-{i:04d}",
                f"{model_name} #{i}",
                asset_type,
                stock_type,
                serial_number,
                model_name,
                license_plan,
                purchase_date.isoformat(),
                price,
                warranty_expiry.isoformat() if warranty_expiry else "",
                contract_start.isoformat() if contract_start else "",
                contract_end.isoformat() if contract_end else "",
                renewal_cycle,
                status,
                category,
                vendor,
                location,
                f"샘플 데이터 {i}",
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


@app.post("/api/v1/assets/import-excel", response_model=schemas.AssetExcelImportResult)
async def import_assets_excel(file: UploadFile = File(...), db: Session = Depends(get_db)):
    payload = await file.read()
    return crud.import_assets_from_excel(db, payload)


@app.get("/api/v1/licenses/excel-template")
def download_license_excel_template():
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
    vendors = SAMPLE_REFERENCE_DATA["vendors"]
    softwares = ["M365 E3", "Adobe Creative Cloud", "Atlassian Jira Premium", "Zoom Business", "Google Workspace"]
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
        status = "만료" if i % 9 == 0 else "사용중"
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


@app.post("/api/v1/licenses/import-excel", response_model=schemas.LicenseExcelImportResult)
async def import_licenses_excel(file: UploadFile = File(...), db: Session = Depends(get_db)):
    payload = await file.read()
    return crud.import_licenses_from_excel(db, payload)


@app.get("/api/v1/licenses/export-excel")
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
    status_label = {"active": "사용중", "expired": "만료"}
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


@app.get("/api/v1/assets/export-excel")
def export_assets_excel(
    q: str | None = None,
    asset_type: str | None = None,
    status: str | None = None,
    category_id: int | None = None,
    vendor_id: int | None = None,
    location_id: int | None = None,
    stock_type_id: int | None = None,
    sort_by: str = Query(default="id", pattern="^(id|asset_tag|name|asset_type|status|purchase_date|purchase_cost|contract_end_date|created_at)$"),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
):
    assets = crud.list_assets(
        db,
        status=status,
        category_id=category_id,
        vendor_id=vendor_id,
        location_id=location_id,
        stock_type_id=stock_type_id,
        asset_type=asset_type,
        query_text=q,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "assets"
    headers = [
        "ID",
        "자산태그",
        "자산명",
        "자산유형",
        "재고 형태",
        "상태",
        "시리얼번호",
        "모델번호",
        "라이선스/플랜",
        "구매일",
        "구매금액",
        "보증만료일",
        "계약시작일",
        "계약종료일",
        "갱신주기",
        "카테고리ID",
        "벤더ID",
        "위치ID",
        "비고",
        "등록일시",
    ]
    sheet.append(headers)
    for a in assets:
        sheet.append(
            [
                a.id,
                a.asset_tag,
                a.name,
                a.asset_type,
                a.stock_type.name if getattr(a, "stock_type", None) else None,
                a.status.value if hasattr(a.status, "value") else str(a.status),
                a.serial_number,
                a.model_number,
                a.license_plan,
                a.purchase_date.isoformat() if a.purchase_date else None,
                a.purchase_cost,
                a.warranty_expiry.isoformat() if a.warranty_expiry else None,
                a.contract_start_date.isoformat() if a.contract_start_date else None,
                a.contract_end_date.isoformat() if a.contract_end_date else None,
                a.renewal_cycle,
                a.category_id,
                a.vendor_id,
                a.location_id,
                a.notes,
                a.created_at.isoformat() if a.created_at else None,
            ]
        )

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="assets-export.xlsx"'},
    )


@app.get("/api/v1/assets/{asset_id}", response_model=schemas.AssetRead)
def get_asset(asset_id: int, db: Session = Depends(get_db)):
    return crud.get_asset_or_404(db, asset_id)


@app.patch("/api/v1/assets/{asset_id}", response_model=schemas.AssetRead)
def update_asset(asset_id: int, payload: schemas.AssetUpdate, db: Session = Depends(get_db)):
    return crud.update_asset(db, asset_id, payload)


@app.get("/api/v1/assets/{asset_id}/history", response_model=list[schemas.AssetHistoryRead])
def get_asset_history(asset_id: int, db: Session = Depends(get_db)):
    return crud.list_asset_histories(db, asset_id)


@app.patch("/api/v1/assets/{asset_id}/memo", response_model=schemas.AssetRead)
def update_asset_memo(asset_id: int, payload: schemas.AssetMemoUpdate, db: Session = Depends(get_db)):
    return crud.update_asset_memo(db, asset_id, payload.notes)


@app.post("/api/v1/assets/{asset_id}/assign", response_model=schemas.AssignmentRead)
def assign_asset(asset_id: int, payload: schemas.AssignmentCreate, db: Session = Depends(get_db)):
    return crud.assign_asset(db, asset_id, payload)


@app.post("/api/v1/assets/{asset_id}/checkin", response_model=schemas.AssignmentRead)
def checkin_asset(asset_id: int, db: Session = Depends(get_db)):
    return crud.checkin_asset(db, asset_id)


@app.post("/api/v1/licenses", response_model=schemas.LicenseRead)
def create_license(payload: schemas.LicenseCreate, db: Session = Depends(get_db)):
    return crud.create_license(db, payload)


@app.get("/api/v1/licenses", response_model=list[schemas.LicenseRead])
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


@app.get("/api/v1/licenses/{license_id}", response_model=schemas.LicenseRead)
def get_license(license_id: int, db: Session = Depends(get_db)):
    return crud.get_license_or_404(db, license_id)


@app.patch("/api/v1/licenses/{license_id}", response_model=schemas.LicenseRead)
def update_license(license_id: int, payload: schemas.LicenseUpdate, db: Session = Depends(get_db)):
    return crud.update_license(db, license_id, payload)


@app.get("/api/v1/licenses/{license_id}/history", response_model=list[schemas.LicenseHistoryRead])
def get_license_history(license_id: int, db: Session = Depends(get_db)):
    return crud.list_license_histories(db, license_id)


@app.patch("/api/v1/licenses/{license_id}/memo", response_model=schemas.LicenseRead)
def update_license_memo(license_id: int, payload: schemas.LicenseMemoUpdate, db: Session = Depends(get_db)):
    return crud.update_license_memo(db, license_id, payload.notes)


@app.get("/api/v1/dashboard/summary", response_model=schemas.DashboardSummary)
def get_dashboard_summary(db: Session = Depends(get_db)):
    return crud.dashboard_summary(db)


@app.get("/api/v1/dashboard/monitor", response_model=schemas.DashboardMonitor)
def get_dashboard_monitor(db: Session = Depends(get_db)):
    return crud.dashboard_monitor(db)
