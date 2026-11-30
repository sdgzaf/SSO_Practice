import os
from functools import wraps
from urllib.parse import urlencode

from authlib.integrations.flask_client import OAuth
from dotenv import load_dotenv
from flask import Flask, redirect, render_template_string, request, session, url_for

load_dotenv()

SERVICE_NAME = os.getenv("SERVICE_NAME", "service-a").strip().lower()
if SERVICE_NAME not in {"service-a", "service-b"}:
    raise ValueError("SERVICE_NAME은 service-a 또는 service-b여야 합니다.")

IS_A = SERVICE_NAME == "service-a"
PORT = int(os.getenv("PORT", "5001" if IS_A else "5002"))
CLIENT_ID = SERVICE_NAME
CLIENT_SECRET = "demo-service-a-secret" if IS_A else "demo-service-b-secret"
SERVICE_TITLE = "강의 포털" if IS_A else "도서 대여 포털"
SERVICE_DESCRIPTION = (
    "수강 중인 강의와 공지사항을 확인하는 서비스입니다."
    if IS_A
    else "대여 중인 도서와 반납 예정일을 확인하는 서비스입니다."
)
OTHER_SERVICE_URL = "http://localhost:5002" if IS_A else "http://localhost:5001"
OTHER_SERVICE_NAME = "도서 대여 포털(B)" if IS_A else "강의 포털(A)"
KEYCLOAK_URL = os.getenv("KEYCLOAK_URL", "http://localhost:8080").rstrip("/")
REALM = "sso-demo"

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-only-change-me")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)
oauth = OAuth(app)
oauth.register(
    name="keycloak",
    client_id=CLIENT_ID,
    client_secret=CLIENT_SECRET,
    server_metadata_url=(
        f"{KEYCLOAK_URL}/realms/{REALM}/.well-known/openid-configuration"
    ),
    client_kwargs={"scope": "openid profile email"},
)

PAGE = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ title }}</title>
<style>
:root{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;color:#172033;background:#f3f6fb}body{margin:0}.wrap{max-width:780px;margin:8vh auto;padding:24px}.card{background:white;border-radius:18px;padding:36px;box-shadow:0 12px 40px #182b4914}small,.muted{color:#667085}.tag{display:inline-block;background:#e8f0ff;color:#185adb;padding:6px 12px;border-radius:99px;font-weight:700}.button{display:inline-block;background:#205be3;color:white;padding:12px 18px;border-radius:10px;text-decoration:none;font-weight:700;margin:8px 8px 0 0}.secondary{background:#edf1f7;color:#27364b}.info{background:#f6f8fc;padding:16px;border-radius:12px;margin:20px 0;line-height:1.8}.footer{margin-top:24px;font-size:13px;color:#667085}
</style></head><body><main class="wrap"><section class="card">
<span class="tag">{{ service }}</span><h1>{{ title }}</h1><p class="muted">{{ description }}</p>
{% if user %}<div class="info"><b>로그인 성공</b><br>사용자: {{ user.get('preferred_username', user.get('name', '사용자')) }}<br>이메일: {{ user.get('email', '등록되지 않음') }}<br>사용자 ID: <code>{{ user.get('sub', '-') }}</code></div>
<a class="button" href="{{ other_url }}">{{ other_name }} 열기</a><a class="button secondary" href="{{ url_for('logout') }}">전체 로그아웃</a>
{% else %}<p>이 서비스는 Keycloak OIDC 인증을 사용합니다.</p><a class="button" href="{{ url_for('login') }}">Keycloak으로 로그인</a>{% endif %}
<div class="footer">실습 데모 · 인증 제공자: Keycloak / realm: sso-demo</div>
</section></main></body></html>"""


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user" not in session:
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


@app.get("/")
def index():
    return render_template_string(
        PAGE,
        title=SERVICE_TITLE,
        description=SERVICE_DESCRIPTION,
        service="서비스 A" if IS_A else "서비스 B",
        user=session.get("user"),
        other_url=OTHER_SERVICE_URL,
        other_name=OTHER_SERVICE_NAME,
    )


@app.get("/login")
def login():
    callback = url_for("callback", _external=True)
    return oauth.keycloak.authorize_redirect(callback)


@app.get("/auth/callback")
def callback():
    token = oauth.keycloak.authorize_access_token()
    userinfo = oauth.keycloak.userinfo(token=token)
    # 앱 세션에는 화면에 필요한 최소한의 사용자 클레임만 저장합니다.
    session["user"] = {
        key: userinfo.get(key)
        for key in ("sub", "preferred_username", "name", "email")
        if userinfo.get(key) is not None
    }
    return redirect(request.args.get("next") or url_for("dashboard"))


@app.get("/dashboard")
@login_required
def dashboard():
    return redirect(url_for("index"))


@app.get("/logout")
def logout():
    session.clear()
    post_logout = url_for("index", _external=True)
    end_session = f"{KEYCLOAK_URL}/realms/{REALM}/protocol/openid-connect/logout"
    query = urlencode(
        {"client_id": CLIENT_ID, "post_logout_redirect_uri": post_logout}
    )
    return redirect(f"{end_session}?{query}")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=PORT, debug=True)
