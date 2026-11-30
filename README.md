# Keycloak SSO + AES-GCM 암호화 실습

Keycloak 한 곳에서 로그인한 뒤 두 개의 Flask 웹 서비스에서 SSO를 확인하고, 로그인한 사용자의 메모를 AES-256-GCM으로 암호화해 SQLite에 저장하는 교육용 프로젝트입니다.

- 서비스 A: **강의 포털** (`http://localhost:5001`)
- 서비스 B: **도서 대여 포털** (`http://localhost:5002`)
- 인증 서버: Keycloak (`http://localhost:8080`)
- 암호화 데모: 로그인 사용자별 메모를 암호화해 저장하고, 다시 읽을 때 복호화

> ⚠️ 교육용 로컬 데모입니다. 샘플 관리자/사용자/client 비밀번호를 실제 환경에서 쓰지 마세요. 개발용 Flask 서버와 `start-dev` Keycloak은 운영 환경에 적합하지 않습니다. `.env`와 암호화 키를 GitHub에 올리지 마세요.

## 시스템 구성

```mermaid
flowchart LR
  U[브라우저] --> A[서비스 A · 강의 포털\nlocalhost:5001]
  U --> B[서비스 B · 도서 포털\nlocalhost:5002]
  A -->|OIDC 인증| K[Keycloak · sso-demo]
  B -->|OIDC 인증| K
  K <-->|SSO 세션 쿠키| U
  A -->|AES-256-GCM 암호문| DA[(A SQLite)]
  B -->|AES-256-GCM 암호문| DB[(B SQLite)]
```

## 준비물

- Docker Desktop 또는 Docker Engine + Compose
- Python 3.10 이상
- 브라우저

## 실행 방법

### 1. 저장소 내려받기

```bash
git clone https://github.com/sdgzaf/SSO_Practice.git
cd SSO_Practice
```

### 2. Keycloak 시작

```bash
docker compose up -d
docker compose ps
```

Keycloak이 준비될 때까지 기다린 뒤 `http://localhost:8080`에 접속합니다. `realm/sso-demo-realm.json`을 자동 import합니다.

- 관리자 콘솔: `http://localhost:8080/admin`
- 관리자 실습 계정: `admin` / `admin123`
- Realm: `sso-demo`
- 사용자: `student` / `student123`

### 3. Python 환경과 비밀 키 설정

```bash
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
```

Windows PowerShell에서 `.env`를 복사하려면 `Copy-Item .env.example .env`를 사용하세요.

32바이트 AES 키(64자리 16진수)를 생성합니다.

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

`.env` 파일의 `SECRET_KEY`와 `ENCRYPTION_KEY` 값을 각각 충분히 임의적인 값으로 바꾸세요. `ENCRYPTION_KEY`에는 위에서 생성한 64자리 값을 넣습니다. 이 키는 노트 복호화에 필요하며 잃어버리면 기존 암호문을 복구할 수 없습니다. `.env`는 절대 커밋하거나 공유하지 마세요.

### 4. 서비스 A 실행

macOS/Linux의 첫 번째 터미널:

```bash
source .venv/bin/activate
set -a; source .env; set +a
SERVICE_NAME=service-a python app.py
```

Windows PowerShell의 첫 번째 터미널:

```powershell
.venv\Scripts\Activate.ps1
$env:SECRET_KEY = "여기에-임의의-긴-Flask-세션-키"
$env:ENCRYPTION_KEY = "여기에-위에서-생성한-64자리-AES-키"
$env:KEYCLOAK_URL = "http://localhost:8080"
$env:SERVICE_NAME = "service-a"
python app.py
```

### 5. 서비스 B 실행

두 번째 터미널을 열고 프로젝트 폴더에서 같은 가상환경과 같은 `.env` 키를 로드합니다. 키가 같아도 서비스별 데이터베이스와 AAD가 분리되어 다른 서비스의 암호문을 임의로 바꿔 읽을 수 없습니다.

macOS/Linux:

```bash
source .venv/bin/activate
set -a; source .env; set +a
SERVICE_NAME=service-b python app.py
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
$env:SECRET_KEY = "여기에-임의의-긴-Flask-세션-키"
$env:ENCRYPTION_KEY = "여기에-위에서-생성한-64자리-AES-키"
$env:KEYCLOAK_URL = "http://localhost:8080"
$env:SERVICE_NAME = "service-b"
python app.py
```

두 앱을 실행한 뒤 다음을 엽니다.

- A: `http://localhost:5001`
- B: `http://localhost:5002`

각 서비스의 **Keycloak으로 로그인**을 눌러 `student` / `student123`으로 인증합니다. A에 로그인한 뒤 B에서도 로그인 버튼을 누르면 기존 Keycloak SSO 세션으로 비밀번호 재입력 없이 인증됩니다.

## 암호화 기능 확인

1. A 또는 B에 로그인합니다.
2. **암호화 메모** 입력란에 테스트 문장을 넣고 저장합니다.
3. 화면에서 원문과 암호문(hex)을 확인합니다. 원문은 브라우저 화면에 표시되지만 SQLite에는 AES-GCM 암호문과 nonce가 저장됩니다.
4. 앱을 종료하고 다시 실행한 뒤 로그인하면 같은 메모가 복호화되어 표시됩니다.
5. 서비스별 DB는 `instance/service-a.sqlite3`, `instance/service-b.sqlite3`에 생성됩니다. DB에 평문이 저장되지 않는지 SQLite 뷰어 또는 `sqlite3`로 확인할 수 있습니다.

암호화 키는 `.env`에만 둡니다. 같은 데이터베이스를 다른 키로 열면 인증 태그 검증에 실패하고 메모를 복호화할 수 없습니다. 이 동작은 데이터 변조 또는 잘못된 키를 감지하는 AEAD 특성입니다.

## SSO 검증 시나리오 및 로그아웃 주의

1. 새 브라우저 세션에서 A를 열고 Keycloak에 로그인합니다.
2. B를 열고 **Keycloak으로 로그인**을 누릅니다. 비밀번호를 다시 입력하지 않고 B로 돌아오는지 확인합니다.
3. 새 시크릿 창에서 B에 접속하고 로그인 버튼을 눌러 인증을 요구하는지 확인합니다.
4. 로그아웃 검증은 시크릿 창에서 수행하거나, 테스트 전에 두 앱의 브라우저 세션을 모두 종료/정리한 뒤 새로 시작하는 것이 가장 명확합니다.

중요: 각 웹 서비스는 별개의 로컬 앱 세션을 가집니다. 앱에서 Keycloak 로그아웃을 호출하면 Keycloak SSO 세션과 현재 앱의 세션은 종료되지만, 이미 만들어진 **다른 앱의 로컬 세션까지 자동으로 지워지는 것은 아닙니다**. 다른 앱 세션도 즉시 무효화하려면 OIDC Back-Channel Logout 또는 별도의 세션 공유/폐기 처리가 필요합니다. 이 샘플은 이를 구현하지 않으므로 PPT에 관찰 결과와 한계를 정확히 적으세요.

캡처 권장: A 로그인 전/후, Keycloak 로그인 화면, SSO를 거쳐 로그인된 B, 암호화 메모 원문 및 암호문, 새 시크릿 창의 인증 화면. 실제 화면을 캡처하고 비밀번호, 토큰, 쿠키, `.env` 값을 가리세요.

## 암호학 기술 설명

- **AES-256-GCM**: AES 대칭키 암호화에 Galois/Counter Mode를 사용합니다. 기밀성뿐 아니라 인증 태그를 통한 무결성 검증도 제공합니다.
- **Nonce**: 암호화할 때마다 `os.urandom(12)`로 96비트 nonce를 새로 생성해 암호문과 함께 저장합니다. 같은 키에서 nonce를 재사용하지 않도록 해야 합니다.
- **AAD (Additional Authenticated Data)**: 서비스 이름, Keycloak 사용자 ID, 메모 ID를 인증 데이터로 결합합니다. 평문으로 암호화되는 값은 아니지만, 다른 사용자/서비스/메모의 문맥으로 암호문을 바꾸면 인증 태그 검증이 실패합니다.
- **키 관리**: 실습 키는 환경 변수에서 읽습니다. 운영 서비스에서는 KMS/HSM, 접근 제어, 키 회전, 백업/복구 계획을 사용해야 합니다. 키와 암호문을 같은 저장소/백업에 무분별하게 두지 마세요.
- **제한**: 데모는 서버가 복호화 가능한 서버 측 저장 암호화이며 종단간 암호화(E2EE)는 아닙니다. HTTPS를 설정하지 않은 localhost 데모입니다. 실제 배포에서는 HTTPS, CSRF 방어, 안전한 세션 쿠키 설정, 권한/키 분리, 로그 및 비밀정보 관리 등을 추가해야 합니다.

OIDC의 ID/access token 서명 검증은 Keycloak/Authlib 인증 과정에서 별도로 수행됩니다. 이 데모의 AES 기능은 메모 저장 시의 암호화이며 로그인 비밀번호를 직접 암호화하거나 대체하지 않습니다.

## Keycloak 클라이언트 설정

`realm/sso-demo-realm.json`에서 확인할 수 있습니다.

- `service-a`: redirect URI `http://localhost:5001/*`
- `service-b`: redirect URI `http://localhost:5002/*`
- 둘 다 별도의 confidential OIDC client

realm을 완전히 다시 import하려면 개발용 Keycloak 데이터를 삭제합니다. **Keycloak의 실습 데이터가 삭제됩니다.**

```bash
docker compose down -v
docker compose up -d
```

## PPT 예시와 제출

12장 슬라이드 구성, 캡처 위치, SSO 설명, 암호화 기술 설명은 [`docs/PPT_예시.md`](docs/PPT_예시.md)를 참고하세요. 마지막 슬라이드에 소스 주소를 기재합니다:

`https://github.com/sdgzaf/SSO_Practice`

## 문제 해결

- Keycloak 연결 실패: `docker compose ps`, `docker compose logs keycloak` 확인
- `redirect_uri` 오류: realm client의 URI와 앱 포트 확인
- `ENCRYPTION_KEY` 오류: 64자리 hex인지 확인하고 A/B 양쪽 앱에 같은 값을 설정
- 복호화 오류: 키가 바뀌었는지 확인. 이전 키를 잃으면 암호화된 메모를 복원할 수 없음
- 포트 충돌: 8080, 5001, 5002 포트를 비우고 다시 실행
- 가상환경 오류: 앱 터미널에서 `.venv`를 활성화하고 `pip install -r requirements.txt` 실행
