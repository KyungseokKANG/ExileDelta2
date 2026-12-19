"""PoE2 공식 OAuth(PKCE) 로그인 — 우리 앱 전용 client_id 로. (PoB 의 client_id 는 쓰지 않음)

GGG/카카오 공식 OAuth authorization-code + PKCE 흐름 (PoB2 PoEAPI.lua 와 같은 구조):
  1) code_verifier/code_challenge(S256) · state 생성
  2) 브라우저로 authorize URL 열기 (client_id = 설정 input 값, redirect_uri = http://localhost:<port>)
  3) 로그인이 끝나면 사이트가 http://localhost:<port> 로 ?code=…&state=… 를 붙여 돌려보냄
     → 우리 로컬 HTTP 서버가 그 값을 받아서 JSON 으로 돌려주고(화면 확인용), 앱에도 넘김
  4) code + code_verifier 로 /oauth/token 에서 access_token 받기
  5) api 로 캐릭터(패시브 트리 · 스킬 · 장비 전부) 가져오기

client_id 는 아직 우리 것이 없음 → 가져오기 창의 입력칸으로 받음 (기본 'kasmablue', 테스트용).
GGG 에 우리 앱 OAuth 가 승인되면 그 client_id 를 넣으면 그대로 동작.
"""
from __future__ import annotations

import base64
import hashlib
import http.server
import json
import secrets
import socket
import threading
import urllib.parse

# 사이트별 OAuth · API 주소 (realm 값 = OAUTH 키: kakao / poe2). importers.REALMS 와 같음
OAUTH = {
    "kakao": {"auth": "https://poe.kakaogames.com", "api": "https://api.pathofexile.com"},  # 카카오 토큰도 공식 API 로 됨(확인)
    "poe2": {"auth": "https://www.pathofexile.com", "api": "https://api.pathofexile.com"},
}
SCOPE = "account:profile account:characters"
DEFAULT_PORT = 49082  # 등록된 loopback 포트 (redirect_uri 검증 통과). PoB2 도 이 포트라 테스트 시 PoB2 는 꺼 둘 것


def _oauth_paths() -> list:
    """oauth.txt 를 찾을 위치 (우선순위): 사용자 데이터 폴더 → exe/업데이트에 포함된 코드 폴더(appsrc) → 개발 모드 프로젝트 루트."""
    import os
    from pathlib import Path

    from paths import LOCAL

    out = [LOCAL / "oauth.txt"]  # 이 PC 전용 덮어쓰기
    out.append(Path(__file__).resolve().parent.parent / "oauth.txt")  # appsrc 루트(= app 의 부모) · 개발 모드는 프로젝트 루트
    root = os.environ.get("EXILEDELTA2_APP_ROOT")
    if root:
        out.append(Path(root) / "oauth.txt")
    seen, uniq = set(), []
    for p in out:
        if str(p) not in seen:
            seen.add(str(p))
            uniq.append(p)
    return uniq


def local_config() -> dict | None:
    """oauth.txt 에 저장된 authorize URL 에서 client_id · 콜백 포트만 읽는다 (내용은 그대로 둠).
    state · code_challenge 는 매번 새로 만들 것이라 쓰지 않음. 없으면 None.
    exe 에 포함되면(_oauth_paths 의 appsrc) 친구 PC 에서도 로컬 파일 없이 바로 동작."""
    for p in _oauth_paths():
        try:
            text = p.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        try:
            q = urllib.parse.urlparse(text)
            params = urllib.parse.parse_qs(q.query)
            cid = (params.get("client_id") or [""])[0].strip()
            redir = (params.get("redirect_uri") or [""])[0]
            port = urllib.parse.urlparse(redir).port or DEFAULT_PORT
            host = (q.netloc or "").lower()
            realm = "poe2" if "pathofexile" in host and "kakao" not in host else "kakao"
            if cid:
                return {"client_id": cid, "port": int(port), "realm": realm}
        except (ValueError, TypeError):
            continue
    return None


class LoginRequired(Exception):
    pass


def is_login_error(msg: str) -> bool:
    """LoginRequired 에서 온 오류 문장인지 (스레드 너머로는 문자열만 옴)."""
    return "로그인이 필요" in msg or "로그인이 만료" in msg


def login_params(settings: dict, realm: str | None = None) -> tuple[str, str, int]:
    """(client_id, realm, port) — oauth.txt(로컬/exe) 우선, 없으면 설정/기본값. realm 을 주면 그걸 씀."""
    lo = local_config() or {}
    cid = lo.get("client_id") or settings.get("oauth_client_id", "kasmablue")
    realm = (realm if realm in OAUTH else None) or lo.get("realm") or settings.get("realm", "kakao")
    port = lo.get("port") or settings.get("oauth_port") or DEFAULT_PORT
    return cid, realm, int(port)


def _ua() -> dict:
    from version import VERSION

    return {"User-Agent": f"OAuth exiledelta2/{VERSION} (contact in app)"}


# ---------------------------------------------------------------- 토큰 저장 (이 PC 에만)
def _token_file():
    from paths import LOCAL

    return LOCAL / "oauth_token.json"


def _load_all() -> dict:
    try:
        return json.loads(_token_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_token(site: str, client_id: str, tok: dict) -> None:
    import time

    d = _load_all()
    d[site] = {"client_id": client_id,
               "access_token": tok.get("access_token"), "refresh_token": tok.get("refresh_token"),
               "expires_at": time.time() + int(tok.get("expires_in") or 0) - 60,
               "scope": tok.get("scope"), "sub": tok.get("sub"), "username": tok.get("username")}
    p = _token_file()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d), encoding="utf-8")
    except OSError:
        pass


def logged_in(site: str) -> bool:
    r = _load_all().get(site) or {}
    return bool(r.get("refresh_token") or r.get("access_token"))


def account_name(site: str) -> str | None:
    return (_load_all().get(site) or {}).get("username")


def logout(site: str) -> None:
    d = _load_all()
    if d.pop(site, None) is not None:
        try:
            _token_file().write_text(json.dumps(d), encoding="utf-8")
        except OSError:
            pass


def _refresh(site: str) -> str:
    import requests

    rec = _load_all().get(site) or {}
    rt, cid = rec.get("refresh_token"), rec.get("client_id")
    if not rt or not cid:
        raise LoginRequired("로그인이 필요합니다. 가져오기 창에서 '로그인'을 눌러 주세요.")
    r = requests.post(OAUTH[site]["auth"] + "/oauth/token", headers=_ua(), timeout=30, data={
        "client_id": cid, "grant_type": "refresh_token", "refresh_token": rt, "scope": SCOPE})
    if r.status_code != 200:
        raise LoginRequired(f"로그인이 만료됐어요. 다시 로그인해 주세요. ({r.status_code})")
    tok = r.json()
    save_token(site, cid, tok)
    return tok["access_token"]


def access(site: str) -> str:
    """유효한 access_token (만료됐으면 refresh_token 으로 갱신)."""
    import time

    rec = _load_all().get(site) or {}
    if not rec:
        raise LoginRequired("로그인이 필요합니다. 가져오기 창에서 '로그인'을 눌러 주세요.")
    if rec.get("access_token") and rec.get("expires_at", 0) > time.time():
        return rec["access_token"]
    return _refresh(site)


# ---------------------------------------------------------------- 공식 API (api.pathofexile.com)
def _api_base(site: str) -> str:
    return OAUTH[site]["api"]


class RateLimited(RuntimeError):
    """GGG API 요청 한도 초과 (429)."""


def _api_get(site: str, url: str):
    """공식 API GET — 401 이면 토큰 갱신 후 한 번 더. 응답의 요청 한도 헤더를 기록해 자동 갱신이 쉬게 함.
    한도 쉬는 중이면 요청하지 않고, 429 면 RateLimited."""
    import time

    import requests
    from pob import importers

    left = importers.PAUSE_UNTIL - time.time()
    if left > 0:
        raise RateLimited(f"GGG 요청 한도 초과 — 약 {int(left // 60) + 1}분 뒤에 다시 시도해 주세요.")
    h = dict(_ua(), Authorization="Bearer " + access(site), Accept="application/json")
    r = requests.get(url, headers=h, timeout=30)
    if r.status_code == 401:
        _refresh(site)
        h["Authorization"] = "Bearer " + access(site)
        r = requests.get(url, headers=h, timeout=30)
    importers._note_rate(r)
    if r.status_code == 429:
        left = max(60, importers.PAUSE_UNTIL - time.time())
        raise RateLimited(f"GGG 요청 한도 초과 — 약 {int(left // 60) + 1}분 뒤에 다시 시도해 주세요.")
    return r


def api_list(site: str) -> tuple[str, list]:
    """(계정 이름, 캐릭터 목록). GET {api}/character/poe2."""
    r = _api_get(site, _api_base(site) + "/character/poe2")
    if r.status_code != 200:
        raise RuntimeError(f"캐릭터 목록 실패 ({r.status_code}): {r.text[:200]}")
    j = r.json()
    chars = j.get("characters") if isinstance(j, dict) else j
    if not isinstance(chars, list):
        raise RuntimeError("캐릭터 목록 형식을 알 수 없습니다.")
    return account_name(site) or "", chars


def api_character(site: str, name: str) -> dict:
    """캐릭터 전체 (passives · skills · items · jewels). GET {api}/character/poe2/<name>."""
    import urllib.parse

    r = _api_get(site, _api_base(site) + "/character/poe2/" + urllib.parse.quote(name))
    if r.status_code != 200:
        raise RuntimeError(f"캐릭터 정보 실패 ({r.status_code}): {r.text[:200]}")
    j = r.json()
    return j.get("character") or j


def _pkce() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


class _Server(http.server.HTTPServer):
    allow_reuse_address = False  # 포트가 이미 쓰이면 바인딩이 실패해야 빈 포트로 넘어감 (Windows 포트 공유 방지)


class _Server6(_Server):
    """IPv6 듀얼스택: 브라우저가 localhost 를 ::1(IPv6) 로 연결해도, 127.0.0.1(IPv4) 로 연결해도 둘 다 받음."""
    address_family = socket.AF_INET6

    def server_bind(self):
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except (AttributeError, OSError):
            pass
        super().server_bind()


def _bind(port: int):
    """듀얼스택(IPv6+IPv4) 우선, 안 되면 IPv4 127.0.0.1."""
    try:
        return _Server6(("::", port), _Handler)
    except OSError:
        return _Server(("127.0.0.1", port), _Handler)


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path not in ("/", "/callback", "/oauth/callback", ""):
            self.send_response(404)
            self.end_headers()
            return
        params = {k: (v[0] if len(v) == 1 else v) for k, v in urllib.parse.parse_qs(parsed.query).items()}
        received = {"path": parsed.path or "/", "params": params}
        self.server.received = received  # type: ignore[attr-defined]
        # 브라우저엔 값(JSON) 대신 안내만 — 실제 값은 프로그램이 서버에서 읽어 씀
        ok = bool(params.get("code")) and not params.get("error")
        if ok:
            title, note = "로그인 승인 완료", ("<b>Exile Delta 2</b> 가 캐릭터 정보를 가져오고 있어요.<br>"
                                               "로그인 창은 <b>자동으로 닫히니</b> 닫지 말고 잠시만 기다려 주세요.")
        else:
            err = params.get("error") or "알 수 없는 오류"
            title, note = "로그인 실패", f"로그인이 취소되었거나 오류가 났어요. (<code>{err}</code>)<br>프로그램에서 다시 시도해 주세요."
        html = (
            "<!doctype html><html lang='ko'><head><meta charset='utf-8'>"
            "<title>Exile Delta 2</title><meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<style>html,body{height:100%;margin:0}body{display:flex;align-items:center;justify-content:center;"
            "background:#17140f;color:#e8ddc8;font-family:'Malgun Gothic',system-ui,sans-serif}"
            ".box{max-width:460px;padding:36px 40px;border:1px solid #3a3122;border-radius:14px;background:#1e1a13;text-align:center}"
            "h1{margin:0 0 12px;font-size:21px;color:#ead197}p{margin:0;line-height:1.7;color:#c8bca4;font-size:15px}"
            "code{color:#e0a66a}</style></head><body><div class='box'>"
            f"<h1>{title}</h1><p>{note}</p></div>"
            "</body></html>")
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        cb = getattr(self.server, "on_receive", None)  # type: ignore[attr-defined]
        if cb:
            try:
                cb(received)
            except Exception:  # noqa: BLE001
                pass

    def log_message(self, *a):  # 콘솔에 로그 찍지 않음
        pass


class OAuthFlow:
    """로컬 콜백 서버 + authorize URL. GUI 스레드에서 start(), 결과는 on_receive(dict) 로."""

    def __init__(self, client_id: str, site: str = "kakao", port: int = DEFAULT_PORT, on_receive=None):
        self.client_id = (client_id or "").strip()
        self.site = site if site in OAUTH else "kakao"
        self.port = int(port or DEFAULT_PORT)
        self.on_receive = on_receive
        self.verifier, self.challenge = _pkce()
        self.state = secrets.token_hex(8)
        self.redirect_uri = f"http://localhost:{self.port}"
        self.httpd: http.server.HTTPServer | None = None

    def authorize_url(self) -> str:
        q = {
            "client_id": self.client_id,
            "response_type": "code",
            "scope": SCOPE,
            "state": self.state,
            "redirect_uri": self.redirect_uri,
            "code_challenge": self.challenge,
            "code_challenge_method": "S256",
        }
        return OAUTH[self.site]["auth"] + "/oauth/authorize?" + urllib.parse.urlencode(q)

    def start(self) -> str:
        """로컬 콜백 서버를 켜고 authorize URL 을 돌려줌. 원한 포트가 막혀 있으면(PoB2 등) 빈 포트로."""
        try:
            httpd = _bind(self.port)
        except OSError:
            httpd = _bind(0)  # 포트가 쓰이면 OS 가 빈 포트 고름
            self.port = httpd.server_address[1]
            self.redirect_uri = f"http://localhost:{self.port}"
        httpd.received = None  # type: ignore[attr-defined]
        httpd.on_receive = lambda d: self._receive(d)  # type: ignore[attr-defined]
        self.httpd = httpd
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        return self.authorize_url()

    def _receive(self, d: dict) -> None:
        if self.on_receive:
            self.on_receive(d)

    def stop(self) -> None:
        if self.httpd is not None:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:  # noqa: BLE001
                pass
            self.httpd = None

    # ---- 코드 → 토큰 → 캐릭터 ----
    def _ua(self) -> dict:
        from version import VERSION

        return {"User-Agent": f"OAuth exiledelta2/{VERSION} (contact in app)"}

    def exchange(self, code: str) -> dict:
        import requests

        r = requests.post(OAUTH[self.site]["auth"] + "/oauth/token", headers=self._ua(), timeout=30, data={
            "client_id": self.client_id, "grant_type": "authorization_code", "code": code,
            "redirect_uri": self.redirect_uri, "scope": SCOPE, "code_verifier": self.verifier})
        if r.status_code != 200:
            raise RuntimeError(f"토큰 교환 실패 ({r.status_code}): {r.text[:300]}")
        return r.json()

    def api_bases(self) -> list[str]:
        base = OAUTH[self.site]
        out = [base["api"]]
        if self.site == "kakao":
            out = ["https://api.poe.kakaogames.com", base["auth"], "https://api.pathofexile.com"]
        seen, uniq = set(), []
        for b in out:
            if b not in seen:
                seen.add(b)
                uniq.append(b)
        return uniq

    def fetch_characters(self, token: str) -> tuple[str, list]:
        """(된 API 주소, 캐릭터 목록). GGG OAuth API: GET {base}/character/poe2."""
        import requests

        h = dict(self._ua(), Authorization="Bearer " + token, Accept="application/json")
        last = ""
        for base in self.api_bases():
            for path in ("/character/poe2", "/character", "/account/characters"):
                try:
                    r = requests.get(base + path, headers=h, timeout=30)
                except requests.RequestException as e:
                    last = str(e)
                    continue
                if r.status_code == 200:
                    j = r.json()
                    chars = j.get("characters") if isinstance(j, dict) else j
                    if isinstance(chars, list):
                        return base + path, chars
                last = f"{base + path} → {r.status_code} {r.text[:120]}"
        raise RuntimeError("캐릭터 목록 API 를 찾지 못했습니다. 마지막: " + last)

    def get_character(self, token: str, api_base: str, name: str) -> dict:
        import requests

        h = dict(self._ua(), Authorization="Bearer " + token, Accept="application/json")
        base = api_base.rsplit("/character", 1)[0]
        r = requests.get(f"{base}/character/poe2/{name}", headers=h, timeout=30)
        if r.status_code != 200:
            r = requests.get(f"{base}/character/{name}", headers=h, timeout=30)
        if r.status_code != 200:
            raise RuntimeError(f"캐릭터 정보 실패 ({r.status_code}): {r.text[:200]}")
        j = r.json()
        return j.get("character") or j


# ---------------------------------------------------------------- 로그인 (시스템 브라우저 + 진행 창)
def oauth_dialog(client_id: str, site: str = "kakao", port: int = DEFAULT_PORT, parent=None) -> dict | None:
    """기본 브라우저로 로그인/승인 → 콜백 → 토큰 → 캐릭터 목록까지 한 번에.
    작은 진행 창에 '승인 대기중 → 가져오는 중 → 완료'만 안내하고, 끝나면 자동으로 닫힌다.
    반환: {token, api_base, characters, params} (실패·취소면 None 또는 error 가 든 dict)."""
    import webbrowser

    from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
    from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

    class _Bridge(QObject):
        got = Signal(dict)
        step = Signal(str, object)

    bridge = _Bridge()
    result: dict = {}
    flow = OAuthFlow(client_id, site, port)
    got = {"done": False}

    def on_receive(d):  # 서버(다른 스레드) → 신호로 GUI (QTimer 는 스레드 못 넘음)
        if got["done"]:
            return
        got["done"] = True
        result.update(d)
        bridge.got.emit(d)

    flow.on_receive = on_receive
    try:
        url = flow.start()
    except OSError as e:
        from dialogs import info

        info(parent, "로컬 서버 오류", f"localhost:{port} 를 열지 못했습니다 (다른 프로그램이 쓰는 중일 수 있어요).\n{e}")
        return None

    dlg = QDialog(parent)
    dlg.setWindowTitle("PoE2 로그인")
    dlg.resize(460, 170)
    v = QVBoxLayout(dlg)
    v.setContentsMargins(18, 18, 18, 18)
    v.setSpacing(12)
    msg = QLabel("브라우저에서 로그인하고 <b>승인</b>을 눌러 주세요.<br>승인하면 자동으로 이어집니다. (승인 대기중…)")
    msg.setWordWrap(True)
    msg.setTextFormat(Qt.TextFormat.RichText)
    v.addWidget(msg)
    bar = QProgressBar()
    bar.setRange(0, 0)
    bar.setTextVisible(False)
    bar.setFixedHeight(6)
    v.addWidget(bar)
    row = QHBoxLayout()
    brow = QPushButton("브라우저 다시 열기")
    brow.clicked.connect(lambda: webbrowser.open(flow.authorize_url()))
    row.addWidget(brow)
    row.addStretch(1)
    close = QPushButton("취소")
    close.clicked.connect(dlg.reject)
    row.addWidget(close)
    v.addLayout(row)

    def _after(stage, data):
        bridge.step.emit(stage, data)

    def _render(stage, data):
        if stage == "token":
            result["token"] = data
            save_token(flow.site, flow.client_id, data)  # 이 PC 에 저장 → 다음부터 로그인 없이 · 1분 갱신
            msg.setText("✓ 로그인됨. 캐릭터 정보를 가져오는 중…")
        elif stage == "chars":
            api_base, chars = data
            result["api_base"], result["characters"] = api_base, chars
            msg.setText(f"✓ 캐릭터 {len(chars)}개를 불러왔어요.")
            bar.setRange(0, 1)
            bar.setValue(1)
            QTimer.singleShot(600, dlg.accept)  # 끝나면 창 자동으로 닫힘 → 목록은 가져오기 창에 표시
        elif stage == "error":
            bar.setRange(0, 1)
            msg.setText(f"<b>로그인/가져오기 실패:</b> {str(data)[:220]}")
            close.setText("닫기")

    def _work(code):
        try:
            tok = flow.exchange(code)
            _after("token", tok)
            at = tok.get("access_token")
            if at:
                api_base, chars = flow.fetch_characters(at)
                _after("chars", (api_base, chars))
        except Exception as e:  # noqa: BLE001
            _after("error", e)

    def _show(d):
        p = d.get("params", {})
        if p.get("error"):
            msg.setText(f"<b>로그인 거부/오류:</b> {p.get('error')} {p.get('error_description') or ''}")
            bar.setRange(0, 1)
            close.setText("닫기")
        elif p.get("code"):
            msg.setText("승인됨. 캐릭터 정보를 가져오는 중…")
            threading.Thread(target=_work, args=(p["code"],), daemon=True).start()

    # --- 앱 내장 브라우저 (QtWebEngine). 같은 프로필을 poe2_account 가 써서, 이 로그인으로 생긴
    #     카카오 세션으로 아이템 한글 이름까지 받아올 수 있다. 엔진이 없으면 시스템 브라우저로 폴백. ---
    view = None
    try:
        from PySide6.QtWebEngineWidgets import QWebEngineView

        import poe2_account

        view = QWebEngineView()
        view.setPage(_mk_login_page(view))
        view.setMinimumHeight(560)
        dlg.resize(560, 820)
        v.insertWidget(1, view, 1)
        view.load(_qurl(url))
    except Exception:  # noqa: BLE001 - QtWebEngine 없음 등 → 시스템 브라우저
        view = None

    def _establish_ko_session():
        """로그인으로 생긴 카카오 세션으로 poe2.kakaogames.com 세션(한글 데이터용)을 깨운다."""
        if view is None or flow.site != "kakao":
            return
        try:
            view.load(_qurl("https://poe2.kakaogames.com/my-account/overview"))
        except Exception:  # noqa: BLE001
            pass

    # chars 단계(성공) 뒤 한글 세션을 깨우고 창을 닫도록 _render 를 감싼다
    _orig_render = _render

    def _render2(stage, data):
        if stage == "chars" and view is not None:
            api_base, chars = data
            result["api_base"], result["characters"] = api_base, chars
            msg.setText(f"✓ 캐릭터 {len(chars)}개. 한글 이름 데이터 준비 중…")
            bar.setRange(0, 1)
            bar.setValue(1)
            _establish_ko_session()
            QTimer.singleShot(4500, dlg.accept)  # poe2 세션이 자리잡을 시간을 준 뒤 닫힘
            return
        _orig_render(stage, data)

    # --- 승인 뒤 덮개: 창 전체를 가리고 '자동으로 닫힘 · 기다려 주세요' 안내 (사이트 화면이 바뀌어도 안 헷갈리게) ---
    cover = QWidget(dlg)
    cover.setObjectName("cover")
    cover.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    cover.setStyleSheet(
        "#cover{background:rgba(18,15,11,235)}"
        "#card{background:#1e1a13;border:1px solid #3a3122;border-radius:14px}"
        "#ctitle{color:#ead197;font-size:19px;font-weight:bold}"
        "#cmsg{color:#c8bca4;font-size:14px}"
        "#cwarn{color:#e0a66a;font-size:13px}"
        "QProgressBar{background:#2a241a;border:none;border-radius:3px}"
        "QProgressBar::chunk{background:#c9a45c;border-radius:3px}")
    cv = QVBoxLayout(cover)
    cv.setContentsMargins(28, 28, 28, 28)
    card = QFrame()
    card.setObjectName("card")
    card.setFixedWidth(400)
    kv = QVBoxLayout(card)
    kv.setContentsMargins(28, 26, 28, 26)
    kv.setSpacing(14)
    ctitle = QLabel("로그인 승인 완료")
    ctitle.setObjectName("ctitle")
    ctitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
    kv.addWidget(ctitle)
    cbar = QProgressBar()
    cbar.setRange(0, 0)
    cbar.setTextVisible(False)
    cbar.setFixedHeight(6)
    kv.addWidget(cbar)
    cmsg = QLabel("캐릭터 정보를 가져오는 중…")
    cmsg.setObjectName("cmsg")
    cmsg.setTextFormat(Qt.TextFormat.RichText)
    cmsg.setAlignment(Qt.AlignmentFlag.AlignCenter)
    cmsg.setWordWrap(True)
    kv.addWidget(cmsg)
    cwarn = QLabel("이 창은 <b>자동으로 닫혀요.</b><br>닫지 말고 잠시만 기다려 주세요.")
    cwarn.setObjectName("cwarn")
    cwarn.setAlignment(Qt.AlignmentFlag.AlignCenter)
    cwarn.setTextFormat(Qt.TextFormat.RichText)
    cwarn.setWordWrap(True)
    kv.addWidget(cwarn)
    cv.addStretch(1)
    cv.addWidget(card, 0, Qt.AlignmentFlag.AlignHCenter)
    cv.addStretch(1)
    cover.hide()

    class _Fit(QObject):  # 창 크기가 바뀌면 덮개도 같이
        def eventFilter(self, obj, ev):  # noqa: N802
            if ev.type() == QEvent.Type.Resize:
                cover.setGeometry(dlg.rect())
            return False

    fit = _Fit(dlg)
    dlg.installEventFilter(fit)

    def _cover_show(text):
        cmsg.setText(text)
        cover.setGeometry(dlg.rect())
        cover.show()
        cover.raise_()

    def _on_got(d):
        p = d.get("params", {})
        if p.get("code") and not p.get("error"):
            _cover_show("캐릭터 정보를 가져오는 중…")
        _show(d)

    def _on_step(stage, data):
        if stage == "chars":
            n = len(data[1]) if isinstance(data, tuple) else 0
            _cover_show(f"✓ 캐릭터 {n}개를 불러왔어요.<br>한글 이름 데이터를 준비하는 중…")
        elif stage == "error":
            cover.hide()  # 실패 안내 · 닫기 버튼이 보이게
        _render2(stage, data)

    bridge.got.connect(_on_got)
    bridge.step.connect(_on_step)
    if view is None:
        webbrowser.open(url)
    else:
        brow.setText("시스템 브라우저로 열기")
    dlg.exec()
    flow.stop()
    return result or None


def _qurl(u: str):
    from PySide6.QtCore import QUrl

    return QUrl(u)


def _mk_login_page(parent):
    """poe2_account 와 같은 웹 프로필을 쓰는 페이지 (세션 쿠키·localStorage 공유)."""
    from PySide6.QtWebEngineCore import QWebEnginePage

    try:
        import poe2_account

        prof = poe2_account._profile()
        return QWebEnginePage(prof, parent)
    except Exception:  # noqa: BLE001
        return QWebEnginePage(parent)
