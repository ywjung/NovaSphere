# 서버 이관 가이드

이 문서는 현재 `NovaSphere Asset Suite`를 다른 서버로 이관할 때 운영자가 따라야 할 절차를 정리한 런북이다.

기준 환경은 현재 저장소의 실행 방식 그대로다.

- 애플리케이션: Docker Compose
- DB: PostgreSQL 16
- API 포트: `8899`
- 주요 설정 파일: `.env`
- 주요 데이터: PostgreSQL named volume (`ITAM_DB_DATA_VOLUME`)

## 권장 이관 방식

권장 방식은 `코드/설정 이관 + PostgreSQL 논리 백업(pg_dump) + 대상 서버 복원(pg_restore)`이다.

이 방식을 권장하는 이유는 다음과 같다.

- Docker volume 파일 시스템 구조에 덜 의존한다.
- 서버 OS가 달라도 이식성이 좋다.
- PostgreSQL 버전 점검과 검증이 쉽다.
- 롤백이 단순하다.

같은 Docker/OS 계열 서버 간 빠른 이동이 필요하면 volume 자체를 백업/복원하는 방법도 가능하지만, 운영 표준으로는 권장하지 않는다.

## 이관 전 체크리스트

이관 시작 전에 아래를 먼저 확인한다.

1. 현재 운영 코드 버전이 무엇인지 확인한다.
2. 현재 서버의 `.env` 값을 확보한다.
3. 현재 PostgreSQL 데이터 크기를 확인한다.
4. 대상 서버에 Docker, Docker Compose가 설치돼 있는지 확인한다.
5. 대상 서버의 방화벽/보안그룹에서 `8899` 또는 리버스 프록시 포트가 열려 있는지 확인한다.
6. 도메인 또는 리버스 프록시(Nginx, ALB, Ingress 등) 전환 방법을 정한다.
7. 다운타임 허용 범위를 정한다.

## 이관 대상 자산

이관 시 반드시 보존해야 하는 것은 아래다.

- 애플리케이션 코드
- `.env`
- PostgreSQL 데이터
- 리버스 프록시 설정
- 운영용 DNS/도메인 연결 정보

현재 구조상 업로드 파일을 별도 파일 스토리지에 저장하지 않으므로, 핵심 데이터는 DB에 집중되어 있다.

## 사전 준비

### 1. 현재 서버 정보 기록

현재 서버에서 아래를 기록한다.

```bash
docker compose ps
docker compose images
docker volume ls | grep itam
```

필수 확인값:

- 실행 중인 컨테이너 상태
- DB volume 이름
- 사용 중인 이미지/빌드 상태

### 2. 운영 설정 백업

`.env`는 반드시 별도 안전한 위치에 백업한다.

민감 정보 예시:

- `AUTH_PASSWORD`
- `AUTH_SECRET_KEY`
- `DATABASE_URL`
- `FORCE_SECURE_COOKIES`
- `APP_ENV`

### 3. 코드 동기화 방식 결정

둘 중 하나를 사용한다.

- Git 저장소에서 대상 서버에 동일 브랜치/태그 checkout
- 현재 서버 작업 디렉터리를 `rsync` 또는 압축본으로 전달

권장:

- 운영 전환은 commit hash 또는 tag 기준으로 맞춘다.

## 권장 이관 절차

### 1단계. 대상 서버 준비

대상 서버에 저장소를 배치한다.

```bash
git clone <repo-url> /opt/itam
cd /opt/itam
cp .env.example .env
```

그 다음 운영 `.env` 값으로 덮어쓴다.

주의:

- `APP_ENV=production`
- `AUTH_SECRET_KEY`는 기존 운영값 유지
- `AUTH_PASSWORD`는 기존 운영 admin 비밀번호와 동일하게 유지하거나, 변경 시 운영팀에 공지
- TLS 뒤에 둘 경우 `FORCE_SECURE_COOKIES=true` 권장

### 2단계. 대상 서버 DB 컨테이너만 먼저 기동

```bash
docker compose up -d db
docker compose ps
```

DB health가 `healthy`가 될 때까지 기다린다.

### 3단계. 현재 서버 DB 논리 백업

현재 서버에서 백업 파일을 생성한다.

```bash
docker exec -t itam-db pg_dump -U itam -d itam -Fc > itam_$(date +%Y%m%d_%H%M%S).dump
```

대용량이면 압축과 해시까지 같이 남긴다.

```bash
sha256sum itam_*.dump > itam_dump.sha256
```

### 4단계. 백업 파일을 대상 서버로 전달

예시:

```bash
scp itam_20260318_230000.dump user@target-server:/opt/itam/
scp itam_dump.sha256 user@target-server:/opt/itam/
```

대상 서버에서 해시를 검증한다.

```bash
sha256sum -c itam_dump.sha256
```

### 5단계. 대상 서버 DB 복원

대상 서버에서 복원한다.

```bash
cat itam_20260318_230000.dump | docker exec -i itam-db pg_restore -U itam -d itam --clean --if-exists
```

주의:

- 복원 대상 DB가 비어 있지 않다면 `--clean --if-exists`가 기존 오브젝트를 정리한다.
- DB 이름/계정이 compose 기본값과 다르면 `.env`와 명령을 함께 맞춘다.

### 6단계. 대상 서버 API 기동

```bash
docker compose up -d --build api
docker compose ps
docker compose logs -f api
```

앱은 시작 시 필요한 테이블 생성과 스키마 보정 로직을 수행한다. 같은 버전으로 이관하는 경우에도 로그에서 예외가 없는지 확인한다.

## 이관 직후 검증

대상 서버에서 최소 아래를 확인한다.

### 1. 헬스체크

```bash
curl -i http://<target-host>:8899/health
```

### 2. 주요 페이지

- `/landing`
- `/help`
- `/app`
- `/app/help`

### 3. 주요 운영 기능

- 로그인 성공
- 기준정보 조회
- 자산 조회/검색
- 대시보드 로딩
- 자산 엑셀 사전검증
- 자산/라이선스 엑셀 다운로드
- 라이선스 조회

### 4. 운영 데이터 무결성

아래를 표본 확인한다.

- 자산 수
- 상태별 자산 수
- 라이선스 수
- 기준정보 수
- 최근 등록 자산
- 커스텀 기준정보 탭/항목

## 다운타임을 줄이는 방법

다운타임 최소화를 원하면 아래 순서를 권장한다.

1. 대상 서버에 코드/설정 배치
2. 대상 서버 DB 기동
3. 운영 서버에서 최종 직전 백업
4. 대상 서버 복원
5. 대상 서버 API 기동 및 smoke test
6. DNS 또는 프록시 upstream 전환
7. 전환 직후 짧은 집중 검증

쓰기 중단이 필요하면 전환 직전 몇 분 동안 운영팀에 입력 중지를 공지하는 편이 안전하다.

## 롤백 계획

문제가 생기면 아래 순서로 롤백한다.

1. DNS 또는 프록시를 기존 서버로 되돌린다.
2. 대상 서버 컨테이너는 중지하지 말고 상태를 보존한다.
3. 대상 서버 로그와 복원 상태를 분석한다.
4. 원인 수정 후 다시 최종 백업부터 재시도한다.

기존 서버는 최소 1회 운영 검증이 끝날 때까지 유지한다.

## 대안: volume 직접 이관

같은 Docker/OS 계열 서버이고 빠른 이사가 더 중요할 때만 사용한다.

예시 절차:

1. 현재 서버 `docker compose down`
2. DB volume tar 백업
3. 대상 서버 volume 생성
4. volume 내부 데이터 복원
5. `docker compose up -d`

이 방식은 PostgreSQL 내부 파일 구조와 Docker 환경에 더 민감하므로, 운영 표준으로는 `pg_dump/pg_restore`보다 후순위다.

## 운영 보안 체크

이관 후 반드시 아래를 확인한다.

- `APP_ENV=production`
- `AUTH_SECRET_KEY`가 기본값이 아님
- `AUTH_PASSWORD`가 기본값이 아님
- TLS 뒤에 있으면 `FORCE_SECURE_COOKIES=true`
- 외부 노출 포트와 프록시 설정이 의도대로 제한되어 있음
- `/health`, `/docs` 공개 범위가 운영 정책과 맞음

## 이관 후 권장 검증 명령

### 컨테이너 상태

```bash
docker compose ps
```

### API 로그

```bash
docker compose logs -f api
```

### DB 상태

```bash
docker exec -it itam-db psql -U itam -d itam -c "SELECT count(*) FROM assets;"
docker exec -it itam-db psql -U itam -d itam -c "SELECT count(*) FROM software_licenses;"
```

### 애플리케이션 테스트

로컬 개발 도구가 있는 환경이면 아래도 권장한다.

```bash
make setup
make test
```

## 권장 파일

이 문서와 함께 같이 관리하면 좋은 운영 문서:

- `docs/server-migration-guide.md`
- 백업 파일명 규칙 문서
- DNS/프록시 전환 체크리스트
- 장애 시 연락 체계 문서

## 최종 권장

운영 이관은 아래 원칙으로 진행한다.

- 코드와 설정은 먼저
- 데이터는 `pg_dump/pg_restore`
- 전환 전 smoke test
- 전환 후 표본 검증
- 기존 서버는 즉시 폐기하지 않음

가장 안전한 절차는 `대상 서버 사전 준비 -> 최종 백업 -> 복원 -> 대상 서버 검증 -> 트래픽 전환 -> 단기 모니터링` 순서다.
