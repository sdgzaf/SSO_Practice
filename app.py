import os
import secrets
import sqlite3
from functools import wraps
from pathlib import Path
from urllib.parse import urlencode

from authlib.integrations.flask_client import OAuth
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template_string, request, session, url_for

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

key_hex = os.getenv("ENCRYPTION_KEY", "")
try:
    ENCRYPTION_KEY = bytes.fromhex(key_hex)
except ValueError as exc:
    raise RuntimeError("ENCRYPTION_KEY는 64자리 16진수여야 합니다. README를 참고하세요.") from exc
if len(ENCRYPTION_KEY) != 32:
    raise RuntimeError("ENCRYPTION_KEY는 32바이트(64자리 hex)여야 합니다. README를 참고하세요.")

app = Flask(__name__, instance_relative_config=True)
app.secret_key = os.getenv("SECRET_KEY", "dev-only-change-me")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)
Path(app.instance_path).mkdir(parents=True, exist_ok=True)
DATABASE = Path(app.instance_path) / f"{SERVICE_NAME}.sqlite3"


def connect_db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_db():
    with connect_db() as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS encrypted_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_sub TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                nonce BLOB NOT NULL,
                ciphertext BLOB NOT NULL
            )"""
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_notes_owner ON encrypted_notes(owner_sub)"
        )


initialize_db()
oauth = OAuth(app)
oauth.register(
    name="keycloak",
    client_id=CLIENT_ID,
    client_secret="demo-service-a-secret" if IS_A else "demo-service-b-secret",
    server_metadata_url=(
        f"{KEYCLOAK_URL}/realms/{REALM}/.well-known/openid-configuration"
    ),
    client_kwargs={"scope": "openid profile email"},
)

PAGE = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ title }}</title>
<style>
:root{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;color:#172033;background:#f3f6fb}body{margin:0}.wrap{max-width:860px;margin:6vh auto;padding:24px}.card{background:white;border-radius:18px;padding:32px;box-shadow:0 12px 40px #182b4914;margin-bottom:18px}small,.muted{color:#667085}.tag{display:inline-block;background:#e8f0ff;color:#185adb;padding:6px 12px;border-radius:99px;font-weight:700}.button{display:inline-block;background:#205be3;color:white;padding:11px 16px;border-radius:10px;text-decoration:none;font-weight:700;margin:8px 8px 0 0}.secondary{background:#edf1f7;color:#27364b}.info,.notice{background:#f6f8fc;padding:15px;border-radius:12px;margin:16px 0;line-height:1.75}.note{border:1px solid #e4e9f1;border-radius:12px;padding:16px;margin:14px 0;overflow-wrap:anywhere}.cipher{font:12px ui-monospace,monospace;color:#475467;word-break:break-all}textarea{width:100%;min-height:100px;padding:12px;border:1px solid #ccd4e0;border-radius:10px;box-sizing:border-box;font:inherit}button{border:0;cursor:pointer}.footer{margin-top:24px;font-size:13px;color:#667085}.flash{background:#fff4db;padding:12px;border-radius:10px;margin:10px 0}
</style></head><body><main class="wrap"><section class="card">
<span class="tag">{{ service }}</span><h1>{{ title }}</h1><p class="muted">{{ description }}</p>
{% for message in messages %}<div class="flash">{{ message }}</div>{% endfor %}
{% if user %}<div class="info"><b>로그인 성공</b><br>사용자: {{ user.get('preferred_username', user.get('name', '사용자')) }}<br>이메일: {{ user.get('email', '등록되지 않음') }}</div>
<a class="button" href="{{ other_url }}">{{ other_name }} 열기</a><a class="button secondary" href="{{ url_for('logout') }}">전체 로그아웃</a>
{% else %}<p>이 서비스는 Keycloak OIDC 인증을 사용합니다.</p><a class="button" href="{{ url_for('login') }}">Keycloak으로 로그인</a>{% endif %}
<div class="footer">실습 데모 · 인증: Keycloak · 저장 암호화: AES-256-GCM</div></section>
{% if user %}<section class="card"><h2>암호화 메모</h2><p class="muted">메모는 서버에서 AES-256-GCM으로 암호화한 뒤 이 서비스의 SQLite DB에 저장됩니다.</p>
<form method="post" action="{{ url_for('add_note') }}"><label for="note">새 메모 (최대 2000자)</label><p><textarea id="note" name="note" maxlength="2000" required placeholder="실습용 텍스트를 입력하세요"></textarea></p><button class="button" type="submit">암호화하여 저장</button></form>
{% if notes %}<h3>저장된 메모 (복호화된 원문)</h3>{% for note in notes %}<article class="note"><small>{{ note.created_at }} · AES-GCM</small><p>{{ note.plaintext }}</p><details><summary>저장된 암호문 보기</summary><p class="cipher">Nonce: {{ note.nonce_hex }}<br>Ciphertext + tag: {{ note.ciphertext_hex }}</p></details></article>{% endfor %}{% else %}<p class="muted">저장된 메모가 없습니다.</p>{% endif %}
<div class="notice"><b>학습 포인트:</b> DB에는 원문이 아니라 nonce와 암호문이 저장됩니다. 잘못된 키나 변조된 암호문은 GCM 인증 태그 검증에서 실패합니다.</div></section>{% endif %}
</main></body></html>"""


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def user_sub():
    return session["user"]["sub"]


def aad_for(note_id, subject):
    return f"{SERVICE_NAME}\0{subject}\0{note_id}".encode("utf-8")


def load_notes(subject):
    with connect_db() as db:
        rows = db.execute(
            "SELECT id, created_at, nonce, ciphertext FROM encrypted_notes "
            "WHERE owner_sub = ? ORDER BY id DESC",
            (subject,),
        ).fetchall()
    result = []
    aes = AESGCM(ENCRYPTION_KEY)
    for row in rows:
        try:
            plaintext = aes.decrypt(
                row["nonce"], row["ciphertext"], aad_for(row["id"], subject)
            ).decode("utf-8")
        except (InvalidTag, UnicodeDecodeError) as exc:
            raise RuntimeError(
                "메모 복호화에 실패했습니다. 키가 변경되었거나 데이터가 손상되었을 수 있습니다."
            ) from exc
        result.append(
            {
                "created_at": row["created_at"],
                "plaintext": plaintext,
                "nonce_hex": bytes(row["nonce"]).hex(),
                "ciphertext_hex": bytes(row["ciphertext"]).hex(),
            }
        )
    return result


@app.get("/")
def index():
    notes = []
    if "user" in session:
        try:
            notes = load_notes(user_sub())
        except RuntimeError as exc:
            flash(str(exc))
    return render_template_string(
        PAGE,
        title=SERVICE_TITLE,
        description=SERVICE_DESCRIPTION,
        service="서비스 A" if IS_A else "서비스 B",
        user=session.get("user"),
        other_url=OTHER_SERVICE_URL,
        other_name=OTHER_SERVICE_NAME,
        notes=notes,
        messages=__import__("flask").get_flashed_messages(),
    )


@app.get("/login")
def login():
    return oauth.keycloak.authorize_redirect(url_for("callback", _external=True))


@app.get("/auth/callback")
def callback():
    token = oauth.keycloak.authorize_access_token()
    userinfo = oauth.keycloak.userinfo(token=token)
    session.clear()
    session["user"] = {
        key: userinfo.get(key)
        for key in ("sub", "preferred_username", "name", "email")
        if userinfo.get(key) is not None
    }
    if not session["user"].get("sub"):
        session.clear()
        return "Keycloak 사용자 식별자(sub)가 없어 로그인할 수 없습니다.", 400
    return redirect(url_for("index"))


@app.post("/notes")
@login_required
def add_note():
    plaintext = request.form.get("note", "").strip()
    if not plaintext or len(plaintext) > 2000:
        flash("메모는 1~2000자여야 합니다.")
        return redirect(url_for("index"))
    subject = user_sub()
    nonce = secrets.token_bytes(12)
    aes = AESGCM(ENCRYPTION_KEY)
    with connect_db() as db:
        cursor = db.execute(
            "INSERT INTO encrypted_notes (owner_sub, nonce, ciphertext) VALUES (?, ?, ?)",
            (subject, nonce, b"pending"),
        )
        note_id = cursor.lastrowid
        ciphertext = aes.encrypt(nonce, plaintext.encode("utf-8"), aad_for(note_id, subject))
        db.execute(
            "UPDATE encrypted_notes SET ciphertext = ? WHERE id = ?",
            (ciphertext, note_id),
        )
    flash("메모를 AES-256-GCM으로 암호화해 저장했습니다.")
    return redirect(url_for("index"))


@app.get("/logout")
def logout():
    session.clear()
    post_logout = url_for("index", _external=True)
    end_session = f"{KEYCLOAK_URL}/realms/{REALM}/protocol/openid-connect/logout"
    query = urlencode({"client_id": CLIENT_ID, "post_logout_redirect_uri": post_logout})
    return redirect(f"{end_session}?{query}")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=PORT, debug=True)
