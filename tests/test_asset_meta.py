from app import crud


def test_parse_structured_notes_extracts_map_and_free_text():
    note_map, free = crud._parse_structured_notes("자산분류: 서버 | 메모: 점검필요 | 임의텍스트")
    assert note_map["자산분류"] == "서버"
    assert note_map["메모"] == "점검필요"
    assert free == ["임의텍스트"]


def test_normalize_asset_meta_merges_payload_and_notes():
    meta = crud._normalize_asset_meta({"자산분류": "네트워크"}, "자산분류: 서버 | 임차: 연간")
    assert meta == {"자산분류": "네트워크", "임차": "연간"}


def test_notes_from_asset_meta_serializes_structured_values():
    notes = crud._notes_from_asset_meta({"자산분류": "서버", "임차": "연간"})
    assert notes == "자산분류: 서버 | 임차: 연간"


def test_sync_asset_payload_normalized_fields_promotes_structured_fields():
    payload = {
        "asset_meta": {
            "고정자산번호": "FA-100",
            "자산소유": "자체",
            "자산소유권": "리스",
            "HOSTNAME": "host-01",
            "운영IP": "10.0.0.5",
            "기타IP": "192.168.0.5",
            "제작사": "Acme",
            "유지관리업체": "OpsCo",
        }
    }

    normalized = crud._sync_asset_payload_normalized_fields(payload)

    assert normalized["fixed_asset_number"] == "FA-100"
    assert normalized["asset_ownership"] == "자체"
    assert normalized["ownership_name"] == "리스"
    assert normalized["hostname"] == "host-01"
    assert normalized["operating_ip"] == "10.0.0.5"
    assert normalized["other_ip"] == "192.168.0.5"
    assert normalized["manufacturer"] == "Acme"
    assert normalized["maintenance_company"] == "OpsCo"


def test_sync_asset_payload_normalized_fields_writes_explicit_values_back_to_meta():
    payload = {
        "fixed_asset_number": "FA-200",
        "asset_ownership": "외주",
        "ownership_name": "임대",
        "hostname": "host-02",
        "operating_ip": "10.0.1.2",
        "manufacturer": "Nova",
        "maintenance_company": "ManagedCo",
    }

    normalized = crud._sync_asset_payload_normalized_fields(payload)

    assert normalized["asset_meta"]["고정자산번호"] == "FA-200"
    assert normalized["asset_meta"]["자산소유"] == "외주"
    assert normalized["asset_meta"]["자산소유권"] == "임대"
    assert normalized["asset_meta"]["HOSTNAME"] == "host-02"
    assert normalized["asset_meta"]["운영IP"] == "10.0.1.2"
    assert normalized["asset_meta"]["제작사"] == "Nova"
    assert normalized["asset_meta"]["유지관리업체"] == "ManagedCo"
