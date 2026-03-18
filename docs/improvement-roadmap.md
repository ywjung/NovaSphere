# ITAM 개선 로드맵

## 목적

현재 시스템을 `엑셀 친화형 자산대장`에서 `운영 가능한 ITAM 플랫폼`으로 확장하기 위한 실행 우선순위와 목표 데이터 모델을 정리한다.

이 문서는 다음 두 가지를 기준으로 작성했다.

- 현재 코드 구조와 제약
- 상용 및 성숙 오픈소스 ITAM의 공통 기능

## 현재 위치

현행 구현은 자산 등록, 조회, 반출/반납, 기준정보 관리, 소프트웨어 라이선스 대장까지는 갖추고 있다. 반면 아래 영역은 구조적으로 약하다.

- 대시보드 집계 신뢰성
- 자산 데이터 정규화
- 감사 추적
- 계약/구매/예산
- 소프트웨어 자산관리(SAM)
- 자동 수집과 외부 연계

코드 기준 근거:

- `/api/v1/assets` 기본 제한은 `200`건이며, 프론트 대시보드가 이 목록을 읽어 일부 지표를 계산한다.
  - `app/main.py`
  - `app/static/console.js`
- `Asset`는 핵심 운영 속성 일부를 `asset_meta` JSON과 `notes`에 의존한다.
  - `app/models.py`
- 자산 생성/수정 시 `vendor_id`는 사실상 비활성화돼 있다.
  - `app/crud.py`
- `AssetHistory`는 변경자, 변경 경로, 변경 사유를 저장하지 않는다.
  - `app/models.py`
- 라이선스 구조는 `소프트웨어 제품`, `계약`, `설치 현황`이 분리되지 않은 평면 모델이다.
  - `app/models.py`
- 스키마 변경은 애플리케이션 시작 시 DDL 보정에 의존한다.
  - `app/main.py`

## 비교 기준

공식 제품 문서를 기준으로 보면 성숙한 ITAM은 대체로 아래 기능을 공통으로 가진다.

- 자산 수명주기 관리
- 계약, 구매, 공급업체, 비용 추적
- 설치 기반 소프트웨어 라이선스 관리
- 체크인/체크아웃과 감사 이력
- SSO, 디렉터리, 티켓, 디스커버리 연계
- QR 또는 바코드 기반 실사

참고 제품:

- ServiceNow ITAM / HAM
- Freshservice ITAM / Contract Management / SaaS Management
- ManageEngine AssetExplorer
- Snipe-IT
- GLPI / GLPI Inventory

## 우선순위 백로그

### P0. 데이터 신뢰성과 운영 정합성

#### 1) 대시보드 서버 집계 전환

배경:
프론트엔드가 자산 목록을 직접 읽어 위험도, 품질, 최근 등록 수치를 계산하면 페이지 크기와 정렬 옵션에 따라 지표가 달라질 수 있다.

작업:

- 대시보드 전용 집계 API를 추가한다.
- 자산 수, 상태별 수, 만료 예정, 최근 등록, 데이터 품질 지표를 서버에서 계산한다.
- 프론트는 상세 목록이 아니라 집계 결과만 렌더링한다.

완료 기준:

- 자산 수가 200건을 넘어도 대시보드 지표가 변형되지 않는다.
- 같은 데이터셋에서 프론트 새로고침과 페이지 옵션에 관계없이 동일한 값이 나온다.

영향 범위:

- `app/main.py`
- `app/crud.py`
- `app/static/console.js`

#### 2) 자산 모델 정규화 1차

배경:
핵심 속성이 JSON 또는 메모에 섞여 있으면 검색, 정렬, 필터링, 중복 검출, 자동수집 매칭이 어려워진다.

우선 승격 대상:

- `hostname`
- `primary_ip`
- `ownership_type`
- `manufacturer`
- `maintenance_provider`
- `cost_center`
- `eos_date`
- `contract_id`

작업:

- `assets`에 신규 컬럼 또는 FK를 추가한다.
- 기존 `asset_meta`와 `notes` 값을 신규 컬럼으로 백필한다.
- 목록 조회와 검색 로직을 신규 컬럼 기준으로 전환한다.

완료 기준:

- 주요 필드가 JSON 파싱 없이 검색, 정렬, 필터링 가능하다.
- 자산 등록 및 수정 화면에서 신규 구조를 사용한다.

영향 범위:

- `app/models.py`
- `app/schemas.py`
- `app/crud.py`
- `app/static/app_asset_create.html`
- `app/static/console.assets.js`

#### 3) 벤더와 소유권 도메인 분리

배경:
제조사, 구매처, 유지보수업체, 리스 주체가 하나의 `vendor` 개념으로 섞이면 계약과 비용 보고가 왜곡된다.

작업:

- `manufacturer`, `supplier`, `maintenance_provider`, `ownership_type`를 분리한다.
- 현재 비활성화된 `vendor_id` 처리 방식을 제거한다.
- UI 기준정보와 자산 입력 폼을 새 도메인 구조에 맞춘다.

완료 기준:

- 자산이 제조사와 구매처, 유지보수업체를 각각 가질 수 있다.
- 리스/임대/자가 같은 소유 형태를 별도 분류로 관리한다.

영향 범위:

- `app/models.py`
- `app/crud.py`
- `app/static/app_reference.html`
- `app/static/app_asset_create.html`

#### 4) 감사로그 운영 수준 확장

배경:
현재 변경 이력만으로는 감사 대응과 사고 추적이 어렵다.

작업:

- 자산 변경 이벤트에 `changed_by`, `event_type`, `source`, `reason`, `request_id`를 추가한다.
- 반출, 반납, 상태 변경도 같은 이벤트 모델로 기록한다.
- UI에서 필드 변경 diff와 변경 주체를 함께 노출한다.

완료 기준:

- 누가, 언제, 어떤 경로로, 왜 변경했는지 확인 가능하다.
- 자산 할당과 반납도 동일한 감사 기록 체계에 들어간다.

영향 범위:

- `app/models.py`
- `app/crud.py`
- `app/schemas.py`
- `app/static/console.assets.js`

#### 5) RBAC UI 정합성

배경:
백엔드 권한 구조와 관리자 UI가 완전히 일치하지 않으면 운영 정책이 흔들린다.

작업:

- `admin`, `asset_manager`, `viewer` 또는 현재 역할 체계에 맞는 명확한 3단계 역할을 정의한다.
- 관리자 화면과 API 검증 로직을 같은 역할 집합으로 맞춘다.

완료 기준:

- 문서, UI, API, 테스트가 같은 역할 정의를 사용한다.

영향 범위:

- `app/schemas.py`
- `app/main.py`
- `app/static/console.js`
- `tests/test_rbac.py`

### P1. 계약, 소프트웨어, 연계 강화

#### 6) 계약, 구매, 예산 도메인 추가

작업:

- `contracts`, `purchase_orders`, `purchase_order_items`, `suppliers`, `attachments`, `cost_centers`를 추가한다.
- 계약 종료일, 갱신 주기, 자동 갱신, 통보 시점, 증빙 파일을 관리한다.
- 자산과 계약, 구매 항목을 연결한다.

완료 기준:

- 자산 화면에서 관련 계약, 공급업체, 구매 근거를 함께 조회할 수 있다.
- 종료 예정 계약과 갱신 대상 계약을 별도 리포트로 확인 가능하다.

#### 7) 소프트웨어 자산관리(SAM) 확장

작업:

- `software_products`, `license_entitlements`, `software_installations`를 분리한다.
- 구매 좌석, 실제 설치, 사용자 할당, 만료일을 각각 추적한다.
- 초과 사용과 미사용 좌석 리포트를 제공한다.

완료 기준:

- 단순 좌석 수가 아니라 설치 기반 라이선스 상태를 확인할 수 있다.
- 제품별 구매 대비 사용 현황이 리포트된다.

#### 8) SSO 및 디렉터리 연계

작업:

- LDAP 또는 SAML 중 하나를 우선 도입한다.
- 장기적으로 SCIM 기반 사용자 및 그룹 동기화를 고려한다.

완료 기준:

- 사용자 생성과 권한 부여의 수동 작업이 줄어든다.
- 조직 개편 시 계정과 역할이 중앙 디렉터리 기준으로 맞춰진다.

#### 9) 자동 수집 1차 도입

작업:

- Intune, Jamf, AD, Entra ID, SCCM, MDM 중 조직 환경에 맞는 한 개 연계를 먼저 도입한다.
- 수집 원본, 마지막 동기화 시각, 병합 정책을 기록한다.

완료 기준:

- 최소 일부 자산은 수동 입력이 아니라 자동 동기화로 유지된다.

### P2. 현장 운영과 플랫폼화

#### 10) QR 또는 바코드 실사

작업:

- 자산 라벨 발급
- 모바일 스캔 화면
- 실사 캠페인과 결과 기록

완료 기준:

- 재고조사와 자산 확인 업무를 시스템 내에서 처리할 수 있다.

#### 11) 요청, 승인, 폐기 워크플로우

작업:

- 자산 요청
- 대여 및 예약
- 반납 승인
- 폐기 승인

완료 기준:

- 주요 운영 트랜잭션이 임의 변경이 아니라 승인 흐름을 가진다.

#### 12) 엔지니어링 운영 개선

작업:

- Alembic 마이그레이션 도입
- import 회귀 테스트 추가
- 대시보드와 기준정보에 대한 API 테스트 강화

완료 기준:

- 스키마 변경이 애플리케이션 시작 시 임의 보정이 아니라 버전 관리된다.
- 핵심 운영 시나리오가 테스트로 보호된다.

## 목표 데이터 모델

### 기준 테이블

- `asset_types`
- `asset_statuses`
- `asset_categories`
- `ownership_types`
- `manufacturers`
- `suppliers`
- `maintenance_providers`
- `locations`
- `work_groups`
- `cost_centers`
- `people`

### 핵심 자산 테이블

- `asset_models`
- `assets`
- `asset_assignments`
- `asset_audit_events`

`assets`에 우선 포함할 핵심 컬럼:

- `asset_tag`
- `display_name`
- `asset_model_id`
- `asset_status_id`
- `ownership_type_id`
- `location_id`
- `work_group_id`
- `cost_center_id`
- `supplier_id`
- `serial_number`
- `hostname`
- `primary_ip`
- `purchase_date`
- `purchase_cost`
- `warranty_end_date`
- `contract_end_date`
- `notes`
- `ext_attrs`

### 계약 및 구매 테이블

- `contracts`
- `contract_assets`
- `purchase_orders`
- `purchase_order_items`
- `attachments`

### 소프트웨어 자산관리 테이블

- `software_products`
- `license_entitlements`
- `software_installations`

### 자동 수집 테이블

- `discovery_sources`
- `discovery_runs`
- `discovered_assets`

## 권장 구현 순서

### 1단계

- 대시보드 서버 집계 전환
- RBAC UI 정합성

### 2단계

- 자산 모델 정규화 1차
- 감사로그 확장
- 벤더와 소유권 도메인 분리

### 3단계

- 계약, 구매, 비용센터 추가
- 소프트웨어 자산관리 확장

### 4단계

- SSO
- 자동 수집
- QR 실사 및 운영 워크플로우

## 마이그레이션 원칙

- 신규 테이블과 컬럼을 먼저 추가한다.
- 기존 데이터는 백필 스크립트로 채운다.
- 읽기 경로를 신규 구조로 먼저 전환한다.
- 쓰기 경로를 신규 구조로 전환한다.
- 마지막에 `asset_meta`와 기존 평면 라이선스 의존도를 제거한다.

## 참고 자료

- ServiceNow IT Asset Management: https://www.servicenow.com/products/it-asset-management.html
- ServiceNow Hardware Asset Management: https://www.servicenow.com/products/hardware-asset-management.html
- Freshservice ITAM: https://www.freshworks.com/freshservice/features/it-asset-management/
- Freshservice Contract Management: https://www.freshworks.com/freshservice/features/it-asset-management/contract-management/
- Freshservice SaaS Management: https://www.freshworks.com/freshservice/features/it-asset-management/saas-management/
- ManageEngine AssetExplorer Features: https://www.manageengine.com/products/asset-explorer/features.html
- ManageEngine AssetExplorer PO and Contracts: https://www.manageengine.com/products/asset-explorer/po-and-contracts.html
- ManageEngine AssetExplorer Software Asset Management: https://www.manageengine.com/products/asset-explorer/software-asset-management.html
- Snipe-IT Features: https://snipeitapp.com/features
- Snipe-IT Labels: https://snipe-it.readme.io/docs/asset-labels
- Snipe-IT Barcodes: https://snipe-it.readme.io/docs/barcodes
- GLPI Features: https://glpi-project.org/features/
- GLPI Inventory: https://glpi-inventory-plugin.readthedocs.io/en/latest/
