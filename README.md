# IT Asset Management System (PostgreSQL + Docker Compose)

상용(ServiceNow/ManageEngine)과 오픈소스(Snipe-IT/GLPI) 공통 패턴을 반영한 IT 자산관리 MVP입니다.

## 기능
- 자산 등록/조회 (`asset_tag`, 시리얼, 모델, 상태, 구매정보)
- 자산 유형 관리(하드웨어/소프트웨어/서브스크립션/기타)
- 카테고리/벤더/위치 관리
- 자산 반출(할당) / 반납(check-in)
- 소프트웨어 라이선스 관리(좌석, 만료일)
- 대시보드 요약 API(상태별 자산, 30일 내 만료 라이선스)
- 자산 검색/정렬, 엑셀 샘플 다운로드/일괄 업로드/등록자산 엑셀 내보내기
- 역할 기반 접근 제어(RBAC): `admin`, `asset_manager`(쓰기), `user`(조회 중심)
- 라이선스 상태 배지 색상: 기준정보(`license-statuses`)에서 톤(기본/정보/정상/주의/위험) 관리

## 실행
```bash
docker compose up --build
```

- API 문서: `http://localhost:8899/docs`
- 헬스체크: `http://localhost:8899/health`
- 랜딩 페이지: `http://localhost:8899/landing` (또는 `/`)
- 자산관리 웹 콘솔: `http://localhost:8899/app`
- 도움말 페이지: `http://localhost:8899/help`
- 콘솔 세부 페이지:
  - 대시보드: `http://localhost:8899/app/dashboard`
  - 기준정보: `http://localhost:8899/app/reference`
  - 자산등록: `http://localhost:8899/app/assets/new`
  - 자산조회: `http://localhost:8899/app/assets`
  - 엑셀관리: `http://localhost:8899/app/excel`
  - 라이선스: `http://localhost:8899/app/licenses`
  - 도움말: `http://localhost:8899/app/help`

## 테스트
```bash
make test
```

## 운영 보안 가드
- `APP_ENV=production`에서 아래 조건을 만족하지 않으면 앱이 시작되지 않습니다.
  - `AUTH_SECRET_KEY`: 기본값 금지, 32자 이상
  - `AUTH_PASSWORD`: 기본값 금지, 12자 이상

## 빠른 API 예시
```bash
# 카테고리 생성
curl -X POST http://localhost:8899/api/v1/categories \
  -H 'content-type: application/json' \
  -d '{"name":"Laptop","description":"업무용 노트북"}'

# 자산 생성
curl -X POST http://localhost:8899/api/v1/assets \
  -H 'content-type: application/json' \
  -d '{"asset_tag":"LAP-0001","name":"MacBook Pro 14","status":"in_stock"}'

# 자산 반출
curl -X POST http://localhost:8899/api/v1/assets/1/assign \
  -H 'content-type: application/json' \
  -d '{"assignee_name":"Kim","assignee_email":"kim@example.com","department":"Platform"}'

# 대시보드
curl http://localhost:8899/api/v1/dashboard/summary

# 등록 자산 엑셀 다운로드
curl -L -o assets-export.xlsx "http://localhost:8899/api/v1/assets/export-excel?sort_by=created_at&sort_order=desc"
```

## 구조
- `app/main.py`: API 라우트
- `app/models.py`: SQLAlchemy 모델
- `app/crud.py`: 비즈니스 로직
- `app/schemas.py`: 요청/응답 스키마
- `docs/solution-analysis.md`: 상용/오픈소스 분석과 설계 근거
