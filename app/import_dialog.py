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
from editor import NoWheelCombo
from pob import importers


class ImportDialog(FramelessDialog):
    """accept 되면 self.kind('json'|'xml'), self.payload, self.name, self.source 가 채워진다."""

    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.kind = self.payload = self.name = None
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
        cancel = QPushButton("취소")
        cancel.clicked.connect(self.reject)
        self.ok_btn = QPushButton("가져오기")
        self.ok_btn.setObjectName("Primary")
        self.ok_btn.clicked.connect(self._do_import)
        bh.addWidget(cancel)
        bh.addWidget(self.ok_btn)
        body.addLayout(bh)

        mode = int(settings.get("import_mode", 0))
        self.mode.button(mode).setChecked(True)
        self._set_mode(mode)

    # ---- 페이지 ----
    def _account_page(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.realm = NoWheelCombo()
        for label, code in importers.REALMS:
            self.realm.addItem(label, code)
        self.realm.setCurrentIndex(max(0, self.realm.findData(self.settings.get("realm", "kakao"))))
        self.realm.setFixedWidth(150)
        self.realm.currentIndexChanged.connect(lambda _i: self._check_login())
        # PoE2: 계정 이름 대신 공식 사이트 로그인 (앱 안 브라우저). 계정 이름 칸은 로그인된 이름 표시용
        self.account = QLineEdit(self.settings.get("account", ""))
        self.account.setReadOnly(True)
        self.account.setPlaceholderText("로그인하면 계정 이름이 여기 나와요")
        self.login_btn = QPushButton("로그인")
        self.login_btn.clicked.connect(self._login)
        self.logout_btn = QPushButton("로그아웃")
        self.logout_btn.clicked.connect(self._logout)
        self.list_btn = QPushButton("캐릭터 목록")
        self.list_btn.clicked.connect(self._load_list)
        row.addWidget(self.realm)
        row.addWidget(self.account, 1)
        row.addWidget(self.login_btn)
        row.addWidget(self.logout_btn)
        row.addWidget(self.list_btn)
        v.addLayout(row)
        self.char_list = QListWidget()
        self.char_list.setObjectName("ResultList")
        self.char_list.itemDoubleClicked.connect(lambda _: self._do_import())
        v.addWidget(self.char_list, 1)
        hint = QLabel(
            "PoE2 는 공개 캐릭터 API 가 없어서, 공식 사이트(카카오게임즈 또는 GGG)에 로그인해서 내 캐릭터를 받아와요.\n"
            "'로그인'을 누르면 앱 안에 로그인 창이 뜨고, 로그인 정보는 이 PC 의 앱 전용 저장소에만 남아요. "
            "한 번 로그인해 두면 '1분마다 갱신'도 됩니다."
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
        if i == 0:
            self._check_login()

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
        self.list_btn.setEnabled(not busy)
        self.busy_bar.setVisible(busy)
        if text:
            self._set_status(text, big=busy)

    # ---- 계정 (PoE2: 공식 사이트 로그인) ----
    def _check_login(self) -> None:
        """로그인 상태를 확인해서 계정 이름 · 버튼 표시."""
        import poe2_account

        realm = self.realm.currentData()
        self.settings["realm"] = realm
        self._set_status("로그인 상태 확인 중…")

        def done(st):
            if self.realm.currentData() != realm:
                return
            if st.get("loggedIn"):
                self.account.setText(st.get("account") or "")
                self._set_status(f"{poe2_account.SITES[realm][0]} 로그인됨. '캐릭터 목록'을 눌러 주세요.")
            else:
                self.account.setText("")
                self._set_status("로그인이 필요해요. '로그인'을 눌러 주세요.")
            self.logout_btn.setEnabled(bool(st.get("loggedIn")))

        run_async(lambda: poe2_account.status(realm), done, lambda m: self._set_status(m, True))

    def _login(self) -> None:
        import poe2_account

        realm = self.realm.currentData()
        if poe2_account.login_dialog(realm, self):
            self._check_login()
            self._load_list()

    def _logout(self) -> None:
        import poe2_account

        poe2_account.logout(self.realm.currentData())
        self.account.setText("")
        self.char_list.clear()
        self.logout_btn.setEnabled(False)
        self._set_status("로그아웃했어요. 이 앱에 저장된 로그인 정보를 지웠습니다.")

    def _load_list(self) -> None:
        if self._busy:
            return
        name = self.account.text().strip()
        realm = self.realm.currentData()
        self.settings.update(realm=realm)
        self._set_busy(True, "캐릭터 목록 받는 중…")
        run_async(lambda: importers.list_characters(name, realm), self._on_list, self._on_err)

    def _on_list(self, res) -> None:
        self._set_busy(False)
        self._account, chars = res
        self.account.setText(self._account)
        self.settings["account"] = self._account
        self.char_list.clear()
        chars.sort(key=lambda c: (c.get("league", ""), -int(c.get("level", 0))))
        for c in chars:
            it = QListWidgetItem(f"  {c.get('name')}    Lv {c.get('level')}  ·  {c.get('class')}  ·  {c.get('league')}")
            it.setData(Qt.ItemDataRole.UserRole, c)
            self.char_list.addItem(it)
        self.char_list.setCurrentRow(0)
        self._set_status(f"캐릭터 {len(chars)}개. 가져올 캐릭터를 선택하세요.")

    def _on_err(self, msg: str) -> None:
        self._set_busy(False)
        self._set_status(msg, True)

    # ---- 가져오기 ----
    def _do_import(self) -> None:
        if self._busy:
            return
        if self.pages.currentIndex() == 0:
            it = self.char_list.currentItem()
            if it is None:
                self._load_list() if not self.char_list.count() else self._set_status("캐릭터를 선택하세요.", True)
                return
            c = it.data(Qt.ItemDataRole.UserRole)
            realm = self.realm.currentData()
            account = self._account or self.account.text().strip()
            self._set_busy(True, f"{c['name']} 데이터 받는 중… (패시브 트리 · 장비 · 스킬)")

            def done(js):
                self.kind, self.payload, self.name = "json", js, c["name"]
                self.source = {"type": "account", "realm": realm, "account": account, "character": c}
                self.accept()

            run_async(lambda: importers.fetch_character(account, realm, c), done, self._on_err)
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
