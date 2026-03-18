# IT 자산관리 솔루션 분석 및 설계 반영

## 1) 상용 솔루션 관찰 포인트
- ServiceNow ITAM: 자산 수명주기(도입-배포-운영-폐기)와 워크플로우 자동화가 강점.
- ManageEngine AssetExplorer: 하드웨어/소프트웨어 자산, 라이선스, 계약 갱신 추적에 집중.
- Ivanti/Freshservice 계열: CMDB 연계와 사용자 친화적 운영 대시보드 제공.

핵심 공통점:
- 자산 상태 전이 관리
- 담당자 할당/회수 이력
- 라이선스 만료 및 좌석(seat) 모니터링
- 위치/벤더/카테고리 기준 리포팅

## 2) 오픈소스 솔루션 관찰 포인트
- Snipe-IT: 직관적인 자산 태그 기반 관리, 체크아웃/체크인 플로우가 명확.
- GLPI: 자산 + 헬프데스크 통합 운영에 강점.
- Ralph: 데이터센터/인프라 자산 모델링 유연성 제공.

핵심 공통점:
- 표준화된 메타데이터(태그, 시리얼, 모델)
- 반출/반납(assign/check-in) 트랜잭션
- API 중심 운영 자동화

## 3) 본 구현(MVP)에 반영한 항목
- PostgreSQL 중심 정규화 모델: `assets`, `categories`, `vendors`, `locations`, `assignments`, `software_licenses`
- 수명주기 상태: `in_stock`, `assigned`, `maintenance`, `retired`, `disposed`
- 운영 API:
  - 자산 등록/조회
  - 자산 반출(할당)/반납
  - 소프트웨어 라이선스 등록
  - 대시보드 요약(상태별 수량, 30일 내 만료 라이선스)

## 4) MVP 이후 권장 확장
- SSO/RBAC(관리자, 자산담당자, 조회자)
- 감사로그(변경 전/후)
- 계약/유지보수 티켓 연계
- 에이전트 기반 자동 디스커버리(CMDB 연동)

상세한 우선순위와 목표 데이터 모델은 `docs/improvement-roadmap.md`를 따른다.
