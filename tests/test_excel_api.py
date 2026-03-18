from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy.orm import Session

from app import models
from app.database import SessionLocal
from app.main import app


def _login(client: TestClient, username: str = "admin", password: str = "admin1234!") -> dict[str, str]:
    response = client.post("/login", data={"username": username, "password": password}, follow_redirects=False)
    assert response.status_code == 303
    csrf_token = client.cookies.get("itam_csrf")
    assert csrf_token
    return {"X-CSRF-Token": csrf_token, "Origin": "http://testserver"}


def _create_writer_user(client: TestClient, headers: dict[str, str], username: str, password: str, role: str = "asset_manager"):
    response = client.post(
        "/api/v1/admin/users",
        json={"username": username, "password": password, "role": role, "is_active": True},
        headers=headers,
    )
    assert response.status_code == 200
    return response.json()


def _ensure_excel_references() -> dict[str, str]:
    with SessionLocal() as db:
        assert isinstance(db, Session)

        def ensure_named(model_cls, name: str, **extra):
            row = db.query(model_cls).filter(model_cls.name == name).first()
            if row:
                return row
            payload = {"name": name, **extra}
            row = model_cls(**payload)
            db.add(row)
            db.flush()
            return row

        asset_type = ensure_named(models.AssetTypeRef, "서버", sort_order=1)
        asset_status = ensure_named(models.AssetStatusRef, "운영", sort_order=1)
        category = ensure_named(models.Category, "서버", sort_order=1)
        work_group = ensure_named(models.WorkGroup, "E2E 그룹", sort_order=1)
        location = ensure_named(models.Location, "E2E 위치", sort_order=1)
        stock_type = ensure_named(models.StockType, "EA", sort_order=1)
        renewal = ensure_named(models.RenewalCycleRef, "연간", sort_order=1)
        license_status = ensure_named(models.LicenseStatusRef, "사용중", sort_order=1, badge_tone="info")

        ownership_tab = db.query(models.CustomReferenceTab).filter(models.CustomReferenceTab.name == "자산소유권").first()
        if not ownership_tab:
            ownership_tab = models.CustomReferenceTab(key="ownership-test", name="자산소유권", sort_order=1)
            db.add(ownership_tab)
            db.flush()
        ownership_item = (
            db.query(models.CustomReferenceItem)
            .filter(models.CustomReferenceItem.tab_id == ownership_tab.id, models.CustomReferenceItem.name == "자가")
            .first()
        )
        if not ownership_item:
            ownership_item = models.CustomReferenceItem(tab_id=ownership_tab.id, name="자가", sort_order=1)
            db.add(ownership_item)
            db.flush()

        db.commit()
        return {
            "asset_type": asset_type.name,
            "asset_status": asset_status.name,
            "category": category.name,
            "work_group": work_group.name,
            "location": location.name,
            "stock_type": stock_type.name,
            "renewal": renewal.name,
            "ownership": ownership_item.name,
            "license_status": license_status.name,
        }


def _build_asset_workbook_bytes() -> tuple[bytes, str, str]:
    run_id = uuid4().hex[:8].upper()
    asset_tag = f"MNG-T-{run_id}"
    asset_name = f"Test Asset {run_id}"
    refs = _ensure_excel_references()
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

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "현재_S2B(수정)"
    sheet.append(headers)
    sheet.append(
        [
            f"FA-T-{run_id}",
            asset_tag,
            "1",
            "N",
            "테스트팀",
            refs["category"],
            refs["asset_type"],
            asset_name,
            "PowerEdge R760",
            f"host-{run_id.lower()}",
            refs["work_group"],
            "10.0.10.10",
            "",
            "1",
            refs["stock_type"],
            "",
            "",
            refs["renewal"],
            refs["ownership"],
            "2026-03-01",
            "2026-03-01",
            "2027-03-01",
            "정상",
            refs["asset_status"],
            refs["location"],
            "3층 서버실",
            "R-01",
            "Dell",
            "Regression Test",
            "1000000",
            "",
            "2028-03-01",
            "Linux",
            "1.0",
            f"SN-{run_id}",
            "Intel Xeon",
            "16",
            "256",
            "128",
            "8",
            "4",
            "4096",
            "1024",
            "10.0.10.11",
            "",
            "Rack Server",
            "자동화 테스트",
            "테스트엔지니어",
            "NovaSphere Ops",
            "검증용",
        ]
    )
    payload = BytesIO()
    workbook.save(payload)
    return payload.getvalue(), sheet.title, asset_tag


def _build_license_workbook_bytes() -> tuple[bytes, str, str]:
    run_id = uuid4().hex[:8].upper()
    software_name = f"Test License {run_id}"
    license_key = f"LIC-{run_id}"
    refs = _ensure_excel_references()

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "licenses"
    sheet.append(["소프트웨어명", "라이선스 키", "총 라이선스 수량", "사용 라이선스 수량", "벤더명", "상태", "비고"])
    sheet.append([software_name, license_key, 30, 5, "NovaSphere", refs["license_status"], "자동화 테스트"])
    payload = BytesIO()
    workbook.save(payload)
    return payload.getvalue(), software_name, license_key


def test_asset_excel_preview_rejects_invalid_workbook():
    with TestClient(app) as client:
        headers = _login(client)

        response = client.post(
            "/api/v1/assets/import-excel/preview",
            files={"file": ("bad.xlsx", b"not-an-excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"replace_existing": "false", "sheet_name": "현재_S2B(수정)"},
            headers=headers,
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "엑셀 파일을 읽을 수 없습니다."


def test_license_excel_import_rejects_invalid_workbook():
    with TestClient(app) as client:
        headers = _login(client)

        response = client.post(
            "/api/v1/licenses/import-excel",
            files={"file": ("bad.xlsx", b"not-an-excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            headers=headers,
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "엑셀 파일을 읽을 수 없습니다."


def test_asset_excel_preview_and_import_accept_valid_workbook():
    with TestClient(app) as client:
        headers = _login(client)
        payload, sheet_name, asset_tag = _build_asset_workbook_bytes()

        preview = client.post(
            "/api/v1/assets/import-excel/preview",
            files={"file": ("assets.xlsx", payload, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"replace_existing": "false", "sheet_name": sheet_name},
            headers=headers,
        )

        assert preview.status_code == 200
        body = preview.json()
        assert body["imported_count"] == 1
        assert body["errors"] == []
        assert body["preview_token"]

        commit = client.post(
            "/api/v1/assets/import-excel",
            files={"file": ("assets.xlsx", payload, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"replace_existing": "false", "sheet_name": sheet_name, "preview_token": body["preview_token"]},
            headers=headers,
        )

        assert commit.status_code == 200
        assert commit.json()["imported_count"] == 1

        listing = client.get("/api/v1/assets", params={"q": asset_tag})
        assert listing.status_code == 200
        assert any(item["asset_tag"] == asset_tag for item in listing.json())


def test_asset_excel_import_preview_token_is_bound_to_user_and_rejects_tampering():
    with TestClient(app) as admin_client:
        admin_headers = _login(admin_client)
        payload, sheet_name, _ = _build_asset_workbook_bytes()
        suffix = uuid4().hex[:8]
        _create_writer_user(admin_client, admin_headers, f"excel-manager-{suffix}", "Manager123!")

        preview = admin_client.post(
            "/api/v1/assets/import-excel/preview",
            files={"file": ("assets.xlsx", payload, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"replace_existing": "false", "sheet_name": sheet_name},
            headers=admin_headers,
        )
        assert preview.status_code == 200
        preview_token = preview.json()["preview_token"]

        tampered_token = f"{preview_token}tampered"
        tampered_import = admin_client.post(
            "/api/v1/assets/import-excel",
            files={"file": ("assets.xlsx", payload, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"replace_existing": "false", "sheet_name": sheet_name, "preview_token": tampered_token},
            headers=admin_headers,
        )
        assert tampered_import.status_code == 400
        assert tampered_import.json()["detail"] == "사전검증이 필요합니다. 먼저 사전검증을 수행해주세요."

        with TestClient(app) as manager_client:
            manager_headers = _login(manager_client, f"excel-manager-{suffix}", "Manager123!")
            cross_user_import = manager_client.post(
                "/api/v1/assets/import-excel",
                files={"file": ("assets.xlsx", payload, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
                data={"replace_existing": "false", "sheet_name": sheet_name, "preview_token": preview_token},
                headers=manager_headers,
            )
            assert cross_user_import.status_code == 400
            assert cross_user_import.json()["detail"] == "사전검증을 수행한 사용자와 현재 사용자가 다릅니다. 다시 사전검증을 수행해주세요."


def test_license_excel_import_accepts_valid_workbook():
    with TestClient(app) as client:
        headers = _login(client)
        payload, software_name, license_key = _build_license_workbook_bytes()

        response = client.post(
            "/api/v1/licenses/import-excel",
            files={"file": ("licenses.xlsx", payload, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            headers=headers,
        )

        assert response.status_code == 200
        body = response.json()
        assert body["imported_count"] == 1
        assert body["skipped_count"] == 0
        assert body["errors"] == []

        listing = client.get("/api/v1/licenses", params={"q": license_key})
        assert listing.status_code == 200
        assert any(item["software_name"] == software_name for item in listing.json())


def test_asset_excel_template_uses_db_owned_reference_values_for_ownership():
    with TestClient(app) as client:
        headers = _login(client)

        with SessionLocal() as db:
            ownership_tab = db.query(models.CustomReferenceTab).filter(models.CustomReferenceTab.name == "자산소유권").first()
            if not ownership_tab:
                ownership_tab = models.CustomReferenceTab(key=f"ownership-{uuid4().hex[:8]}", name="자산소유권", sort_order=1)
                db.add(ownership_tab)
                db.flush()
            ownership_item = (
                db.query(models.CustomReferenceItem)
                .filter(models.CustomReferenceItem.tab_id == ownership_tab.id, models.CustomReferenceItem.name == "자가")
                .first()
            )
            if not ownership_item:
                db.add(models.CustomReferenceItem(tab_id=ownership_tab.id, name="자가", sort_order=1))
            vendor = db.query(models.Vendor).filter(models.Vendor.name == "템플릿 벤더").first()
            if not vendor:
                db.add(models.Vendor(name="템플릿 벤더", sort_order=1))
            db.commit()

        response = client.get("/api/v1/assets/excel-template", headers=headers)
        assert response.status_code == 200

        workbook = load_workbook(filename=BytesIO(response.content), data_only=True)
        sheet = workbook.active
        assert sheet["S2"].value == "자가"
        assert sheet["S2"].value != "템플릿 벤더"


def test_asset_excel_import_uses_db_default_asset_type_and_status_when_columns_are_missing():
    with TestClient(app) as client:
        headers = _login(client)
        run_id = uuid4().hex[:8]

        with SessionLocal() as db:
            asset_type = db.query(models.AssetTypeRef).filter(models.AssetTypeRef.name == f"서버-{run_id}").first()
            if not asset_type:
                db.add(models.AssetTypeRef(name=f"서버-{run_id}", sort_order=0))
            asset_status = db.query(models.AssetStatusRef).filter(models.AssetStatusRef.name == f"운영-{run_id}").first()
            if not asset_status:
                db.add(
                    models.AssetStatusRef(
                        name=f"운영-{run_id}",
                        system_key="assigned",
                        badge_tone="info",
                        sort_order=0,
                    )
                )
            db.commit()

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "assets"
        asset_tag = f"GEN-{run_id}"
        sheet.append(["asset_tag", "name"])
        sheet.append([asset_tag, f"generic asset {run_id}"])
        payload = BytesIO()
        workbook.save(payload)
        file_bytes = payload.getvalue()

        preview = client.post(
            "/api/v1/assets/import-excel/preview",
            files={"file": ("generic.xlsx", file_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"replace_existing": "false"},
            headers=headers,
        )
        assert preview.status_code == 200
        preview_body = preview.json()
        assert preview_body["errors"] == []

        commit = client.post(
            "/api/v1/assets/import-excel",
            files={"file": ("generic.xlsx", file_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"replace_existing": "false", "preview_token": preview_body["preview_token"]},
            headers=headers,
        )
        assert commit.status_code == 200
        assert commit.json()["imported_count"] == 1

        listing = client.get("/api/v1/assets", params={"q": asset_tag}, headers=headers)
        assert listing.status_code == 200
        items = listing.json()
        assert len(items) == 1
        assert items[0]["asset_type"] == f"서버-{run_id}"
        assert items[0]["status"] == f"운영-{run_id}"


def test_asset_excel_import_requires_db_asset_type_when_column_is_missing():
    with TestClient(app) as client:
        headers = _login(client)
        run_id = uuid4().hex[:8]
        existing_asset_types: list[tuple[str, str | None, int]] = []

        with SessionLocal() as db:
            existing_asset_types = [
                (row.name, row.description, row.sort_order)
                for row in db.query(models.AssetTypeRef).order_by(models.AssetTypeRef.id.asc()).all()
            ]
            db.query(models.Asset).delete()
            db.query(models.AssetTypeRef).delete()
            asset_status = db.query(models.AssetStatusRef).filter(models.AssetStatusRef.name == f"보관-{run_id}").first()
            if not asset_status:
                db.add(
                    models.AssetStatusRef(
                        name=f"보관-{run_id}",
                        system_key="in_stock",
                        badge_tone="success",
                        sort_order=0,
                    )
                )
            db.commit()

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "assets"
        sheet.append(["asset_tag", "name"])
        sheet.append([f"NO-TYPE-{run_id}", f"missing type {run_id}"])
        payload = BytesIO()
        workbook.save(payload)
        try:
            preview = client.post(
                "/api/v1/assets/import-excel/preview",
                files={"file": ("missing-type.xlsx", payload.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
                data={"replace_existing": "false"},
                headers=headers,
            )

            assert preview.status_code == 200
            errors = preview.json()["errors"]
            assert len(errors) == 1
            assert "자산 유형 기준정보가 없습니다. 기준정보를 먼저 등록하세요." in errors[0]
        finally:
            with SessionLocal() as db:
                db.query(models.AssetTypeRef).delete()
                for name, description, sort_order in existing_asset_types:
                    db.add(models.AssetTypeRef(name=name, description=description, sort_order=sort_order))
                db.commit()


def test_asset_excel_import_rolls_back_assets_and_custom_reference_changes_on_failure():
    with TestClient(app) as client:
        headers = _login(client)
        refs = _ensure_excel_references()
        suffix = uuid4().hex[:8]
        baseline_tag = f"ROLLBACK-BASE-{suffix}"

        create_baseline = client.post(
            "/api/v1/assets",
            json={
                "asset_tag": baseline_tag,
                "name": f"baseline asset {suffix}",
                "asset_type": refs["asset_type"],
                "status": refs["asset_status"],
                "asset_meta": {"자산소유권": refs["ownership"]},
            },
            headers=headers,
        )
        assert create_baseline.status_code == 200

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "assets"
        sheet.append(["asset_tag", "name", "asset_type", "status", "ownership_name"])
        sheet.append([f"ROLLBACK-NEW-{suffix}", f"valid row {suffix}", refs["asset_type"], refs["asset_status"], f"신규소유권-{suffix}"])
        sheet.append([f"ROLLBACK-BAD-{suffix}", f"invalid row {suffix}", "없는유형", refs["asset_status"], ""])
        payload = BytesIO()
        workbook.save(payload)
        file_bytes = payload.getvalue()

        preview = client.post(
            "/api/v1/assets/import-excel/preview",
            files={"file": ("rollback.xlsx", file_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"replace_existing": "true"},
            headers=headers,
        )
        assert preview.status_code == 200
        preview_body = preview.json()
        assert preview_body["imported_count"] == 0
        assert any("등록되지 않은 자산 유형입니다: 없는유형" in error for error in preview_body["errors"])
        assert any(f"자산소유권 기준정보 자동 추가 -> 신규소유권-{suffix}" in warning for warning in preview_body["warnings"])

        commit = client.post(
            "/api/v1/assets/import-excel",
            files={"file": ("rollback.xlsx", file_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"replace_existing": "true", "preview_token": preview_body["preview_token"]},
            headers=headers,
        )
        assert commit.status_code == 200
        commit_body = commit.json()
        assert commit_body["imported_count"] == 0
        assert any("등록되지 않은 자산 유형입니다: 없는유형" in error for error in commit_body["errors"])

        listing = client.get("/api/v1/assets", params={"q": f"ROLLBACK-"}, headers=headers)
        assert listing.status_code == 200
        listed_tags = {item["asset_tag"] for item in listing.json()}
        assert baseline_tag in listed_tags
        assert f"ROLLBACK-NEW-{suffix}" not in listed_tags

        with SessionLocal() as db:
            ownership_tab = db.query(models.CustomReferenceTab).filter(models.CustomReferenceTab.name == "자산소유권").first()
            assert ownership_tab is not None
            rollback_item = (
                db.query(models.CustomReferenceItem)
                .filter(
                    models.CustomReferenceItem.tab_id == ownership_tab.id,
                    models.CustomReferenceItem.name == f"신규소유권-{suffix}",
                )
                .first()
            )
            assert rollback_item is None


def test_asset_excel_sheets_and_export_endpoints_return_expected_workbooks():
    with TestClient(app) as client:
        headers = _login(client)
        refs = _ensure_excel_references()
        suffix = uuid4().hex[:8]

        workbook = Workbook()
        primary = workbook.active
        primary.title = "첫번째"
        primary.append(["asset_tag", "name"])
        primary.append([f"SHEET-{suffix}", f"sheet asset {suffix}"])
        second = workbook.create_sheet("두번째")
        second.append(["asset_tag", "name"])
        second.append([f"SHEET-ALT-{suffix}", f"sheet asset alt {suffix}"])
        payload = BytesIO()
        workbook.save(payload)

        sheet_list = client.post(
            "/api/v1/assets/import-excel/sheets",
            files={"file": ("multi-sheet.xlsx", payload.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            headers=headers,
        )
        assert sheet_list.status_code == 200
        assert sheet_list.json() == {"sheet_names": ["첫번째", "두번째"], "default_sheet": "첫번째"}

        asset_tag = f"EXPORT-ASSET-{suffix}"
        create_asset = client.post(
            "/api/v1/assets",
            json={
                "asset_tag": asset_tag,
                "name": f"export asset {suffix}",
                "asset_type": refs["asset_type"],
                "status": refs["asset_status"],
                "asset_meta": {"자산소유권": refs["ownership"]},
            },
            headers=headers,
        )
        assert create_asset.status_code == 200

        license_key = f"EXPORT-LIC-{suffix}"
        create_license = client.post(
            "/api/v1/licenses",
            json={
                "software_name": f"export license {suffix}",
                "license_key": license_key,
                "seats_total": 25,
                "seats_used": 4,
                "status": refs["license_status"],
            },
            headers=headers,
        )
        assert create_license.status_code == 200

        asset_export = client.get("/api/v1/assets/export-excel", params={"q": asset_tag}, headers=headers)
        assert asset_export.status_code == 200
        asset_book = load_workbook(filename=BytesIO(asset_export.content), data_only=True)
        asset_sheet = asset_book.active
        assert asset_sheet.title == "현재_S2B(수정)"
        assert asset_sheet["B2"].value == asset_tag
        assert asset_sheet["H2"].value == f"export asset {suffix}"

        license_export = client.get("/api/v1/licenses/export-excel", params={"q": license_key}, headers=headers)
        assert license_export.status_code == 200
        license_book = load_workbook(filename=BytesIO(license_export.content), data_only=True)
        license_sheet = license_book.active
        assert license_sheet.title == "licenses"
        assert license_sheet["B2"].value == f"export license {suffix}"
        assert license_sheet["C2"].value == license_key
