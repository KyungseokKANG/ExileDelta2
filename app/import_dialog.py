"""캐릭터 가져오기 다이얼로그: 계정(공개 프로필) / PoB 코드·링크."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from asyncjob import run_async
from dialogs import DragHeader, FramelessDialog
from pob import importers


class ImportDialog(FramelessDialog):
    """accept 되면 self.kind('json'|'xml'), self.payload, self.name, self.source 가 채워진다."""

    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.kind = self.payload = self.name = None
        self.base_xml: str | None = None  # PoE2 계정 가져오기: 트리 · 스킬이 담긴 PoB2 빌드 (장비는 사이트에서)
        self.source: dict = {}
        self._account = ""
        self._busy = False
        self.resize(720, 560)

        v = QVBoxLayout(self.frame)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        header = DragHeader()
        hh = QHBoxLayout(header)
        hh.setContentsMargins(18, 0, 0, 0)
        t = QLabel("캐릭터 가져오기")
        t.setObjectName("DialogTitle")
        hh.addWidget(t)
        hh.addStretch(1)
        close = QToolButton()
        close.setObjectName("WinClose")
        close.setText("")
        close.setFixedSize(46, 40)
        close.clicked.connect(self.reject)
        hh.addWidget(close)
        v.addWidget(header)

        body = QVBoxLayout()
        body.setContentsMargins(20, 16, 20, 16)
        body.setSpacing(12)
        v.addLayout(body, 1)

        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.mode = QButtonGroup(self)
        for i, label in enumerate(["계정에서 가져오기", "PoB 코드 / 링크"]):
            b = QPushButton(label)
            b.setObjectName("FilterChip")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.mode.addButton(b, i)
            chips.addWidget(b)
        chips.addStretch(1)
        body.addLayout(chips)

        self.pages = QStackedWidget()
        body.addWidget(self.pages, 1)
        self.pages.addWidget(self._account_page())
        self.pages.addWidget(self._code_page())
        self.mode.idClicked.connect(self._set_mode)

        self.status = QLabel("")
        self.status.setObjectName("DialogSub")
        self.status.setWordWrap(True)
        body.addWidget(self.status)
        self.busy_bar = QProgressBar()
        self.busy_bar.setRange(0, 0)
        self.busy_bar.setTextVisible(False)
        self.busy_bar.setFixedHeight(6)
        self.busy_bar.hide()
        body.addWidget(self.busy_bar)

        bh = QHBoxLayout()
        bh.addStretch(1)
        self.cancel_btn = QPushButton("취소")
        self.cancel_btn.clicked.connect(self.reject)
        self.ok_btn = QPushButton("가져오기")
        self.ok_btn.setObjectName("Primary")
        self.ok_btn.clicked.connect(self._do_import)
        bh.addWidget(self.cancel_btn)
        bh.addWidget(self.ok_btn)
        body.addLayout(bh)

        mode = int(settings.get("import_mode", 0))
        self.mode.button(mode).setChecked(True)
        self._set_mode(mode)

    # ---- 페이지 ----
    def _account_page(self) -> QWidget:
        import poe2_oauth

        self._oauth_local = poe2_oauth.local_config()  # oauth.txt(로컬/exe) 에서 client_id·포트·realm
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.oauth_btn = QPushButton("GGG OAuth 로그인")
        self.oauth_btn.setObjectName("Primary")
        self.oauth_btn.clicked.connect(self._login)
        row.addWidget(self.oauth_btn)
        row.addStretch(1)
        v.addLayout(row)
        self.char_list = QListWidget()
        self.char_list.setObjectName("ResultList")
        self.char_list.itemDoubleClicked.connect(lambda _: self._do_import())
        v.addWidget(self.char_list, 1)
        hint = QLabel(
            "'GGG OAuth 로그인'을 누르면 브라우저에서 로그인 → 승인하면 캐릭터 목록이 떠요. "
            "트리 · 스킬 · 장비를 전부 가져오고 '1분마다 갱신'도 됩니다. 로그인 정보는 이 PC 에만 저장돼요.\n"
            "목록에서 캐릭터를 더블클릭하면 가져옵니다."
        )
        hint.setWordWrap(True)
        hint.setObjectName("SectionLabel")
        v.addWidget(hint)
        return w

    def _code_page(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        self.code = QPlainTextEdit()
        self.code.setPlaceholderText(
            "PoB2 에서 Import/Export Build → Generate 로 만든 코드를 붙여넣거나\n"
            "pobb.in · poe.ninja(poe2) · maxroll(poe2) · pob.codes · pastebin 링크를 붙여넣으세요."
        )
        v.addWidget(self.code, 1)
        self.code_name = QLineEdit()
        self.code_name.setPlaceholderText("캐릭터 이름 (비워두면 자동)")
        v.addWidget(self.code_name)
        return w

    def _set_mode(self, i: int) -> None:
        self.pages.setCurrentIndex(i)
        self.settings["import_mode"] = i
        self._set_status("")
        # 계정 탭(0): 로그인 버튼 하나로 진행 → 아래 취소/가져오기 숨김. 코드 탭(1): 가져오기 버튼 필요
        self.cancel_btn.setVisible(i == 1)
        self.ok_btn.setVisible(i == 1)
        if i == 0:
            if self.char_list.count():  # 이미 받은 목록이 있으면 다시 요청하지 않음 (요청 한도 아낌)
                self._set_status(f"캐릭터 {self.char_list.count()}개. 가져올 캐릭터를 더블클릭하세요.")
            else:
                self._account_enter()

    def _set_status(self, text: str, error: bool = False, big: bool = False) -> None:
        self.status.setText(text)
        if error:
            self.status.setStyleSheet("color: #ff8f78;")
        elif big:
            self.status.setStyleSheet("color: #ead197; font-size: 15px; font-weight: bold;")
        else:
            self.status.setStyleSheet("")

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self._busy = busy
        self.ok_btn.setEnabled(not busy)
        self.ok_btn.setText("가져오는 중…" if busy else "가져오기")
        self.oauth_btn.setEnabled(not busy)
        self.busy_bar.setVisible(busy)
        if text:
            self._set_status(text, big=busy)

    # ---- 계정 (PoE2: 공식 OAuth 로그인, 버튼 하나) ----
    def _oauth_params(self) -> tuple[str, str, int]:
        """(client_id, realm, port) — oauth.txt(로컬/exe) 우선, 없으면 설정/기본값."""
        import poe2_oauth

        lo = self._oauth_local or {}
        cid = lo.get("client_id") or self.settings.get("oauth_client_id", "kasmablue")
        realm = lo.get("realm") or self.settings.get("realm", "kakao")
        port = lo.get("port") or self.settings.get("oauth_port") or poe2_oauth.DEFAULT_PORT
        self._realm = realm
        return cid, realm, int(port)

    def _account_enter(self) -> None:
        """계정 탭을 열 때: 이미 로그인(토큰)돼 있으면 캐릭터 목록을 바로 불러옴."""
        import poe2_oauth

        cid, realm, _port = self._oauth_params()
        if poe2_oauth.logged_in(realm):
            self._load_chars(realm)
        else:
            self._set_status("'GGG OAuth 로그인'을 눌러 주세요.")

    def _login(self) -> None:
        import poe2_oauth

        if self._busy:
            return
        cid, realm, port = self._oauth_params()
        self._set_status("브라우저에서 로그인하고 승인해 주세요…")
        res = poe2_oauth.oauth_dialog(cid, realm, port, self)
        if res and res.get("characters") is not None:
            self._fill_list(res["characters"])
        elif res and res.get("token"):
            self._load_chars(realm)  # 토큰은 받았는데 목록을 못 받았으면 다시 시도
        else:
            p = (res or {}).get("params") or {}
            if p.get("error"):
                self._set_status(f"로그인 거부/오류: {p.get('error')} {p.get('error_description') or ''}", True)
            else:
                self._set_status("로그인이 완료되지 않았어요. 다시 시도해 주세요.")

    def _load_chars(self, realm: str) -> None:
        if self._busy:
            return
        self._set_busy(True, "캐릭터 정보를 가져오는 중…")
        run_async(lambda: importers.list_characters("", realm), lambda r: self._fill_list(r[1]), self._on_err)

    def _fill_list(self, chars: list) -> None:
        self._set_busy(False)
        self.char_list.clear()
        chars = list(chars or [])
        chars.sort(key=lambda c: (c.get("league", ""), -int(c.get("level", 0))))
        for c in chars:
            it = QListWidgetItem(f"  {c.get('name')}    Lv {c.get('level')}  ·  {c.get('class')}  ·  {c.get('league')}")
            it.setData(Qt.ItemDataRole.UserRole, c)
            self.char_list.addItem(it)
        if chars:
            self.char_list.setCurrentRow(0)
            self._set_status(f"캐릭터 {len(chars)}개. 가져올 캐릭터를 더블클릭하세요.")
        else:
            self._set_status("이 계정에 PoE2 캐릭터가 없어요.")

    def _on_err(self, msg: str) -> None:
        self._set_busy(False)
        if "한도" in msg or "429" in msg:
            msg = msg.replace("\n", " ") + "\n(자동 갱신도 한도가 풀릴 때까지 쉬어요. 로그인은 그대로 유지돼요.)"
        self._set_status(msg, True)

    # ---- 가져오기 ----
    def _do_import(self) -> None:
        if self._busy:
            return
        if self.pages.currentIndex() == 0:
            it = self.char_list.currentItem()
            if it is None:
                self._set_status("캐릭터를 더블클릭하세요.", True)
                return
            c = it.data(Qt.ItemDataRole.UserRole)
            realm = getattr(self, "_realm", None) or self._oauth_params()[1]
            self._set_busy(True, f"{c['name']} 받는 중… (트리 · 스킬 · 장비)")

            def done(js):
                self.kind, self.payload, self.name = "json", js, c["name"]
                self.source = {"type": "account", "realm": realm, "account": c.get("name"), "character": c}
                self.accept()

            run_async(lambda: importers.fetch_character("", realm, c), done, self._on_err)
        else:
            text = self.code.toPlainText()
            self._set_busy(True, "빌드 코드 확인 중…")

            def done(res):
                xml, origin = res
                self.kind, self.payload = "xml", xml
                self.name = self.code_name.text().strip() or ""
                self.source = {"type": "code", "link": origin if origin.startswith("http") else ""}
                self.accept()

            run_async(lambda: importers.resolve_code_or_link(text), done, self._on_err)
