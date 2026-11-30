# Keycloak SSO 실습: 서비스 A · 서비스 B

Keycloak 한 곳에서 로그인한 뒤 두 개의 Flask 웹 서비스에서 SSO가 되는 것을 확인하는 교육용 프로젝트입니다. 서비스 A는 **강의 포털**, 서비스 B는 **도서 대여 포털**로 구현했습니다. 두 서비스는 별도 OIDC 클라이언트를 사용하며, 실제 자격 증명은 Keycloak이 관리합니다.

> ⚠️ 실습용 설정입니다. 포함된 계정·클라이언트 비밀번호와 개발용 서버를 실제 서비스에 그대로 사용하지 마세요.

## 구성

```mermaid
flowchart LR
  U[브라우저] -->|localhost:5001| A[서비스 A · 강의 포털]
  U -->|localhost:5002| B[서비스 B · 도서 포털]
  A -->|OIDC 인증/토큰| K[Keycloak · sso-demo realm]
  B -->|OIDC 인증/토큰| K
  U <-->|Keycloak SSO 세션 쿠키| K
```

- Keycloak: `http://localhost:8080`
- 서비스 A: `http://localhost:5001`
- 서비스 B: `http://localhost:5002`
- realm: `sso-demo`
- 테스트 계정: `student` / `student123`

## 준비물

- Docker Desktop 또는 Docker Engine + Compose
- Python 3.10 이상
- 브라우저

## 실행 방법

### 1. Keycloak 실행

프로젝트 루트에서 실행합니다.

```bash
docker compose up -d
```

Keycloak이 준비될 때까지 잠시 기다린 다음 `http://localhost:8080`에 접속합니다. 관리자 콘솔은 `http://localhost:8080/admin`이며, 실습 기본 관리자 계정은 `admin` / `admin123`입니다. `realm/sso-demo-realm.json`을 자동으로 import하므로 보통 별도 설정은 필요 없습니다.

### 2. Python 환경 준비

```bash
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
```

Windows PowerShell에서 마지막 명령은 `Copy-Item .env.example .env`로 실행하세요.

### 3. 서비스 A와 B 실행

각각 별도의 터미널에서 프로젝트 루트에 있는 가상환경을 활성화하고 실행합니다.

```bash
# 터미널 1 (macOS/Linux)
source .venv/bin/activate
set -a; source .env; set +a
SERVICE_NAME=service-a python app.py
```

```bash
# 터미널 2 (macOS/Linux)
source .venv/bin/activate
set -a; source .env; set +a
SERVICE_NAME=service-b python app.py
```

Windows PowerShell은 각 터미널에서 다음처럼 실행합니다.

```powershell
.venv\Scripts\Activate.ps1
# .env의 SECRET_KEY, KEYCLOAK_URL 값을 현재 터미널에 설정합니다.
$env:SECRET_KEY = "replace-this-with-a-long-random-value"
$env:KEYCLOAK_URL = "http://localhost:8080"
$env:SERVICE_NAME = "service-a" # 두 번째 터미널에서는 service-b
python app.py
```

브라우저에서 `http://localhost:5001`과 `http://localhost:5002`를 엽니다. 두 서비스 모두 `student` / `student123`으로 로그인할 수 있습니다.

## SSO 검증 시나리오

1. 새 브라우저 세션(또는 시크릿 창)에서 서비스 A에 접속해 **Keycloak으로 로그인**을 누릅니다.
2. Keycloak 로그인 화면에서 `student` / `student123`을 입력하고 서비스 A로 돌아오는지 확인합니다.
3. 서비스 A의 **서비스 B 열기** 링크를 눌러 서비스 B에 접속합니다. Keycloak 로그인 화면을 다시 거치지 않고 B의 사용자 페이지가 열리는 것이 SSO 성공입니다. (OIDC 리다이렉트가 잠깐 발생할 수 있지만 자격 증명을 다시 입력하지 않습니다.)
4. A 또는 B에서 **전체 로그아웃**을 누릅니다. Keycloak 로그아웃 후 서비스로 돌아옵니다. 서비스 B를 다시 열면 인증이 필요해야 합니다.
5. 전체 로그아웃을 하지 않은 상태에서 새 시크릿 창으로 B를 열어도 인증이 필요합니다. 브라우저 세션 쿠키가 별도이기 때문입니다.

캡처 권장: A의 로그인 전 화면, Keycloak 로그인 화면, 로그인 후 A 화면, 재로그인 없이 열린 B 화면, 전체 로그아웃 후 다시 로그인 요구 화면, 새 시크릿 창에서의 로그인 요구 화면. 캡처에는 개인 정보나 실제 비밀번호가 보이지 않도록 하세요.

## Keycloak 설정을 직접 확인하기

관리자 콘솔에서 `sso-demo` realm을 선택합니다.

- **Clients**: `service-a`, `service-b` 두 개의 confidential OIDC 클라이언트
- **Valid redirect URIs**: 각각 `http://localhost:5001/*`, `http://localhost:5002/*`
- **Web origins**: 각 서비스의 localhost origin
- **Valid post logout redirect URIs**: 각 서비스의 localhost URL
- **Users**: `student` 테스트 계정

클라이언트 설정은 `realm/sso-demo-realm.json`에서 확인할 수 있습니다. realm을 재설정하려면 Keycloak 컨테이너와 개발용 데이터 볼륨을 제거한 뒤 다시 시작하세요. **실습 데이터가 삭제됩니다.**

```bash
docker compose down -v
docker compose up -d
```

## 동작 원리 요약

1. A 또는 B는 인증이 필요한 사용자를 Keycloak의 OIDC Authorization Endpoint로 보냅니다.
2. Keycloak이 사용자 자격 증명을 확인하고 Keycloak 도메인에 SSO 세션 쿠키를 설정합니다. 앱 비밀번호를 직접 전달하지 않습니다.
3. Keycloak은 요청한 클라이언트의 등록된 callback으로 authorization code를 보냅니다.
4. 해당 웹 서비스가 백채널에서 code를 토큰으로 교환하고 사용자 정보를 확인한 뒤 자체 로그인 세션을 만듭니다.
5. 사용자가 B에 처음 접근하면 B도 OIDC 요청을 시작합니다. 브라우저에 남아 있는 Keycloak SSO 쿠키로 즉시 인증되므로 사용자가 비밀번호를 다시 입력하지 않습니다. A의 앱 세션과 B의 앱 세션은 서로 별개입니다.
6. 전체 로그아웃은 Keycloak의 RP-initiated logout endpoint를 호출해 Keycloak SSO 세션을 종료합니다. 새 브라우저 세션에는 기존 브라우저의 Keycloak 쿠키가 없으므로 별도 인증이 필요합니다.

## 문제 해결

- `redirect_uri` 오류: Keycloak의 해당 클라이언트 redirect URI 및 포트가 `http://localhost:5001/*` 또는 `http://localhost:5002/*`와 일치하는지 확인합니다.
- Keycloak 접속 불가: `docker compose ps`와 `docker compose logs keycloak`을 확인하고 8080 포트 충돌 여부를 확인합니다.
- realm 설정을 바꿨지만 반영되지 않음: realm import는 초기화 시 적용됩니다. 개발용 볼륨을 삭제하고 재시작하면 설정이 다시 import됩니다.
- 두 서비스가 이미 사용 중인 포트: 5001/5002를 비우거나 `PORT` 환경 변수를 변경하고 realm의 redirect URI도 함께 수정합니다.

PPT 슬라이드별 예시는 [`docs/PPT_예시.md`](docs/PPT_예시.md)를 참고하세요.
