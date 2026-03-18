# IT Asset Management System

PostgreSQL + Docker Compose 기반의 사내 IT 자산관리 웹 애플리케이션입니다. 자산, 기준정보, 라이선스, 엑셀 일괄 처리, 운영 대시보드, 관리자 계정 관리까지 한 서버에서 운영할 수 있도록 구성되어 있습니다.

## 현재 제공 기능

- 자산 관리
  - 자산 등록, 조회, 수정, 메모, 변경 이력
  - 자산 반출(assign) / 반납(check-in)
  - 자산 상태, 재고 형태, 위치, 카테고리, 벤더, 작업그룹 등 기준정보 연계
- 기준정보 관리
  - 기준정보 그룹/탭 구조 관리
  - 커스텀 기준정보 탭과 항목 관리
  - 자산 상태 `system_key`, `badge_tone` 관리
  - 라이선스 상태 배지 색상 관리
- 라이선스 관리
  - 소프트웨어 라이선스 등록, 조회, 수정
  - 메모, 변경 이력, 상태 관리
  - 엑셀 import/export
- 엑셀 처리
  - 자산 엑셀 시트 목록 조회
  - 자산 import 사전검증(preview) 후 실제 반영
  - 자산/라이선스 엑셀 템플릿 및 export 지원
  - `현재_S2B(수정)` 형식 컬럼 자동 매핑 지원
- 대시보드
  - 상태별 자산 수, 만료 예정, 최근 등록, 데이터 품질 모니터링
  - 위험도 가중치 조회/부분 수정
- 인증/권한
  - 세션 로그인
  - RBAC: `admin`, `asset_manager`, `user`
  - 관리자 사용자 생성/수정/삭제
- 유연한 자산 필드 기반
  - 자산 필드 정의 레지스트리 API
  - 자산 필드 레이아웃 API
  - 향후 동적 자산 폼 전환을 위한 기반 구조 포함

## 기술 스택

- Backend: FastAPI
- ORM: SQLAlchemy
- DB: PostgreSQL 16
- Excel: `openpyxl`
- Runtime: Docker Compose
- Test: `pytest`

## 빠른 시작

```bash
cp .env.example .env
```

`.env`에서 최소 아래 값은 실제 운영값으로 바꿔야 합니다.

- `AUTH_PASSWORD`
- `AUTH_SECRET_KEY`
- 필요 시 `FORCE_SECURE_COOKIES`
- 필요 시 `APP_ENV`

실행:

```bash
docker compose up --build
```

상태 확인:

```bash
docker compose ps
docker compose logs -f api
```

기본 접속 주소:

- API 문서: `http://localhost:8899/docs`
- 헬스체크: `http://localhost:8899/health`
- 랜딩 페이지: `http://localhost:8899/landing`
- 로그인: `http://localhost:8899/login`
- 공개 도움말: `http://localhost:8899/help`
- 자산관리 콘솔: `http://localhost:8899/app`
- 콘솔 도움말: `http://localhost:8899/app/help`

주요 콘솔 경로:

- 대시보드: `http://localhost:8899/app/dashboard`
- 기준정보: `http://localhost:8899/app/reference`
- 기준정보 그룹 관리: `http://localhost:8899/app/reference-groups`
- 자산 등록: `http://localhost:8899/app/assets/new`
- 자산 조회: `http://localhost:8899/app/assets`
- 엑셀 관리: `http://localhost:8899/app/excel`
- 라이선스 관리: `http://localhost:8899/app/licenses`
- 라이선스 엑셀: `http://localhost:8899/app/licenses/excel`

## 데이터와 운영 방식

- PostgreSQL 데이터는 Docker named volume `ITAM_DB_DATA_VOLUME`에 저장됩니다.
- 기본 volume 이름은 `itam_itam-db-data`입니다.
- `docker compose down`은 데이터를 유지합니다.
- `docker compose down -v`는 DB 데이터까지 삭제합니다.
- 앱 시작 시 필요한 테이블 생성과 스키마 보정 로직이 실행됩니다.
- `SEED_REFERENCES_ON_STARTUP=true`를 사용하면 샘플 기준정보 시드를 기동 시점에 적용할 수 있습니다.

## 환경 변수

기본 예시는 [.env.example](.env.example)에 있습니다.

주요 항목:

- `APP_NAME`
- `APP_ENV`
- `DATABASE_URL`
- `AUTH_USERNAME`
- `AUTH_PASSWORD`
- `AUTH_DISPLAY_NAME`
- `AUTH_SECRET_KEY`
- `SESSION_TTL_MINUTES`
- `ENFORCE_SECURE_DEFAULTS`
- `SEED_REFERENCES_ON_STARTUP`
- `FORCE_SECURE_COOKIES`
- `MAX_UPLOAD_SIZE_MB`
- `LOGIN_MAX_ATTEMPTS`
- `LOGIN_ATTEMPT_WINDOW_SECONDS`
- `LOGIN_LOCKOUT_SECONDS`
- `ITAM_DB_DATA_VOLUME`

## 개발 및 테스트

초기 설정:

```bash
make setup
```

개발 실행:

```bash
make up
```

테스트:

```bash
make test
```

현재 전체 테스트 스위트는 아래 명령으로 통과하는 상태입니다.

```bash
./.venv/bin/python -m pytest -q
```

## 보안 가드

- `APP_ENV=production`에서 보안 기본값 검증을 수행합니다.
- `AUTH_SECRET_KEY`는 기본값 금지, 32자 이상이어야 합니다.
- `AUTH_PASSWORD`는 기본값 금지, 12자 이상이어야 합니다.
- 쓰기 API(`POST`, `PATCH`, `PUT`, `DELETE`)는 세션 인증 외에 CSRF 토큰과 동일 출처(`Origin`/`Referer`) 검증을 수행합니다.
- 로그인 실패 횟수 초과 시 잠금 시간이 적용됩니다.
- 보안 헤더(`CSP`, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`)가 응답에 적용됩니다.
- 업로드 파일 크기는 `MAX_UPLOAD_SIZE_MB` 기준으로 제한됩니다.
- 자산 엑셀 import preview token은 검증 사용자에 바인딩되어 다른 사용자 재사용을 막습니다.

## API 사용 시 주의사항

- 읽기 API 일부를 제외하면, 실제 운영에서는 로그인 세션이 필요합니다.
- 브라우저 콘솔은 로그인 후 자동으로 세션 쿠키와 CSRF 토큰을 사용합니다.
- `curl`이나 외부 클라이언트로 쓰기 API를 호출하려면 로그인 세션 쿠키와 `X-CSRF-Token` 헤더를 함께 처리해야 합니다.
- 따라서 일반 운영은 `/app` 콘솔 사용을 권장합니다.

주요 API 예시:

- 인증 상태 확인: `GET /api/v1/auth/me`
- 자산 목록: `GET /api/v1/assets`
- 자산 이력: `GET /api/v1/assets/{id}/history`
- 자산 메모 수정: `PATCH /api/v1/assets/{id}/memo`
- 라이선스 목록: `GET /api/v1/licenses`
- 라이선스 이력: `GET /api/v1/licenses/{id}/history`
- 대시보드 요약: `GET /api/v1/dashboard/summary`
- 대시보드 모니터: `GET /api/v1/dashboard/monitor`
- 자산 필드 정의: `GET /api/v1/asset-field-definitions`
- 자산 필드 레이아웃: `GET /api/v1/assets/field-layout`

## 문서

- 기능/구조 분석: [docs/solution-analysis.md](docs/solution-analysis.md)
- 개선 로드맵: [docs/improvement-roadmap.md](docs/improvement-roadmap.md)
- 서버 이관 가이드: [docs/server-migration-guide.md](docs/server-migration-guide.md)

## 프로젝트 구조

- [app/main.py](app/main.py): FastAPI 라우트와 앱 초기화
- [app/models.py](app/models.py): SQLAlchemy 모델
- [app/crud.py](app/crud.py): 비즈니스 로직
- [app/schemas.py](app/schemas.py): Pydantic 스키마
- [app/static](app/static): 콘솔 HTML/CSS/JS
- [tests](tests): API/페이지 회귀 테스트
- [docs](docs): 운영/설계 문서

## 운영 이관 메모

다른 서버로 이관할 때는 volume 파일 복사보다 PostgreSQL 논리 백업/복원(`pg_dump`, `pg_restore`) 방식을 권장합니다. 상세 절차는 [docs/server-migration-guide.md](docs/server-migration-guide.md)를 따르세요.
