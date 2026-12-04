"""PoE2 계정 연결 — 앱 안 브라우저(QtWebEngine)로 공식 사이트에 로그인해서 내 캐릭터를 받는다.

PoE2 는 공개 캐릭터 API 가 없다 (character-window 는 realm=poe2 를 무시하고 PoE1 캐릭터를 줌).
공식 사이트(카카오: poe2.kakaogames.com, GGG: pathofexile2.com)의 '내 계정 → 캐릭터' 화면과 같은 순서로 받는다:
  1) 로그인하면 사이트가 localStorage 에 __POESESSION(접속 토큰) · __POEREFRESH(갱신 토큰)를 저장
  2) /oauth/token  grant_type=internal:upgrade  request=<사이트 JS 에 들어 있는 공개 요청 값(scope internal:poe2:character)>
     → 캐릭터 읽기 권한이 붙은 토큰 (토큰이 만료됐으면 internal:refresh 로 먼저 갱신)
  3) /internal-api/my-account/characters?realm=poe2 · /internal-api/my-account/character/<id>?realm=poe2
토큰은 이 PC 의 앱 전용 브라우저 저장소(LOCAL/web)에만 있고, 그 사이트 말고는 어디로도 보내지 않는다.
나중에 GGG OAuth 가 승인되면 이 모듈만 바꾸면 됨 (importers 가 list_characters / get_character 만 씀).

스레드: QtWebEngine 은 GUI 스레드에서만 쓸 수 있음 → 백그라운드 스레드(run_async)에서 call() 을 부르면
신호로 GUI 스레드의 Bridge 에 일을 넘기고 결과를 기다린다. Bridge 는 GUI 스레드에서 init() 으로 만든다.
"""
from __future__ import annotations

import base64
import json
import re
import threading
import time
import uuid

from paths import LOCAL

SITES = {
    "kakao": ("카카오게임즈", "https://poe2.kakaogames.com"),
    "poe2": ("GGG (pathofexile2.com)", "https://pathofexile2.com"),
}
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/130.0.0.0 Safari/537.36")
REQ_CACHE = LOCAL / "poe2_request.json"
DEBUG_DIR = LOCAL / "poe2_debug"
WANT_SCOPE = "internal:poe2:character"


class LoginRequired(Exception):
    pass


# ---------------------------------------------------------------- 공개 요청 값 (사이트 JS 안의 JWT)
def _jwt_payload(tok: str) -> dict:
    try:
        p = tok.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
    except Exception:  # noqa: BLE001
        return {}


def find_request_token(site: str, force: bool = False) -> str:
    """사이트 JS 묶음에서 scope 가 internal:poe2:character 인 공개 요청 값을 찾는다 (하루 캐시).
    로그인 없이 누구나 받는 공개 파일만 읽음."""
    import requests

    try:
        c = json.loads(REQ_CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        c = {}
    hit = c.get(site)
    if hit and not force and time.time() - hit.get("at", 0) < 86400:
        return hit["token"]
    h = {"User-Agent": UA}
    if site != "poe2":
        # 카카오 사이트는 로그인 전엔 로그인 페이지만 줘서 JS 묶음을 볼 수 없음 → 같은 GGG 서버(pathofexile2.com)의 공개 값
        # (서명 주체가 같음: urn:pathofexile:production)
        tok = find_request_token("poe2", force)
        c[site] = {"token": tok, "at": time.time()}
        try:
            REQ_CACHE.write_text(json.dumps(c), encoding="utf-8")
        except OSError:
            pass
        return tok
    try:
        html = requests.get(SITES[site][1] + "/my-account/characters", headers=h, timeout=30).text
    except Exception:  # noqa: BLE001
        html = ""
    queue = list(dict.fromkeys(re.findall(r"https://[\w.-]+/[^\"' ]+?\.js", html)))
    seen: set[str] = set()
    tok_re = re.compile(r"\"(eyJhbGciOiJFUzI1NiJ9\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)\"")
    found = None
    while queue and len(seen) < 250 and not found:
        u = queue.pop(0)
        if u in seen:
            continue
        seen.add(u)
        try:
            s = requests.get(u, headers=h, timeout=30).text
        except Exception:  # noqa: BLE001
            continue
        for t in tok_re.findall(s):
            if _jwt_payload(t).get("scope") == WANT_SCOPE:
                found = t
                break
        d = u.rsplit("/", 1)[0]
        for m in re.findall(r"[\"'`](\.{0,2}/?[\w./-]*\.js)[\"'`]", s):
            name = m.split("/")[-1]
            if name and name != ".js":
                queue.append(d + "/" + name)
    if not found:
        raise RuntimeError("사이트에서 캐릭터 요청 값을 찾지 못했습니다 (사이트 구조가 바뀐 것 같아요).")
    c[site] = {"token": found, "at": time.time()}
    try:
        REQ_CACHE.parent.mkdir(parents=True, exist_ok=True)
        REQ_CACHE.write_text(json.dumps(c), encoding="utf-8")
    except OSError:
        pass
    return found


# ---------------------------------------------------------------- 브라우저 (GUI 스레드)
_JS = r"""
(function(){
  window.__ed = window.__ed || {};
  const ID = %(id)s, OP = %(op)s, REQ = %(req)s, ARG = %(arg)s;
  const put = v => { window.__ed[ID] = JSON.stringify(v); };
  const prof = () => { try { const p = JSON.parse(localStorage.getItem('__POEPROFILE') || 'null'); return p && p.name; } catch (e) { return null; } };
  (async () => {
    try {
      if (OP === 'status') return put({loggedIn: !!localStorage.getItem('__POEREFRESH'), account: prof()});
      if (OP === 'logout') { localStorage.removeItem('__POESESSION'); localStorage.removeItem('__POEREFRESH');
                             localStorage.removeItem('__POEPROFILE'); window.__edTok = null; return put({ok: true}); }
      if (!localStorage.getItem('__POEREFRESH')) return put({error: 'login'});
      const tok = async (params) => {
        const r = await fetch('/oauth/token', {method: 'POST', credentials: 'include',
          headers: {'Content-Type': 'application/x-www-form-urlencoded'}, body: new URLSearchParams(params)});
        if (!r.ok) return {status: r.status};
        const j = await r.json();
        localStorage.setItem('__POESESSION', j.access_token);
        localStorage.setItem('__POEREFRESH', j.refresh_token);
        if (j.sub) localStorage.setItem('__POEPROFILE', JSON.stringify({uuid: j.sub, name: j.username}));
        return {ok: true, token: j.access_token};
      };
      const upgrade = () => tok({client_id: 'internal', grant_type: 'internal:upgrade', request: REQ,
        token: localStorage.getItem('__POESESSION') || '', refresh_token: localStorage.getItem('__POEREFRESH')});
      const url = OP === 'list' ? '/internal-api/my-account/characters?realm=poe2&meta=latestCharacterId'
                                : '/internal-api/my-account/character/' + encodeURIComponent(ARG) + '?realm=poe2';
      // 사이트와 같은 형식: 'Authorization: DPoP <토큰>' + 쿠키 (Bearer 로 보내면 invalid_token)
      const get = async (t) => { const h = {Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest',
                                            'Accept-Language': 'en-US'};
                                  h['Authorization'] = 'DPoP ' + t;
                                  return fetch(url, {headers: h, credentials: 'include'}); };
      let r = window.__edTok ? await get(window.__edTok) : null;
      if (!r || r.status === 401) {
        let t = await upgrade();
        if (!t.ok) {
          const rf = await tok({client_id: 'internal', grant_type: 'internal:refresh', refresh_token: localStorage.getItem('__POEREFRESH')});
          if (!rf.ok) return put({error: 'login', status: rf.status});
          t = await upgrade();
          if (!t.ok) return put({error: 'upgrade', status: t.status});
        }
        window.__edTok = t.token;
        r = await get(t.token);
      }
      let body = await r.text();
      let used = '';
      if (OP === 'character' && r.status === 200 && !/"passives"\s*:/.test(body)) {
        // 기본 응답엔 장비만 옴 → 공통 'include' 옵션으로 패시브 · 스킬 · 주얼을 같이 요청 (되는 형식을 차례로 시도)
        const base = '/internal-api/my-account/character/' + encodeURIComponent(ARG) + '?realm=poe2';
        const tries = ['&include=passives,skills,jewels', '&include[]=passives&include[]=skills&include[]=jewels',
                       '&include=passives&include=skills&include=jewels'];
        for (const q of tries) {
          const h = {Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest', 'Accept-Language': 'en-US'};
          h['Authorization'] = 'DPoP ' + window.__edTok;
          const r2 = await fetch(base + q, {headers: h, credentials: 'include'});
          if (r2.status !== 200) continue;
          const b2 = await r2.text();
          if (/"passives"\s*:/.test(b2) || /"skills"\s*:/.test(b2)) { body = b2; used = q; break; }
        }
      }
      put({status: r.status, body: body, include: used, account: prof(), limits: r.headers.get('x-rate-limit-rules')});
    } catch (e) { put({error: 'js', message: String(e)}); }
  })();
})();
"""

_bridge = None


def _profile():
    from PySide6.QtWebEngineCore import QWebEngineProfile

    global _PROFILE
    try:
        return _PROFILE
    except NameError:
        pass
    p = QWebEngineProfile("ExileDelta2Login")
    path = str(LOCAL / "web")
    p.setPersistentStoragePath(path)
    p.setCachePath(str(LOCAL / "web" / "cache"))
    p.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
    # UA 는 엔진 기본값 그대로 (다른 크롬 버전으로 바꾸면 실제 엔진과 안 맞아 Cloudflare 확인이 끝없이 반복됨)
    _PROFILE = p
    return p


def _make_bridge():
    from PySide6.QtCore import QObject, QTimer, QUrl, Signal, Slot
    from PySide6.QtWebEngineCore import QWebEnginePage

    class Bridge(QObject):
        request = Signal(str)

        def __init__(self):
            super().__init__()
            self.pages: dict[str, QWebEnginePage] = {}
            self.ready: dict[str, bool] = {}
            self.waiting: dict[str, list] = {}
            self.results: dict[str, dict] = {}
            self.events: dict[str, threading.Event] = {}
            self.request.connect(self._start)

        def _page(self, site: str):
            pg = self.pages.get(site)
            if pg is None:
                pg = QWebEnginePage(_profile(), self)
                self.pages[site] = pg
                self.ready[site] = False
                self.waiting[site] = []

                def loaded(ok, site=site):
                    self.ready[site] = True
                    for job in self.waiting.pop(site, []):
                        self._run(job)
                    self.waiting[site] = []

                pg.loadFinished.connect(loaded)
                # 사이트 화면 스크립트가 돌지 않는 같은 출처의 가벼운 JSON 주소 (localStorage 는 같은 출처라 공유됨)
                pg.load(QUrl(SITES[site][1] + "/internal-api/content.json"))
            return pg

        @Slot(str)
        def _start(self, payload: str) -> None:
            job = json.loads(payload)
            self._page(job["site"])
            if self.ready.get(job["site"]):
                self._run(job)
            else:
                self.waiting[job["site"]].append(job)

        def _run(self, job: dict) -> None:
            pg = self.pages[job["site"]]
            js = _JS % {"id": json.dumps(job["id"]), "op": json.dumps(job["op"]),
                        "req": json.dumps(job.get("req") or ""), "arg": json.dumps(job.get("arg") or "")}
            pg.runJavaScript(js)
            t0 = time.monotonic()

            def poll():
                def got(v):
                    if v:
                        self._finish(job["id"], json.loads(v))
                    elif time.monotonic() - t0 > job.get("timeout", 60):
                        self._finish(job["id"], {"error": "timeout"})
                    else:
                        QTimer.singleShot(200, poll)

                pg.runJavaScript(f"(window.__ed||{{}})[{json.dumps(job['id'])}] || null", 0, got)

            QTimer.singleShot(150, poll)

        def _finish(self, jid: str, res: dict) -> None:
            self.results[jid] = res
            ev = self.events.pop(jid, None)
            if ev:
                ev.set()

        def reset(self, site: str) -> None:
            pg = self.pages.pop(site, None)
            self.ready.pop(site, None)
            if pg is not None:
                pg.deleteLater()

    return Bridge()


def init() -> None:
    """GUI 스레드에서 한 번 (메인 창 만들 때)."""
    global _bridge
    if _bridge is None:
        _bridge = _make_bridge()


def call(site: str, op: str, arg: str = "", req: str = "", timeout: float = 60) -> dict:
    """백그라운드 스레드에서 호출. 결과 dict."""
    if _bridge is None:
        raise RuntimeError("계정 연결이 준비되지 않았습니다.")
    from PySide6.QtCore import QThread

    if QThread.currentThread() is _bridge.thread():
        raise RuntimeError("poe2_account.call 은 백그라운드 스레드에서만")
    jid = uuid.uuid4().hex
    ev = threading.Event()
    _bridge.events[jid] = ev
    _bridge.request.emit(json.dumps({"id": jid, "site": site, "op": op, "arg": arg, "req": req, "timeout": timeout}))
    if not ev.wait(timeout + 15):
        raise RuntimeError("사이트 응답이 없습니다.")
    return _bridge.results.pop(jid, {})


def _api(site: str, op: str, arg: str = "") -> tuple[dict, str | None]:
    req = find_request_token(site)
    res = call(site, op, arg, req)
    if res.get("error") == "upgrade":
        # 사이트가 바뀌어 요청 값이 달라졌을 수 있음 → 새로 찾아 한 번 더
        req = find_request_token(site, force=True)
        res = call(site, op, arg, req)
    if res.get("error") == "login":
        raise LoginRequired("로그인이 필요합니다. 가져오기 창에서 '로그인'을 눌러 다시 로그인해 주세요.")
    if res.get("error"):
        raise RuntimeError(f"캐릭터 정보를 받지 못했습니다 ({res.get('error')} {res.get('status') or res.get('message') or ''})")
    st = res.get("status")
    if st == 401:
        raise LoginRequired("로그인이 만료됐습니다. 가져오기 창에서 '로그인'을 다시 해 주세요.")
    if st == 429:
        raise RuntimeError("요청이 너무 많습니다. 잠시 후 다시 시도하세요.")
    if st != 200:
        raise RuntimeError(f"서버 응답 오류 ({st})")
    try:
        body = json.loads(res.get("body") or "{}")
    except ValueError as e:
        raise RuntimeError("서버 응답을 읽지 못했습니다.") from e
    _debug(f"{op}.json", body)
    d = body.get("data") if isinstance(body, dict) else None
    _debug(f"{op}_meta.json", {"include": res.get("include"), "status": st,
                               "keys": list(d.keys()) if isinstance(d, dict) else None})
    return body, res.get("account")


def _debug(name: str, data) -> None:
    """문제 진단용으로 마지막 응답(캐릭터 데이터만, 토큰 없음)을 남김."""
    try:
        DEBUG_DIR.mkdir(parents=True, exist_ok=True)
        (DEBUG_DIR / name).write_text(json.dumps(data, ensure_ascii=False)[:5_000_000], encoding="utf-8")
    except OSError:
        pass


def status(site: str) -> dict:
    return call(site, "status", timeout=20)


def list_characters(site: str) -> tuple[str, list[dict]]:
    body, account = _api(site, "list")
    chars = body.get("data") if isinstance(body, dict) else body
    if not isinstance(chars, list):
        raise RuntimeError("캐릭터 목록 형식을 알 수 없습니다.")
    out = []
    for c in chars:
        if isinstance(c, dict) and c.get("name"):
            out.append({"id": c.get("id"), "name": c.get("name"), "class": c.get("class"),
                        "level": c.get("level"), "league": c.get("league"), "realm": c.get("realm") or "poe2"})
    return account or "", out


def get_character(site: str, char_id: str) -> dict:
    body, _ = _api(site, "character", char_id)
    data = body.get("data") or body.get("character") or body if isinstance(body, dict) else None
    if not isinstance(data, dict) or not data.get("name"):
        raise RuntimeError("캐릭터 정보 형식을 알 수 없습니다.")
    # 사이트 내부 API 는 장비만 줌 (패시브 · 스킬 없음, include 옵션도 무시 — 2026-12-03 확인)
    # → 엔진이 기존 빌드(PoB2 코드로 넣은 트리 · 스킬)에 장비 · 레벨만 바꿔 끼움 (headless es_update_equipment)
    return data


# ---------------------------------------------------------------- 로그인 창
def login_dialog(site: str, parent=None) -> bool:
    """사이트 로그인 창. 로그인되면 True (창은 자동으로 닫힘)."""
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtWebEngineCore import QWebEnginePage
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

    name, base = SITES[site]
    dlg = QDialog(parent)
    dlg.setWindowTitle(f"PoE2 로그인 — {name}")
    dlg.resize(1000, 760)
    v = QVBoxLayout(dlg)
    v.setContentsMargins(8, 8, 8, 8)
    top = QHBoxLayout()
    msg = QLabel(f"{name} 계정으로 로그인해 주세요. 로그인되면 이 창은 자동으로 닫혀요. "
                 "(로그인 정보는 이 PC 의 앱 전용 저장소에만 남아요)")
    msg.setWordWrap(True)
    top.addWidget(msg, 1)
    close = QPushButton("닫기")
    close.clicked.connect(dlg.reject)
    top.addWidget(close)
    v.addLayout(top)
    view = QWebEngineView(dlg)

    class _Page(QWebEnginePage):
        def createWindow(self, _type):  # 로그인 팝업(새 창)은 같은 창에서 열기
            return self

    page = _Page(_profile(), view)
    view.setPage(page)
    v.addWidget(view, 1)
    view.load(QUrl(base + "/my-account"))
    done = {"ok": False}

    def check():
        if not dlg.isVisible():
            return
        url = view.url().toString()

        def got(v):
            if v and url.startswith(base):
                done["ok"] = True
                msg.setText(f"로그인됨: {v}  — 잠시 뒤 창이 닫혀요")
                if _bridge is not None:
                    _bridge.reset(site)  # 숨은 페이지가 새 로그인 상태를 다시 읽게
                QTimer.singleShot(1200, dlg.accept)
            else:
                QTimer.singleShot(1000, check)

        if url.startswith(base):
            page.runJavaScript("(function(){try{if(!localStorage.getItem('__POEREFRESH'))return null;"
                               "var p=JSON.parse(localStorage.getItem('__POEPROFILE')||'null');"
                               "return (p&&p.name)||'계정';}catch(e){return null}})()", 0, got)
        else:
            QTimer.singleShot(1000, check)

    QTimer.singleShot(1500, check)
    dlg.exec()
    return done["ok"]


def logout(site: str) -> None:
    """이 앱의 로그인 정보 지우기 (GUI 스레드). 사이트 쿠키와 저장된 토큰을 지움."""
    p = _profile()
    p.cookieStore().deleteAllCookies()
    if _bridge is None:
        return
    pg = _bridge._page(site)

    def clear(*_):
        pg.runJavaScript("localStorage.clear()")

    if _bridge.ready.get(site):
        clear()
    else:
        pg.loadFinished.connect(clear)
