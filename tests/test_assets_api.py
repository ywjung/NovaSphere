from fastapi.testclient import TestClient
from io import BytesIO
from openpyxl import Workbook
from uuid import uuid4

from app import models
from app.database import SessionLocal
from app.main import app  # noqa: E402


def _login(client: TestClient, username: str = "admin", password: str = "admin1234!"):
    response = client.post("/login", data={"username": username, "password": password}, follow_redirects=False)
    assert response.status_code == 303
    csrf_token = client.cookies.get("itam_csrf")
    assert csrf_token
    client.headers.update({"X-CSRF-Token": csrf_token, "Origin": "http://testserver"})


def _create_asset(client: TestClient, asset_tag: str, name: str, asset_meta: dict[str, str] | None = None, **extra):
    payload = {"asset_tag": asset_tag, "name": name, **extra}
    if asset_meta is not None:
        payload["asset_meta"] = asset_meta
    response = client.post("/api/v1/assets", json=payload)
    assert response.status_code == 200
    return response.json()


def _seed_reference_data(client: TestClient):
    response = client.post("/api/v1/references/seed-from-sample")
    assert response.status_code == 200


def _create_vendor(client: TestClient, name: str):
    response = client.post("/api/v1/vendors", json={"name": name})
    assert response.status_code == 200
    return response.json()


def _create_category(client: TestClient, name: str):
    response = client.post("/api/v1/categories", json={"name": name})
    assert response.status_code == 200
    return response.json()


def _create_location(client: TestClient, name: str):
    response = client.post("/api/v1/locations", json={"name": name})
    assert response.status_code == 200
    return response.json()


def _create_work_group(client: TestClient, name: str):
    response = client.post("/api/v1/work-groups", json={"name": name})
    assert response.status_code == 200
    return response.json()


def _create_stock_type(client: TestClient, name: str):
    response = client.post("/api/v1/stock-types", json={"name": name})
    assert response.status_code == 200
    return response.json()


def test_assets_page_returns_paginated_rows():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        for i in range(12):
            _create_asset(client, f"pytest-page-{suffix}-{i + 1}", f"pytest-page-asset-{i + 1}")

        response = client.get(
            "/api/v1/assets/page",
            params={"q": f"pytest-page-{suffix}-", "page": 1, "page_size": 10, "sort_by": "id", "sort_order": "desc"},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 12
        assert payload["page"] == 1
        assert payload["page_size"] == 10
        assert len(payload["items"]) == 10
        assert payload["items"][0]["id"] > payload["items"][1]["id"]


def test_assets_page_note_filter_uses_asset_meta():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        _create_asset(client, f"pytest-meta-{suffix}-1", "pytest-meta-asset-1", {"자산소유": "자체"})
        _create_asset(client, f"pytest-meta-{suffix}-2", "pytest-meta-asset-2", {"자산소유": "외주"})

        response = client.get(
            "/api/v1/assets/page",
            params={"q": f"pytest-meta-{suffix}-", "note_filter": "자산소유: 자체", "page": 1, "page_size": 50},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 1
        assert len(payload["items"]) == 1
        assert payload["items"][0]["asset_tag"] == f"pytest-meta-{suffix}-1"
        assert payload["items"][0]["asset_meta"]["자산소유"] == "자체"


def test_assets_page_searches_reference_names():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        category = _create_category(client, f"검색분류-{suffix}")
        location = _create_location(client, f"검색위치-{suffix}")
        work_group = _create_work_group(client, f"검색업무-{suffix}")
        stock_type = _create_stock_type(client, f"검색재고-{suffix}")
        created = _create_asset(
            client,
            f"pytest-ref-search-{suffix}",
            f"pytest-ref-search-asset-{suffix}",
            category_id=category["id"],
            location_id=location["id"],
            work_group_id=work_group["id"],
            stock_type_id=stock_type["id"],
        )

        for query_text in (category["name"], location["name"], work_group["name"], stock_type["name"]):
            response = client.get("/api/v1/assets/page", params={"q": query_text, "page": 1, "page_size": 50})
            assert response.status_code == 200
            payload = response.json()
            assert payload["total"] == 1
            assert payload["items"][0]["asset_tag"] == created["asset_tag"]


def test_assets_page_supports_reference_sort_keys_for_page_and_export():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        vendor_a = _create_vendor(client, f"AlphaVendor-{suffix}")
        vendor_z = _create_vendor(client, f"ZuluVendor-{suffix}")
        prefix = f"pytest-vendor-sort-{suffix}"

        first = _create_asset(client, f"{prefix}-1", "vendor sort one", vendor_id=vendor_z["id"])
        second = _create_asset(client, f"{prefix}-2", "vendor sort two", vendor_id=vendor_a["id"])

        asc_response = client.get(
            "/api/v1/assets/page",
            params={"q": prefix, "page": 1, "page_size": 50, "sort_by": "vendor", "sort_order": "asc"},
        )
        assert asc_response.status_code == 200
        asc_items = asc_response.json()["items"]
        assert [item["asset_tag"] for item in asc_items[:2]] == [second["asset_tag"], first["asset_tag"]]

        desc_response = client.get(
            "/api/v1/assets/page",
            params={"q": prefix, "page": 1, "page_size": 50, "sort_by": "vendor", "sort_order": "desc"},
        )
        assert desc_response.status_code == 200
        desc_items = desc_response.json()["items"]
        assert [item["asset_tag"] for item in desc_items[:2]] == [first["asset_tag"], second["asset_tag"]]

        export_response = client.get(
            "/api/v1/assets/export-excel",
            params={"q": prefix, "sort_by": "vendor", "sort_order": "asc"},
        )
        assert export_response.status_code == 200
        assert (
            export_response.headers["content-type"]
            == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )


def test_update_asset_accepts_asset_meta_and_legacy_list_header():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        created = _create_asset(client, f"pytest-update-{suffix}-1", "pytest-update-asset-1")

        update_response = client.patch(
            f"/api/v1/assets/{created['id']}",
            json={"asset_meta": {"자산분류": "서버", "메모": "점검필요"}},
        )
        assert update_response.status_code == 200
        updated = update_response.json()
        assert updated["asset_meta"]["자산분류"] == "서버"
        assert updated["asset_meta"]["메모"] == "점검필요"
        assert "자산분류: 서버" in (updated.get("notes") or "")

        list_response = client.get("/api/v1/assets", params={"q": f"pytest-update-{suffix}-1"})
        assert list_response.status_code == 200
        assert list_response.headers.get("X-API-Notice") is not None


def test_asset_normalized_fields_are_exposed_and_searchable():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        hostname = f"host-{suffix}"
        fixed_asset_number = f"FA-{suffix}"
        created = _create_asset(
            client,
            f"pytest-normalized-{suffix}",
            f"pytest-normalized-asset-{suffix}",
            asset_meta={
                "고정자산번호": fixed_asset_number,
                "자산소유": "자체",
                "자산소유권": "리스",
                "HOSTNAME": hostname,
                "운영IP": "10.1.1.10",
                "기타IP": "10.1.1.11",
                "제작사": "Acme",
                "유지관리업체": "OpsCo",
            },
        )

        assert created["fixed_asset_number"] == fixed_asset_number
        assert created["asset_ownership"] == "자체"
        assert created["ownership_name"] == "리스"
        assert created["hostname"] == hostname
        assert created["operating_ip"] == "10.1.1.10"
        assert created["other_ip"] == "10.1.1.11"
        assert created["manufacturer"] == "Acme"
        assert created["maintenance_company"] == "OpsCo"

        search_response = client.get("/api/v1/assets/page", params={"q": hostname, "page": 1, "page_size": 50})
        assert search_response.status_code == 200
        payload = search_response.json()
        assert payload["total"] == 1
        assert payload["items"][0]["asset_tag"] == created["asset_tag"]

        fixed_asset_response = client.get("/api/v1/assets/page", params={"q": fixed_asset_number, "page": 1, "page_size": 50})
        assert fixed_asset_response.status_code == 200
        fixed_asset_payload = fixed_asset_response.json()
        assert fixed_asset_payload["total"] == 1
        assert fixed_asset_payload["items"][0]["fixed_asset_number"] == fixed_asset_number


def test_asset_create_accepts_normalized_fields_and_syncs_asset_meta():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        created = _create_asset(
            client,
            f"pytest-direct-{suffix}",
            f"pytest-direct-asset-{suffix}",
            fixed_asset_number=f"FA-DIRECT-{suffix}",
            asset_ownership="외주",
            ownership_name="임대",
            hostname=f"direct-{suffix}",
            operating_ip="10.2.0.5",
            manufacturer="Nova",
            maintenance_company="ManagedCo",
        )

        assert created["asset_meta"]["고정자산번호"] == f"FA-DIRECT-{suffix}"
        assert created["asset_meta"]["자산소유"] == "외주"
        assert created["asset_meta"]["자산소유권"] == "임대"
        assert created["asset_meta"]["HOSTNAME"] == f"direct-{suffix}"
        assert created["asset_meta"]["운영IP"] == "10.2.0.5"
        assert created["asset_meta"]["제작사"] == "Nova"
        assert created["asset_meta"]["유지관리업체"] == "ManagedCo"


def test_asset_create_trims_required_fields_and_rejects_blank_values():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]

        create_response = client.post(
            "/api/v1/assets",
            json={"asset_tag": f"  pytest-trim-{suffix}  ", "name": "  pytest trim asset  "},
        )
        assert create_response.status_code == 200
        created = create_response.json()
        assert created["asset_tag"] == f"pytest-trim-{suffix}"
        assert created["name"] == "pytest trim asset"

        blank_response = client.post("/api/v1/assets", json={"asset_tag": "   ", "name": "   "})
        assert blank_response.status_code == 400
        assert blank_response.json()["detail"] == "자산태그는 비워둘 수 없습니다."


def test_asset_create_context_returns_field_layout_and_reference_catalog():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]

        create_tab = client.post("/api/v1/custom-reference-tabs", json={"name": f"운영분류-{suffix}"})
        assert create_tab.status_code == 200
        custom_tab = create_tab.json()

        create_item = client.post(
            f"/api/v1/custom-reference-tabs/{custom_tab['id']}/items",
            json={"name": f"핵심-{suffix}", "description": "critical"},
        )
        assert create_item.status_code == 200

        response = client.get("/api/v1/assets/create-context")
        assert response.status_code == 200
        payload = response.json()

        field_keys = {item["field_key"] for item in payload["field_layout"]}
        assert "asset_tag" in field_keys
        assert "name" in field_keys
        assert isinstance(payload["reference_catalog"]["categories"], list)
        custom_bundle = next(row for row in payload["reference_catalog"]["custom_tabs"] if row["id"] == custom_tab["id"])
        assert custom_bundle["name"] == f"운영분류-{suffix}"
        assert custom_bundle["items"][0]["name"] == f"핵심-{suffix}"


def test_asset_update_trims_required_fields():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        created = _create_asset(client, f"pytest-update-trim-{suffix}", "before trim")

        update_response = client.patch(
            f"/api/v1/assets/{created['id']}",
            json={"asset_tag": f"  pytest-update-trim-next-{suffix}  ", "name": "  after trim  "},
        )
        assert update_response.status_code == 200
        updated = update_response.json()
        assert updated["asset_tag"] == f"pytest-update-trim-next-{suffix}"
        assert updated["name"] == "after trim"


def test_asset_create_rejects_invalid_reference_ids():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]

        category_response = client.post(
            "/api/v1/assets",
            json={"asset_tag": f"pytest-invalid-category-{suffix}", "name": "invalid category", "category_id": 999999},
        )
        assert category_response.status_code == 400
        assert category_response.json()["detail"] == "기준정보에 등록된 카테고리만 선택할 수 있습니다."

        location_response = client.post(
            "/api/v1/assets",
            json={"asset_tag": f"pytest-invalid-location-{suffix}", "name": "invalid location", "location_id": 999999},
        )
        assert location_response.status_code == 400
        assert location_response.json()["detail"] == "기준정보에 등록된 위치만 선택할 수 있습니다."

        stock_type_response = client.post(
            "/api/v1/assets",
            json={"asset_tag": f"pytest-invalid-stock-{suffix}", "name": "invalid stock type", "stock_type_id": 999999},
        )
        assert stock_type_response.status_code == 400
        assert stock_type_response.json()["detail"] == "기준정보에 등록된 재고 형태만 선택할 수 있습니다."


def test_asset_create_rejects_invalid_custom_reference_selection_when_reference_tab_exists():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        created_tab_id = None
        created_item_names: list[str] = []

        with SessionLocal() as db:
            ownership_tab = db.query(models.CustomReferenceTab).filter(models.CustomReferenceTab.name == "자산소유권").first()
            if not ownership_tab:
                ownership_tab = models.CustomReferenceTab(key=f"ownership-{suffix}", name="자산소유권", sort_order=1)
                db.add(ownership_tab)
                db.flush()
                created_tab_id = ownership_tab.id
            existing_names = {
                row[0]
                for row in db.query(models.CustomReferenceItem.name)
                .filter(models.CustomReferenceItem.tab_id == ownership_tab.id)
                .all()
            }
            required_names = [f"리스-{suffix}"]
            next_order = (
                db.query(models.CustomReferenceItem.sort_order)
                .filter(models.CustomReferenceItem.tab_id == ownership_tab.id)
                .order_by(models.CustomReferenceItem.sort_order.desc(), models.CustomReferenceItem.id.desc())
                .first()
            )
            sort_order = int(next_order[0]) if next_order else 0
            for item_name in required_names:
                if item_name in existing_names:
                    continue
                sort_order += 1
                created_item_names.append(item_name)
                db.add(
                    models.CustomReferenceItem(
                        tab_id=ownership_tab.id,
                        name=item_name,
                        sort_order=sort_order,
                    )
                )
            db.commit()

        try:
            invalid_response = client.post(
                "/api/v1/assets",
                json={"asset_tag": f"pytest-invalid-ownership-{suffix}", "name": "invalid ownership", "ownership_name": "미등록"},
            )
            assert invalid_response.status_code == 400
            assert invalid_response.json()["detail"] == "기준정보에 등록된 자산소유권만 선택할 수 있습니다."

            valid_response = client.post(
                "/api/v1/assets",
                json={"asset_tag": f"pytest-valid-ownership-{suffix}", "name": "valid ownership", "ownership_name": f"리스-{suffix}"},
            )
            assert valid_response.status_code == 200
            assert valid_response.json()["ownership_name"] == f"리스-{suffix}"
        finally:
            with SessionLocal() as db:
                if created_item_names:
                    db.query(models.CustomReferenceItem).filter(
                        models.CustomReferenceItem.tab_id == (created_tab_id or ownership_tab.id),
                        models.CustomReferenceItem.name.in_(created_item_names),
                    ).delete(synchronize_session=False)
                if created_tab_id is not None:
                    db.query(models.CustomReferenceTab).filter(models.CustomReferenceTab.id == created_tab_id).delete(
                        synchronize_session=False
                    )
                db.commit()


def test_asset_create_duplicate_tag_returns_400():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        asset_tag = f"pytest-duplicate-{suffix}"
        _create_asset(client, asset_tag, "first asset")

        duplicate_response = client.post("/api/v1/assets", json={"asset_tag": asset_tag, "name": "second asset"})
        assert duplicate_response.status_code == 400
        assert duplicate_response.json()["detail"] == "중복된 자산태그이거나 유효하지 않은 값입니다."


def test_asset_create_enforces_active_required_meta_field_definition():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        field_key = f"rack_slot_{suffix}"

        create_field_response = client.post(
            "/api/v1/asset-field-definitions",
            json={
                "field_key": field_key,
                "label": "RACK 슬롯",
                "section_key": "infra",
                "storage_kind": "meta",
                "data_type": "text",
                "input_type": "text",
                "is_required": True,
            },
        )
        assert create_field_response.status_code == 200
        created_field = create_field_response.json()

        try:
            missing_response = client.post(
                "/api/v1/assets",
                json={"asset_tag": f"pytest-required-meta-missing-{suffix}", "name": "missing meta"},
            )
            assert missing_response.status_code == 400
            assert missing_response.json()["detail"] == "RACK 슬롯은(는) 필수 입력입니다."

            create_response = client.post(
                "/api/v1/assets",
                json={
                    "asset_tag": f"pytest-required-meta-{suffix}",
                    "name": "with meta",
                    "asset_meta": {field_key: "A-01"},
                },
            )
            assert create_response.status_code == 200
            assert create_response.json()["asset_meta"][field_key] == "A-01"
        finally:
            deactivate_response = client.patch(
                f"/api/v1/asset-field-definitions/{created_field['id']}",
                json={"is_active": False},
            )
            assert deactivate_response.status_code == 200


def test_asset_cannot_be_assigned_twice_without_checkin():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        created = _create_asset(client, f"pytest-assign-{suffix}", "assignable asset")

        first_assign = client.post(
            f"/api/v1/assets/{created['id']}/assign",
            json={"assignee_name": "첫 사용자", "department": "IT"},
        )
        assert first_assign.status_code == 200

        second_assign = client.post(
            f"/api/v1/assets/{created['id']}/assign",
            json={"assignee_name": "두 번째 사용자", "department": "IT"},
        )
        assert second_assign.status_code == 400
        assert second_assign.json()["detail"] == "이미 반출 중인 자산입니다. 먼저 반납 처리하세요."

        checkin_response = client.post(f"/api/v1/assets/{created['id']}/checkin")
        assert checkin_response.status_code == 200

        reassign_response = client.post(
            f"/api/v1/assets/{created['id']}/assign",
            json={"assignee_name": "재할당 사용자", "department": "IT"},
        )
        assert reassign_response.status_code == 200


def test_asset_vendor_is_persisted_searchable_and_counted():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        vendor = _create_vendor(client, f"pytest-vendor-{suffix}")
        other_vendor = _create_vendor(client, f"pytest-vendor-other-{suffix}")

        created = _create_asset(
            client,
            f"pytest-vendor-asset-{suffix}",
            f"pytest-vendor-asset-name-{suffix}",
            vendor_id=vendor["id"],
            asset_ownership="자체",
            ownership_name="리스",
        )

        assert created["vendor_id"] == vendor["id"]
        assert created["ownership_name"] == "리스"

        vendor_search = client.get("/api/v1/assets/page", params={"q": vendor["name"], "page": 1, "page_size": 50})
        assert vendor_search.status_code == 200
        vendor_search_payload = vendor_search.json()
        assert vendor_search_payload["total"] == 1
        assert vendor_search_payload["items"][0]["asset_tag"] == created["asset_tag"]

        vendor_filter = client.get("/api/v1/assets/page", params={"vendor_id": vendor["id"], "page": 1, "page_size": 50})
        assert vendor_filter.status_code == 200
        vendor_filter_payload = vendor_filter.json()
        assert vendor_filter_payload["total"] == 1
        assert vendor_filter_payload["items"][0]["vendor_id"] == vendor["id"]

        other_vendor_filter = client.get("/api/v1/assets/page", params={"vendor_id": other_vendor["id"], "page": 1, "page_size": 50})
        assert other_vendor_filter.status_code == 200
        assert other_vendor_filter.json()["total"] == 0

        vendors_response = client.get("/api/v1/vendors")
        assert vendors_response.status_code == 200
        vendors = {row["id"]: row for row in vendors_response.json()}
        assert vendors[vendor["id"]]["usage_count"] == 1
        assert vendors[other_vendor["id"]]["usage_count"] == 0


def test_update_asset_can_change_vendor_without_overwriting_ownership():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        vendor_a = _create_vendor(client, f"pytest-vendor-a-{suffix}")
        vendor_b = _create_vendor(client, f"pytest-vendor-b-{suffix}")
        created = _create_asset(
            client,
            f"pytest-vendor-update-{suffix}",
            f"pytest-vendor-update-asset-{suffix}",
            vendor_id=vendor_a["id"],
            asset_ownership="외주",
            ownership_name="임대",
        )

        update_response = client.patch(f"/api/v1/assets/{created['id']}", json={"vendor_id": vendor_b["id"]})
        assert update_response.status_code == 200
        updated = update_response.json()
        assert updated["vendor_id"] == vendor_b["id"]
        assert updated["asset_ownership"] == "외주"
        assert updated["ownership_name"] == "임대"

        vendors_response = client.get("/api/v1/vendors")
        assert vendors_response.status_code == 200
        vendors = {row["id"]: row for row in vendors_response.json()}
        assert vendors[vendor_a["id"]]["usage_count"] == 0
        assert vendors[vendor_b["id"]]["usage_count"] == 1


def test_delete_asset_removes_item():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        created = _create_asset(client, f"pytest-delete-{suffix}-1", "pytest-delete-asset-1")

        delete_response = client.delete(f"/api/v1/assets/{created['id']}")
        assert delete_response.status_code == 204

        get_response = client.get(f"/api/v1/assets/{created['id']}")
        assert get_response.status_code == 404


def test_import_excel_s2b_ownership_populates_asset_meta():
    with TestClient(app) as client:
        _login(client)
        _seed_reference_data(client)
        suffix = uuid4().hex[:8]
        asset_tag = f"pytest-s2b-{suffix}"

        with SessionLocal() as db:
            ownership_tab = db.query(models.CustomReferenceTab).filter(models.CustomReferenceTab.name == "자산소유권").first()
            if not ownership_tab:
                ownership_tab = models.CustomReferenceTab(key=f"ownership-{suffix}", name="자산소유권", sort_order=1)
                db.add(ownership_tab)
                db.flush()
            alias_tab = db.query(models.CustomReferenceTab).filter(models.CustomReferenceTab.name == "소유권").first()
            if not alias_tab:
                db.add(models.CustomReferenceTab(key=f"ownership-alias-{suffix}", name="소유권", sort_order=2))
            existing_item = (
                db.query(models.CustomReferenceItem)
                .filter(models.CustomReferenceItem.tab_id == ownership_tab.id, models.CustomReferenceItem.name == "자가")
                .first()
            )
            if not existing_item:
                db.add(models.CustomReferenceItem(tab_id=ownership_tab.id, name="자가", sort_order=1))
            db.query(models.CustomReferenceItem).filter(
                models.CustomReferenceItem.tab_id == ownership_tab.id,
                models.CustomReferenceItem.name == "리스",
            ).delete(synchronize_session=False)
            db.commit()

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "assets"
        sheet.append(["관리번호", "자산명", "자산유형", "자산상태", "자산소유권"])
        sheet.append([asset_tag, "pytest-s2b-asset", "하드웨어", "재고", "리스"])
        payload = BytesIO()
        workbook.save(payload)
        payload.seek(0)
        excel_bytes = payload.getvalue()

        preview_response = client.post(
            "/api/v1/assets/import-excel/preview",
            data={"replace_existing": "false"},
            files={"file": ("assets.xlsx", excel_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert preview_response.status_code == 200
        preview_payload = preview_response.json()
        preview_token = preview_payload["preview_token"]

        import_response = client.post(
            "/api/v1/assets/import-excel",
            data={"replace_existing": "false", "preview_token": preview_token},
            files={"file": ("assets.xlsx", excel_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert import_response.status_code == 200
        imported_payload = import_response.json()
        assert imported_payload["imported_count"] == 1
        assert imported_payload["errors"] == []
        assert any("자산소유권 기준정보 자동 추가 -> 리스" in warning for warning in imported_payload["warnings"])

        list_response = client.get("/api/v1/assets", params={"q": asset_tag})
        assert list_response.status_code == 200
        items = list_response.json()
        assert len(items) == 1
        asset = items[0]
        assert asset["asset_meta"]["자산소유권"] == "리스"

        with SessionLocal() as db:
            ownership_tab = db.query(models.CustomReferenceTab).filter(models.CustomReferenceTab.name == "자산소유권").first()
            assert ownership_tab is not None
            created_item = (
                db.query(models.CustomReferenceItem)
                .filter(models.CustomReferenceItem.tab_id == ownership_tab.id, models.CustomReferenceItem.name == "리스")
                .first()
            )
            assert created_item is not None
