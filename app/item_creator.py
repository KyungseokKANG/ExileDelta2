"""아이템 만들기 창 (PoB Items 탭의 'Craft item' / 유니크 DB / 아이템 텍스트 편집과 같은 기능).

- 유니크: 그 슬롯에 들어가는 유니크 목록 → 버전(variant)·유동 수치 슬라이더
- 베이스로 만들기: 베이스 종류/베이스/희귀도 → 접두·접미 옵션을 골라 티어·수치 지정 (PoB Craft 와 같은 옵션 목록)
- 텍스트: 게임 Ctrl+C 텍스트(한글/영문) 또는 PoB 아이템 텍스트를 붙여넣어 시작, 지금 장착한 아이템에서 시작
작업 중인 아이템은 PoB 엔진(es_draft_*)이 들고 있고, 바꿀 때마다 '지금 장비 대비' 변화를 다시 계산한다.
"""
from __future__ import annotations

import html
import re
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import ko2en
from dialogs import LayerPopup, SearchEdit
from overlay import Overlay

DIM = "#968b7a"
RARITY_KO = {"NORMAL": "일반", "MAGIC": "마법", "RARE": "희귀", "UNIQUE": "고유", "RELIC": "유물"}
RARITY_COL = {"UNIQUE": "#d08a4a", "RARE": "#e8d77a", "MAGIC": "#8f9fff", "NORMAL": "#ddd5c6", "RELIC": "#82d68f"}
KIND_KO = {"enchant": "인챈트", "implicit": "implicit", "explicit": ""}
# PoB '모드 추가' 특수 소스 — 일반 접두/접미·직접 입력 외에 게임의 특수 출처로만 붙는 옵션들
SOURCE_KO = {"essence": "에센스", "desecrated": "훼손", "corrupted": "타락"}
SOURCE_COL = {"essence": "#8fd6c0", "desecrated": "#c99adf", "corrupted": "#e08a6a"}
HANGUL = re.compile(r"[가-힣]")
# 베이스 종류(카테고리) 이름 영문 → 한글 (PoB data.itemBaseTypeList 는 영문 단수형)
TYPE_KO = {
    "Body Armour": "갑옷", "Helmet": "투구", "Gloves": "장갑", "Boots": "장화",
    "Shield": "방패", "Focus": "집중구", "Buckler": "버클러", "Quiver": "화살통",
    "Amulet": "목걸이", "Talisman": "부적", "Ring": "반지", "Belt": "허리띠", "Charm": "호부",
    "One Hand Mace": "한손 철퇴", "Two Hand Mace": "양손 철퇴", "Sceptre": "셉터", "Wand": "마법봉",
    "Staff": "지팡이", "Warstaff": "육척봉", "Quarterstaff": "육척봉", "Spear": "창",
    "Bow": "활", "Crossbow": "쇠뇌", "One Hand Sword": "한손 검", "Two Hand Sword": "양손 검",
    "One Hand Axe": "한손 도끼", "Two Hand Axe": "양손 도끼", "Dagger": "단검", "Claw": "클로",
    "Flail": "도리깨", "Jewel": "주얼", "Flask": "플라스크", "Fishing Rod": "낚싯대",
    "TrapTool": "덫 도구", "Transcendent Limb": "초월한 지체",
}
# 방어 서브타입 등 (PoB2 종류는 "Body Armour: Armour/Energy Shield" 처럼 '종류: 서브/서브')
SUBTYPE_KO = {
    "Armour": "방어구", "Evasion": "회피", "Energy Shield": "에너지 보호막",
    "Life": "생명력", "Mana": "마나", "Radius": "반경", "Warstaff": "육척봉",
    "Transcendent Arm": "초월 팔", "Transcendent Leg": "초월 다리",
}


def _type_ko(t: str) -> str:
    """'Body Armour: Armour/Energy Shield' → '갑옷: 방어구/에너지 보호막' (콜론·슬래시 단위로 번역)."""
    head, _, tail = t.partition(": ")
    head_ko = TYPE_KO.get(head) or ko2en.name_ko(head) or head
    if not tail:
        return head_ko
    sub_ko = "/".join(SUBTYPE_KO.get(p) or ko2en.name_ko(p) or p for p in tail.split("/"))
    return f"{head_ko}: {sub_ko}"


def _nm(en: str) -> str:
    ko = ko2en.name_ko(en)
    return f"{ko}  ({en})" if ko and ko != en else en


class ItemCreator(QWidget):
    def __init__(self, page, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.page = page
        self.client = page.client
        self.slot = ""
        self.slot_label = ""
        self.cid = None
        self.info: dict | None = None
        self.catalog: dict | None = None
        self.busy = 0
        self.edit_mode = False
        self.add_mode = False
        self.add_path = ""
        self._cand_slots: list[dict] = []
        self._pending_edit: dict | None = None
        self.setObjectName("CreatorWin")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("#CreatorWin { background: #15120e; } #CreatorWin QLabel { font-size: 10.5pt; }"
                           "#CreatorPanel { background: #1b1712; border: 1px solid #2c251c; border-radius: 8px; }")
        self.resize(1240, 820)

        root = QHBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(12)

        # ---------------- 왼쪽: 어디서 시작할지
        left = QFrame()
        self.left = left
        left.setObjectName("CreatorPanel")
        left.setFixedWidth(400)
        lv = QVBoxLayout(left)
        lv.setContentsMargins(10, 10, 10, 10)
        self.head = QLabel()
        self.head.setObjectName("CardTitle")
        lv.addWidget(self.head)
        self.tabs = QTabWidget()
        lv.addWidget(self.tabs, 1)

        # 유니크
        tu = QWidget()
        uv = QVBoxLayout(tu)
        self.u_search = SearchEdit()
        self.u_search.setPlaceholderText("유니크 검색 (한글/영문)")
        self.u_search.searchChanged.connect(lambda _t: self._fill_uniques())
        self.u_list = QListWidget()
        self.u_list.itemClicked.connect(lambda it: self._new({"from": "unique", "name": it.data(Qt.ItemDataRole.UserRole)}))
        uv.addWidget(self.u_search)
        uv.addWidget(self.u_list, 1)
        self.tabs.addTab(tu, "유니크")

        # 베이스로 만들기: ① 종류 고르기 → ② 베이스 고르기 → ③ 시작
        tb = QWidget()
        bv = QVBoxLayout(tb)
        tl = QLabel("① 종류")
        tl.setStyleSheet("color: #c8a96a; font-weight: bold;")
        bv.addWidget(tl)
        self.b_type = QComboBox()
        self.b_type.setMaxVisibleItems(24)
        self.b_type.currentIndexChanged.connect(self._fill_bases)
        bv.addWidget(self.b_type)
        bl = QLabel("② 베이스 (더블클릭하면 바로 시작)")
        bl.setStyleSheet("color: #c8a96a; font-weight: bold;")
        bv.addWidget(bl)
        self.b_search = SearchEdit()
        self.b_search.setPlaceholderText("이 종류 안에서 베이스 검색 (한글/영문) — 비우면 전체")
        self.b_search.searchChanged.connect(lambda _t: self._fill_bases())
        bv.addWidget(self.b_search)
        self.b_list = QListWidget()
        self.b_list.itemDoubleClicked.connect(lambda _it: self._new_base())
        bv.addWidget(self.b_list, 1)
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("희귀도"))
        self.b_rarity = QComboBox()
        for k, v in (("RARE", "희귀"), ("MAGIC", "마법"), ("NORMAL", "일반")):
            self.b_rarity.addItem(v, k)
        r1.addWidget(self.b_rarity)
        self.b_title = QLineEdit()
        self.b_title.setPlaceholderText("이름 (선택 — 안 쓰면 자동)")
        r1.addWidget(self.b_title, 1)
        bv.addLayout(r1)
        bb = QPushButton("③ 이 베이스로 시작")
        bb.setObjectName("Primary")
        bb.clicked.connect(self._new_base)
        bv.addWidget(bb)
        # ＋ 레어: PoB 아이템 텍스트(또는 게임 Ctrl+C)를 붙여넣어 옵션째로 시작
        self.pob_paste_btn = QPushButton("PoB 코드 붙여넣기")
        self.pob_paste_btn.setToolTip("PoB 아이템 텍스트(또는 게임에서 Ctrl+C 한 글)를 붙여넣으면\n"
                                      "베이스·옵션이 그대로 들어간 아이템으로 시작해요")
        self.pob_paste_btn.clicked.connect(self._paste_pob)
        self.pob_paste_btn.setVisible(False)
        bv.addWidget(self.pob_paste_btn)
        self.tabs.addTab(tb, "베이스로 만들기")

        # 레어 템플릿 (PoB rare DB)
        tr = QWidget()
        rv = QVBoxLayout(tr)
        rl = QLabel("PoB 에 들어 있는 레어 예시 아이템 (옵션을 골라 바꿀 수 있음)")
        rl.setStyleSheet(f"color: {DIM};")
        rl.setWordWrap(True)
        rv.addWidget(rl)
        self.r_list = QListWidget()
        self.r_list.itemClicked.connect(lambda it: self._new({"from": "rare", "name": it.data(Qt.ItemDataRole.UserRole)}))
        rv.addWidget(self.r_list, 1)
        self.tabs.addTab(tr, "레어 예시")

        # 텍스트
        tt = QWidget()
        tv = QVBoxLayout(tt)
        cur = QPushButton("지금 장착한 아이템에서 시작")
        cur.clicked.connect(lambda: self._new({"from": "equipped"}))
        tv.addWidget(cur)
        hl = QLabel("게임에서 Ctrl+C 한 아이템 텍스트(한글/영문) 또는 PoB 아이템 텍스트를 붙여넣으세요.")
        hl.setWordWrap(True)
        hl.setStyleSheet(f"color: {DIM};")
        tv.addWidget(hl)
        self.t_edit = QPlainTextEdit()
        tv.addWidget(self.t_edit, 1)
        tl = QPushButton("이 텍스트로 시작")
        tl.setObjectName("Primary")
        tl.clicked.connect(self._new_text)
        tv.addWidget(tl)
        self.tabs.addTab(tt, "텍스트")
        root.addWidget(left)

        # ---------------- 오른쪽: 편집 + 결과
        right = QVBoxLayout()
        right.setSpacing(10)
        ed = QFrame()
        ed.setObjectName("CreatorPanel")
        ev = QVBoxLayout(ed)
        ev.setContentsMargins(12, 10, 12, 10)
        self.title = QLabel("왼쪽에서 유니크 / 베이스 / 텍스트를 골라 시작하세요")
        self.title.setTextFormat(Qt.TextFormat.RichText)
        self.title.setWordWrap(True)
        ev.addWidget(self.title)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body = QWidget()
        self.body_l = QVBoxLayout(self.body)
        self.body_l.setContentsMargins(0, 0, 6, 0)
        self.body_l.setSpacing(8)
        self.scroll.setWidget(self.body)
        ev.addWidget(self.scroll, 1)
        right.addWidget(ed, 3)

        res = QFrame()
        res.setObjectName("CreatorPanel")
        resv = QVBoxLayout(res)
        resv.setContentsMargins(12, 10, 12, 10)
        self.res_title = QLabel()
        self.res_title.setTextFormat(Qt.TextFormat.RichText)
        resv.addWidget(self.res_title)
        self.result = QLabel()
        self.result.setTextFormat(Qt.TextFormat.RichText)
        self.result.setWordWrap(True)
        resv.addWidget(self.result)
        btns = QHBoxLayout()
        self.status = QLabel()
        self.status.setStyleSheet(f"color: {DIM};")
        btns.addWidget(self.status, 1)
        self.slot_pick_lab = QLabel("넣을 부위")
        self.slot_pick_lab.setStyleSheet("color: #c8a96a;")
        self.slot_pick_lab.setVisible(False)
        btns.addWidget(self.slot_pick_lab)
        self.slot_pick = QComboBox()
        self.slot_pick.setMinimumWidth(220)
        self.slot_pick.setVisible(False)
        self.slot_pick.activated.connect(self._pick_slot)
        btns.addWidget(self.slot_pick)
        self.reset_btn = QPushButton("원래대로")
        self.reset_btn.setToolTip("지금 장착한 아이템 상태로 되돌립니다 (아직 적용 안 한 변경 취소)")
        self.reset_btn.clicked.connect(lambda: self._new({"from": "equipped"}))
        btns.addWidget(self.reset_btn)
        self.equip_btn = QPushButton("이 슬롯에 장착")
        self.equip_btn.setObjectName("Primary")
        self.equip_btn.clicked.connect(self._equip)
        btns.addWidget(self.equip_btn)
        close = QPushButton("닫기")
        close.clicked.connect(self.close)
        btns.addWidget(close)
        resv.addLayout(btns)
        right.addWidget(res, 0)
        root.addLayout(right, 1)

        self._range_timer = QTimer(self, singleShot=True, interval=140, timeout=self._flush_edit)
        self.range_labels: dict[tuple, QLabel] = {}
        self.row_state: dict[tuple, tuple] = {}  # (kind, idx) -> (묶음 key, modId, range) 줄마다 고른 옵션
        self.row_lines: dict[tuple, int] = {}
        self.popup = LayerPopup(self)  # 완료·실패 안내 (창 안 레이어 팝업, Esc/✕ 로 닫힘)

    # ================================================================ 열기
    def open_for(self, slot: str, label: str, edit: bool = False) -> None:
        """edit=True: 지금 장착한 아이템의 옵션만 고치는 창 (목록 고르기 없이). False: 새 아이템 만들기."""
        c = self.page._cur()
        if c is None:
            return
        self.slot, self.slot_label, self.cid = slot, label, c["id"]
        self.edit_mode = edit
        self.add_mode = False
        self.pob_paste_btn.setVisible(False)  # 이 창엔 '텍스트' 탭이 따로 있음
        for i in range(self.tabs.count()):
            self.tabs.setTabVisible(i, True)
        self.slot_pick.setVisible(False)
        self.slot_pick_lab.setVisible(False)
        self.left.setVisible(not edit)
        self.reset_btn.setVisible(edit)
        self.equip_btn.setText("변경 적용" if edit else "이 슬롯에 장착")
        self.resize(900 if edit else 1240, self.height())
        self.setWindowTitle(f"{'옵션 변경' if edit else '아이템 만들기'} — {label} · {c['name']}")
        self.head.setText(f"{label} 에 넣을 아이템")
        self.res_title.setText(f"<span style='color:#c8a96a; font-weight:bold'>장착 시 변화</span>"
                               f" <span style='color:{DIM}'>· {html.escape(label)} · 지금 장비 대비</span>")
        self.info = None
        self.popup.close_popup()
        self._clear_body()
        self.title.setText("왼쪽에서 유니크 / 베이스 / 텍스트를 골라 시작하세요")
        self.result.setText("")
        self.equip_btn.setEnabled(False)
        self.u_list.clear()
        self.r_list.clear()
        self.b_type.clear()
        self.b_list.clear()
        self.page._ensure_loaded()
        if edit:
            self.status.setText("불러오는 중…")
            self._new({"from": "equipped"})
        else:
            self.status.setText("목록 불러오는 중…")
            self.client.call("item_catalog", {"slot": slot}, self._got_catalog, self._err)
        self.show()
        self.raise_()
        self.activateWindow()

    def open_draft(self, slot: str, label: str, draft: dict) -> None:
        """만들어 둔 아이템(베타 최적화 결과)에서 시작: 옵션 체크 해제·교체 후 장착."""
        c = self.page._cur()
        if c is None:
            return
        self.slot, self.slot_label, self.cid = slot, label, c["id"]
        self.edit_mode = False
        self.add_mode = False
        self.slot_pick.setVisible(False)
        self.slot_pick_lab.setVisible(False)
        self.left.setVisible(False)
        self.reset_btn.setVisible(False)
        self.equip_btn.setText("이 슬롯에 장착")
        self.resize(980, self.height())
        self.setWindowTitle(f"옵션 조정 — {label} · {c['name']}")
        self.res_title.setText(f"<span style='color:#c8a96a; font-weight:bold'>장착 시 변화</span>"
                               f" <span style='color:{DIM}'>· {html.escape(label)} · 지금 장비 대비</span>")
        self.info = None
        self.popup.close_popup()
        self._clear_body()
        self.result.setText("")
        self.status.setText("불러오는 중…")
        # 엔진의 작업 아이템이 그사이 바뀌었을 수 있으니 텍스트로 다시 만든다 (Crafted 접두·접미 그대로 복원됨)
        self._new({"from": "text", "raw": draft.get("raw") or ""})
        self.show()
        self.raise_()
        self.activateWindow()

    def open_add(self, path: str) -> None:
        """＋ 유니크 / ＋ 레어: 부위 없이 만든 뒤, 들어갈 수 있는 부위를 골라 장비에 꽂기."""
        c = self.page._cur()
        if c is None:
            return
        self.slot, self.slot_label, self.cid = "", "", c["id"]
        self.edit_mode = False
        self.add_mode = True
        self.add_path = path
        uni = path == "unique"
        self.pob_paste_btn.setVisible(not uni)
        self.left.setVisible(True)
        self.reset_btn.setVisible(False)
        # 고른 갈래의 탭만 보여줌 (0=유니크, 1=베이스로 만들기, 2=레어 예시, 3=텍스트)
        for i in range(self.tabs.count()):
            self.tabs.setTabVisible(i, i == (0 if uni else 1))
        self.tabs.setCurrentIndex(0 if uni else 1)
        kind = "유니크" if uni else "레어"
        self.equip_btn.setText("장비 목록에 추가")
        self.equip_btn.setToolTip("바로 장착하지 않고 빌드 아이템 목록에만 넣어요 — 장비 칸 드롭다운에서 고르면 그때 장착됩니다")
        self.resize(1240, self.height())
        self.setWindowTitle(f"아이템 추가 ({kind}) — {c['name']}")
        self.head.setText(f"넣을 {kind} 아이템 만들기")
        self.res_title.setText("<span style='color:#c8a96a; font-weight:bold'>이 부위에 끼면</span>"
                               f" <span style='color:{DIM}'>· 미리보기일 뿐 자동 장착은 안 함 · 추가하면 드롭다운에 선택지로 떠요</span>")
        self.info = None
        self.popup.close_popup()
        self._cand_slots = []
        self._clear_body()
        self.title.setText(f"왼쪽에서 {kind}를 골라 시작하세요")
        self.result.setText("")
        self.status.setText("목록 불러오는 중…")
        self.equip_btn.setEnabled(False)
        self.slot_pick.setVisible(False)
        self.slot_pick_lab.setVisible(False)
        self.u_list.clear()
        self.r_list.clear()
        self.b_type.clear()
        self.b_list.clear()
        self.page._ensure_loaded()
        self.client.call("item_catalog", {"slot": ""}, self._got_catalog, self._err)  # 슬롯 무관 전체 목록
        self.show()
        self.raise_()
        self.activateWindow()

    def _after_new_add(self, r: dict) -> None:
        self._show(r, rebuild=True)
        if not isinstance(r, dict) or r.get("error"):
            return
        self.status.setText("넣을 수 있는 부위 찾는 중…")
        self.client.call("draft_slots", {}, self._got_slots, self._err)

    def _got_slots(self, r: dict) -> None:
        from equipment_panel import disp_name, slot_name

        slots = (r or {}).get("slots") or []
        self._cand_slots = slots
        self.slot_pick.blockSignals(True)
        self.slot_pick.clear()
        for s in slots:
            if s.get("current"):
                cur = disp_name({"name": s.get("current"), "title": s.get("title"),
                                 "base": s.get("base"), "rarity": s.get("rarity")})
            else:
                cur = "빈 칸"
            self.slot_pick.addItem(f"{slot_name(s)} · {cur}", s["slot"])
        self.slot_pick.blockSignals(False)
        if not slots:
            self.slot_pick.setVisible(False)
            self.slot_pick_lab.setVisible(False)
            self.status.setText("이 아이템을 넣을 수 있는 부위가 없습니다")
            self.equip_btn.setEnabled(False)
            return
        self.slot_pick_lab.setVisible(True)
        self.slot_pick.setVisible(True)
        self.status.setText("")
        default_i = next((i for i, s in enumerate(slots) if not s.get("current")), 0)  # 빈 칸 우선
        self.slot_pick.setCurrentIndex(default_i)
        self._apply_pick(slots[default_i])

    def _pick_slot(self, i: int) -> None:
        if 0 <= i < len(self._cand_slots):
            self._apply_pick(self._cand_slots[i])

    def _apply_pick(self, s: dict) -> None:
        from equipment_panel import slot_name

        self.slot = s["slot"]
        self.slot_label = slot_name(s)
        self._edit({"slot": s["slot"]}, rebuild=False)  # esDraftSlot 바꿔 '지금 장비 대비' 재계산

    def _got_catalog(self, r: dict) -> None:
        self.catalog = r
        self.status.setText("")
        self._fill_uniques()
        self.r_list.clear()
        for x in r.get("rares") or []:
            it = QListWidgetItem(f"{x['name']}  ·  {_nm(x['base'])}")
            it.setData(Qt.ItemDataRole.UserRole, x["name"])
            self.r_list.addItem(it)
        self.tabs.setTabEnabled(2, bool(r.get("rares")))
        self.b_type.blockSignals(True)
        self.b_type.clear()
        for bt in sorted(r.get("baseTypes") or [], key=lambda bt: _type_ko(bt["type"])):
            self.b_type.addItem(_type_ko(bt["type"]), bt["type"])  # 한글 카테고리 표시, data 는 영문 종류
        self.b_type.blockSignals(False)
        self._fill_bases()

    def _fill_uniques(self) -> None:
        q = self.u_search.live_text().strip().lower()
        self.u_list.clear()
        for x in (self.catalog or {}).get("uniques") or []:
            title = x["name"].split(", ")[0]  # PoB 유니크 DB 이름은 "이름, 베이스"
            label = f"{_nm(title)}  ·  {ko2en.name_ko(x['base']) or x['base']}"
            if q and q not in label.lower():
                continue
            it = QListWidgetItem(label)
            it.setData(Qt.ItemDataRole.UserRole, x["name"])
            it.setForeground(Qt.GlobalColor.white)
            self.u_list.addItem(it)

    def _fill_bases(self) -> None:
        self.b_list.clear()
        t = self.b_type.currentData()
        q = self.b_search.live_text().strip().lower()
        for bt in (self.catalog or {}).get("baseTypes") or []:
            if bt["type"] != t:
                continue
            for b in bt["bases"]:
                label = f"{_nm(b['name'])}   Lv {b.get('level') or 0}"
                if q and q not in label.lower():
                    continue
                it = QListWidgetItem(label)
                it.setData(Qt.ItemDataRole.UserRole, b["name"])
                if b.get("implicit"):
                    it.setToolTip(ko2en.mod_ko(b["implicit"].replace("\n", " / ")))
                self.b_list.addItem(it)

    # ================================================================ 시작
    def _new_base(self) -> None:
        it = self.b_list.currentItem()
        if it is None:
            self.status.setText("베이스를 고르세요")
            return
        self._new({"from": "base", "base": it.data(Qt.ItemDataRole.UserRole),
                   "rarity": self.b_rarity.currentData(), "title": self.b_title.text().strip()})

    def _paste_pob(self) -> None:
        from dialogs import TextInputDialog

        d = TextInputDialog(
            self, "PoB 코드 붙여넣기",
            "PoB 에서 아이템을 Ctrl+C 한 글(또는 게임에서 Ctrl+C 한 글, 한글도 됨)을 붙여넣고 확인을 누르세요.\n"
            "옵션이 그대로 들어간 아이템이 만들어지고, 넣을 부위를 고른 뒤 '장비 목록에 추가' 하면 돼요.",
            "Item Class: Quarterstaves\nRarity: Rare\n…")
        if d.exec() != d.DialogCode.Accepted:
            return
        self._start_text(d.text())

    def _new_text(self) -> None:
        self._start_text(self.t_edit.toPlainText().strip())

    def _start_text(self, text: str) -> None:
        if not text:
            return
        if HANGUL.search(text):
            res = ko2en.translate_item(text)
            text = res.text
            if res.untranslated:
                self.status.setText(f"영문으로 못 바꾼 줄 {len(res.untranslated)}개는 빠집니다")
        self._new({"from": "text", "raw": text})

    def _new(self, spec: dict) -> None:
        spec = dict(spec, slot=self.slot)
        self.row_state.clear()
        self.row_lines.clear()
        self.status.setText("만드는 중…")
        self.page._ensure_loaded()
        cb = self._after_new_add if self.add_mode else (lambda r: self._show(r, rebuild=True))
        self.client.call("draft_new", {"spec": spec}, cb, self._err)

    def _err(self, m: str) -> None:
        self.status.setText("")
        self.popup.show_msg("실패했어요", html.escape(str(m)), "error")

    # ================================================================ 편집
    def _edit(self, spec: dict, rebuild: bool) -> None:
        self.client.call("draft_edit", {"spec": spec}, lambda r: self._show(r, rebuild=rebuild), self._err)

    def _queue_range(self, key: tuple, value: float) -> None:
        self._pending_edit = {"range": {"kind": key[0], "idx": key[1], "value": value}}
        self._range_timer.start()

    def _flush_edit(self) -> None:
        if self._pending_edit:
            spec, self._pending_edit = self._pending_edit, None
            self._edit(spec, rebuild=False)

    def _clear_body(self) -> None:
        while self.body_l.count():
            it = self.body_l.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                self._clear_layout(it.layout())
        self.range_labels = {}

    def _clear_layout(self, lay) -> None:
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                self._clear_layout(it.layout())

    def _show(self, r: dict, rebuild: bool) -> None:
        if not isinstance(r, dict) or r.get("error"):
            self._err((r or {}).get("error", "?"))
            return
        prev = self.info or {}
        if not rebuild and (r.get("crafted") and prev.get("prefixGroups")):
            r.setdefault("prefixGroups", prev.get("prefixGroups"))
            r.setdefault("suffixGroups", prev.get("suffixGroups"))
        if r.get("prefixGroups") is None and prev.get("prefixGroups") and r.get("base") == prev.get("base"):
            r["prefixGroups"], r["suffixGroups"] = prev.get("prefixGroups"), prev.get("suffixGroups")
        self.info = r
        self.status.setText("")
        col = RARITY_COL.get(r.get("rarity"), "#ddd5c6")
        name = r.get("title") or r.get("name") or ""
        self.title.setText(
            f"<b style='color:{col}; font-size:13pt'>{html.escape(_nm(name) if r.get('rarity') == 'UNIQUE' else name)}</b>"
            f"<br><span style='color:{DIM}'>{RARITY_KO.get(r.get('rarity'), '')} · {html.escape(_nm(r.get('base') or ''))}</span>"
            + self._extra_tags(r))
        if rebuild:
            self._build_body(r)
        else:
            for ln in r.get("lines") or []:
                lab = self.range_labels.get((ln["kind"], ln["idx"]))
                if lab is not None:
                    lab.setText(self._line_text(ln))
            if hasattr(self, "raw_edit"):
                self.raw_edit.setPlainText(r.get("raw") or "")
            if r.get("crafted"):
                self._fill_crafted_lines(r)
        self._render_result(r)

    @staticmethod
    def _extra_tags(r: dict) -> str:
        from beta_panel import CAT_KO, INFL_KO

        out = []
        for x in r.get("influences") or []:
            out.append(f"<span style='color:#b7a3ff'>[{INFL_KO.get(x, x)}]</span>")
        if r.get("catalyst"):
            out.append(f"<span style='color:#6fd0c4'>[{CAT_KO.get(r['catalyst'], r['catalyst'])} 퀄리티 +{r.get('catalystQuality') or 0}%]</span>")
        return (" &nbsp;" + " ".join(out)) if out else ""

    def _sorted_lines(self, lines: list[dict]) -> list[dict]:
        """고정 → 접두 → 접미 순 (같은 묶음 안에서는 원래 순서). 하이브리드 옵션(여러 줄)은 붙여서 ┌ └ 표시."""
        import affix

        rows = affix.ordered(lines, getattr(self, "slot", None))
        ann = getattr(self, "_ann", {})
        for i, (ln, gid, a) in enumerate(rows):
            mark = ""
            if gid:
                first = i == 0 or rows[i - 1][1] != gid
                last = i == len(rows) - 1 or rows[i + 1][1] != gid
                if not (first and last):
                    mark = "┌" if first else "└" if last else "│"
                if not last:
                    a = ""  # 접두/접미 표시는 묶음 마지막 줄에 한 번
            ann[(ln["kind"], ln["idx"])] = (mark, a)
        self._ann = ann
        return [r[0] for r in rows]

    def _line_text(self, ln: dict) -> str:
        from affix import html_badge

        ko = ko2en.passive_ko(ln["line"])
        tag = KIND_KO.get(ln["kind"], "")
        if ln.get("crafted"):
            tag = "제작"
        mark, a = getattr(self, "_ann", {}).get((ln["kind"], ln["idx"]), ("", ""))
        lead = f"<span style='color:#6b5d48'>{mark}</span> " if mark else ""
        en = f"<br><span style='color:#5f574b; font-size:9pt'>{html.escape(ln['line'])}</span>" if ko != ln["line"] else ""
        return (lead + f"<span style='color:{'#b8a8ff' if ln['kind'] != 'explicit' else '#9fb5ff'}'>{html.escape(ko)}</span>"
                + (f" <span style='color:{DIM}; font-size:9pt'>({tag})</span>" if tag else "")
                + (f" &nbsp;{html_badge(a)}" if a else "") + en)

    def _build_body(self, r: dict) -> None:
        self._clear_body()
        top = QHBoxLayout()
        if r.get("variants"):
            top.addWidget(QLabel("버전"))
            vc = QComboBox()
            for i, v in enumerate(r["variants"], start=1):
                vc.addItem(v, i)
            vc.setCurrentIndex(max(0, int(r.get("variant") or 1) - 1))
            vc.activated.connect(lambda i, vc=vc: self._edit({"variant": vc.itemData(i)}, rebuild=True))
            top.addWidget(vc)
        if r.get("quality") is not None:
            top.addWidget(QLabel("퀄리티"))
            q = QSpinBox()
            q.setRange(0, 30)
            q.setValue(int(r.get("quality") or 0))
            q.setSuffix(" %")
            q.editingFinished.connect(lambda q=q: self._edit({"quality": q.value()}, rebuild=False))
            top.addWidget(q)
        top.addStretch(1)
        has_range = any(ln.get("hasRange") and ln.get("active") and not (r.get("crafted") and ln["kind"] == "explicit")
                        for ln in r.get("lines") or [])
        if has_range:
            top.addWidget(QLabel("모든 유동 수치"))
            for txt, v in (("최소", 0.0), ("중간", 0.5), ("최대", 1.0)):
                b = QPushButton(txt)
                b.setStyleSheet("QPushButton { padding: 3px 10px; }")
                b.clicked.connect(lambda _=False, v=v: self._edit({"allRange": v}, rebuild=True))
                top.addWidget(b)
        self.body_l.addLayout(top)

        # 옵션 줄 (유니크·레어 텍스트: 유동 수치 슬라이더 / 제작 아이템: implicit 만, 나머지는 접두·접미 칸에서)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        row = 0
        for ln in self._sorted_lines(r.get("lines") or []):
            if not ln.get("active"):
                continue
            if r.get("crafted") and ln["kind"] == "explicit" and (ln.get("prefix") or ln.get("suffix")):
                continue
            lab = QLabel(self._line_text(ln))
            lab.setTextFormat(Qt.TextFormat.RichText)
            lab.setWordWrap(True)
            self.range_labels[(ln["kind"], ln["idx"])] = lab
            if self._mod_mode(r) and ln["kind"] == "explicit":
                # 일반 아이템: 옵션 목록(검색)에서 다른 옵션으로 바꾸기 + 티어 + 수치
                cell = QVBoxLayout()
                cell.setSpacing(3)
                cell.addWidget(lab)
                cell.addLayout(self._mod_row(r, ln))
                grid.addLayout(cell, row, 0, 1, 2)
            else:
                grid.addWidget(lab, row, 0)
            if self._mod_mode(r) and ln["kind"] == "explicit":
                pass
            elif ln.get("hasRange"):
                sl = QSlider(Qt.Orientation.Horizontal)
                sl.setRange(0, 100)
                sl.setValue(int(round((ln.get("range") if ln.get("range") is not None else 0.5) * 100)))
                sl.setFixedWidth(200)
                sl.setToolTip("유동 수치 (최소 ↔ 최대)")
                sl.valueChanged.connect(lambda v, k=(ln["kind"], ln["idx"]): self._queue_range(k, v / 100))
                grid.addWidget(sl, row, 1)
            else:
                nums = self._number_boxes(ln)
                if nums is not None:
                    grid.addLayout(nums, row, 1)
            x = QPushButton("✕")
            x.setFixedSize(30, 28)
            x.setStyleSheet("QPushButton { padding: 0; font-size: 10pt; color: #c9a08a; } QPushButton:hover { color: #ff9a80; }")
            x.setToolTip("이 옵션 줄 삭제")
            x.clicked.connect(lambda _=False, ln=ln: (self.row_state.clear(), self.row_lines.clear(), self._edit(
                {"line": {"kind": ln["kind"], "idx": ln["idx"], "text": ""}}, rebuild=True)))
            grid.addWidget(x, row, 2)
            row += 1
        grid.setColumnStretch(0, 1)
        self.body_l.addLayout(grid)

        if self._mod_mode(r):
            addm = QHBoxLayout()
            al = QLabel("옵션 추가")
            al.setStyleSheet("color: #c8a96a;")
            addm.addWidget(al)
            cb = self._search_combo(self._mod_entries(r), "옵션 검색 (예: 생명력, 저항, 공격 속도) — 비우면 전체 목록")
            cb.setCurrentIndex(-1)
            addm.addWidget(cb, 1)

            def pick_add(i, cb=cb):
                g = cb.itemData(i)
                if not g:
                    return
                top = g["tiers"][-1]
                self.row_state[("explicit", self._n_explicit(r) + 1)] = (g["key"], top["modId"], 0.5)
                self._edit({"setMod": {"kind": "explicit", "modId": top["modId"], "range": 0.5}}, rebuild=True)

            self._bind_search(cb, pick_add)
            self.body_l.addLayout(addm)

        # 옵션 줄 추가 (한글/영문)
        add = QHBoxLayout()
        self.add_kind = QComboBox()
        for k, v in (("explicit", "일반 옵션"), ("implicit", "implicit"), ("enchant", "인챈트"), ("crafted", "제작 옵션")):
            self.add_kind.addItem(v, k)
        add.addWidget(self.add_kind)
        self.add_text = QLineEdit()
        self.add_text.setPlaceholderText("목록에 없는 옵션은 직접 입력 (예: 최대 생명력 +80 · 영문도 가능) → Enter")
        self.add_text.returnPressed.connect(self._add_line)
        add.addWidget(self.add_text, 1)
        self.body_l.addLayout(add)

        if r.get("crafted"):
            self._build_affixes(r)
            self._build_specials(r)

        # PoB 텍스트 직접 편집
        raw_box = QFrame()
        rv = QVBoxLayout(raw_box)
        rv.setContentsMargins(0, 6, 0, 0)
        rl = QHBoxLayout()
        t = QLabel("PoB 아이템 텍스트 (직접 고쳐서 적용 가능 — 옵션 줄 추가/삭제 등)")
        t.setStyleSheet(f"color: {DIM};")
        rl.addWidget(t, 1)
        ap = QPushButton("텍스트 적용")
        ap.clicked.connect(lambda: self._edit({"raw": self.raw_edit.toPlainText()}, rebuild=True))
        rl.addWidget(ap)
        rv.addLayout(rl)
        self.raw_edit = QPlainTextEdit(r.get("raw") or "")
        self.raw_edit.setFixedHeight(160)
        self.raw_edit.setStyleSheet("font-family: Consolas, 'Malgun Gothic'; font-size: 9.5pt;")
        rv.addWidget(self.raw_edit)
        self.body_l.addWidget(raw_box)
        self.body_l.addStretch(1)

    # ---------------- 일반 아이템: 줄마다 옵션 목록에서 고르기
    def _mod_mode(self, r: dict) -> bool:
        return (not r.get("crafted") and r.get("rarity") not in ("UNIQUE", "RELIC")
                and bool(r.get("prefixGroups") or r.get("suffixGroups")))

    @staticmethod
    def _n_explicit(r: dict) -> int:
        return sum(1 for ln in r.get("lines") or [] if ln["kind"] == "explicit")

    def _mod_entries(self, r: dict) -> list:
        out = []
        for key, name in (("prefixGroups", "접두"), ("suffixGroups", "접미")):
            for gi, g in enumerate(r.get(key) or []):
                g = dict(g, key=f"{key}:{gi}")
                out.append((f"[{name}] {ko2en.label_ko(g['label'])}", g))
        return out

    def _search_combo(self, entries: list, placeholder: str, current: str | None = None) -> QComboBox:
        from PySide6.QtWidgets import QCompleter

        cb = QComboBox()
        cb.setEditable(True)
        cb.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        cb.setMaxVisibleItems(18)
        if current is not None:
            cb.addItem(current, None)
        for label, data in entries:
            cb.addItem(label, data)
            cb.setItemData(cb.count() - 1, data["label"], Qt.ItemDataRole.ToolTipRole)
        cb.lineEdit().setPlaceholderText(placeholder)
        comp = QCompleter(cb.model(), cb)
        comp.setFilterMode(Qt.MatchFlag.MatchContains)  # 검색어가 들어간 옵션만
        comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        comp.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        comp.setMaxVisibleItems(18)
        cb.setCompleter(comp)
        cb.setMinimumWidth(300)
        return cb

    def _bind_search(self, cb: QComboBox, handler, preview=None) -> None:
        # 검색 결과를 클릭하면 Qt 가 cb.activated 와 completer.activated 를 둘 다 보냄 → 한 번만 처리
        # (두 번 처리하면 '옵션 추가'에서 같은 옵션이 두 줄 붙고, 두 번째 줄엔 티어표가 안 뜸)
        last = {"i": None, "t": 0.0}

        def once(i):
            now = time.monotonic()
            if last["i"] == i and now - last["t"] < 0.4:
                return
            last["i"], last["t"] = i, now
            handler(i)

        def from_text(text):
            i = cb.findText(text)
            if i >= 0:
                cb.setCurrentIndex(i)
                once(i)

        def from_edit(text):
            # 한글 입력 중(마지막 글자 조합 중)에 결과를 클릭하면 첫 클릭이 글자 확정에 쓰여 activated 가 안 올 수 있음
            # → 사용자가 입력하던 칸의 글자가 목록 항목과 똑같아지면 그 항목을 고른 것으로 처리
            if not cb.lineEdit().hasFocus():
                return
            i = cb.findText(text)
            if i >= 0 and cb.itemData(i) is not None:
                once(i)

        cb.activated.connect(once)
        cb.completer().activated[str].connect(from_text)
        cb.lineEdit().textChanged.connect(from_edit)

        if preview is not None:
            # 검색어를 치고 잠깐 멈추면 첫 번째 결과를 자동으로 골라 오른쪽에 티어표를 띄움
            timer = QTimer(cb, singleShot=True, interval=250)

            def auto_first():
                comp = cb.completer()
                if not cb.lineEdit().hasFocus() or comp.completionCount() == 0:
                    return
                i = cb.findText(comp.completionModel().index(0, 0).data())
                if i >= 0 and cb.itemData(i) is not None and not (last["i"] == i and time.monotonic() - last["t"] < 0.4):
                    last["i"], last["t"] = i, time.monotonic()
                    preview(i)

            timer.timeout.connect(auto_first)
            cb.lineEdit().textEdited.connect(lambda _t: timer.start())

    def _mod_row(self, r: dict, ln: dict) -> QHBoxLayout:
        key = (ln["kind"], ln["idx"])
        entries = self._mod_entries(r)
        h = QHBoxLayout()
        h.setSpacing(6)
        cb = self._search_combo(entries, "옵션 검색 — 비우면 전체", current="(지금 옵션 그대로)")
        h.addWidget(cb, 1)
        tc = QComboBox()
        tc.setMinimumWidth(220)
        sl = QSlider(Qt.Orientation.Horizontal)
        sl.setRange(0, 100)
        sl.setFixedWidth(130)
        nums = self._number_boxes(ln)
        nums_w = QWidget()
        if nums is not None:
            nums_w.setLayout(nums)
        h.addWidget(tc)
        h.addWidget(sl)
        h.addWidget(nums_w)
        state = self.row_state.get(key)
        groups = {e[1]["key"]: e[1] for e in entries}

        def show_mode(chosen: bool):
            tc.setVisible(chosen)
            sl.setVisible(chosen)
            nums_w.setVisible(not chosen)

        def fill_tiers(g, keep=None):
            tc.blockSignals(True)
            tc.clear()
            n = len(g["tiers"])
            for ti in range(n - 1, -1, -1):
                t = g["tiers"][ti]
                tc.addItem(f"T{n - ti} · Lv{t['level']} · {ko2en.mod_ko(t['text'])}", t["modId"])
                tc.setItemData(tc.count() - 1, t["text"], Qt.ItemDataRole.ToolTipRole)
            tc.setCurrentIndex(next((k for k in range(tc.count()) if tc.itemData(k) == keep), 0))
            tc.blockSignals(False)

        def send(g):
            mod = tc.currentData()
            rng = sl.value() / 100
            old_n = (g.get("_lines") or 1)
            t = next(x for x in g["tiers"] if x["modId"] == mod)
            new_n = t["text"].count(" / ") + 1
            cur_n = self.row_lines.get(key, 1)
            self.row_state[key] = (g["key"], mod, rng)
            self.row_lines[key] = new_n
            # 줄 수가 바뀌는 옵션(하이브리드)이면 화면을 다시 구성, 아니면 그 자리에서 값만
            self._edit({"setMod": {"kind": ln["kind"], "idx": ln["idx"], "modId": mod, "range": rng}},
                       rebuild=(new_n != cur_n or new_n > 1))

        def on_pick(i):
            g = cb.itemData(i)
            if not g:
                return
            fill_tiers(g)
            if sl.value() == 0 and not self.row_state.get(key):
                sl.setValue(50)
            show_mode(True)
            send(g)

        def on_preview(i):
            g = cb.itemData(i)
            if not g:
                return
            hybrid = " / " in g["tiers"][-1]["text"] or self.row_lines.get(key, 1) > 1
            if not hybrid:
                on_pick(i)  # 한 줄 옵션: 바로 반영 (입력칸은 그대로 남음)
                return
            # 여러 줄 옵션은 반영하면 화면을 다시 그려 입력 중인 글자가 사라짐 → 티어표만 띄우고, 티어를 고르면 반영
            fill_tiers(g)
            if sl.value() == 0:
                sl.blockSignals(True)
                sl.setValue(50)
                sl.blockSignals(False)
            show_mode(True)
            self.row_state[key] = (g["key"], tc.currentData(), sl.value() / 100)

        self._bind_search(cb, on_pick, preview=on_preview)
        tc.activated.connect(lambda _i: send(groups[self.row_state[key][0]]) if self.row_state.get(key) else None)
        sl.valueChanged.connect(lambda _v: self._affix_timer(
            lambda: send(groups[self.row_state[key][0]]) if self.row_state.get(key) else None))
        if state and state[0] in groups:
            g = groups[state[0]]
            cb.setCurrentIndex(next((k for k in range(cb.count()) if (cb.itemData(k) or {}).get("key") == g["key"]), 0))
            fill_tiers(g, state[1])
            sl.blockSignals(True)
            sl.setValue(int(round(state[2] * 100)))
            sl.blockSignals(False)
            show_mode(True)
        else:
            cb.setCurrentIndex(0)
            show_mode(False)
        return h

    # ---------------- 범위 없는 옵션: 숫자 칸으로 직접 수정
    _NUM = re.compile(r"(\d+(?:\.\d+)?)")

    def _number_boxes(self, ln: dict):
        parts = self._NUM.split(ln["line"])
        if len(parts) < 3:
            return None
        h = QHBoxLayout()
        h.setSpacing(4)
        boxes = []
        for i in range(1, len(parts), 2):
            e = QLineEdit(parts[i])
            e.setFixedWidth(max(46, 12 * len(parts[i]) + 22))
            e.setAlignment(Qt.AlignmentFlag.AlignCenter)
            e.setToolTip("수치 직접 입력 → Enter")
            boxes.append((i, e))
            h.addWidget(e)

        def send():
            new = list(parts)
            for i, e in boxes:
                v = e.text().strip()
                if not re.fullmatch(r"\d+(?:\.\d+)?", v):
                    return
                new[i] = v
            text = "".join(new)
            if text != ln["line"]:
                ln["line"] = text
                parts[:] = self._NUM.split(text)
                self._edit({"line": {"kind": ln["kind"], "idx": ln["idx"], "text": text}}, rebuild=False)

        for _, e in boxes:
            e.editingFinished.connect(send)
        h.addStretch(1)
        return h

    def _add_line(self) -> None:
        text = self.add_text.text().strip()
        if not text:
            return
        if HANGUL.search(text):
            en = ko2en.translate_mod(re.sub(r"\s+", " ", text))
            if not en:
                self.status.setText("영문으로 바꾸지 못한 문장입니다 — 게임 표기 그대로 입력하거나 영문으로 입력해 주세요")
                return
            text = en
        kind = self.add_kind.currentData()
        spec = {"addLine": {"kind": "explicit" if kind == "crafted" else kind, "text": text, "crafted": kind == "crafted"}}
        self.add_text.clear()
        self._edit(spec, rebuild=True)

    # ---------------- 접두 / 접미
    def _build_affixes(self, r: dict) -> None:
        box = QFrame()
        bv = QVBoxLayout(box)
        bv.setContentsMargins(0, 4, 0, 0)
        bv.setSpacing(6)
        head = QLabel("옵션 (PoB 와 같은 접두 · 접미 목록 — 옵션 → 티어 → 수치)")
        head.setObjectName("ConfigSub")
        bv.addWidget(head)
        self.affix_rows = []
        for table, groups_key, limit_key, name in (("prefixes", "prefixGroups", "prefixLimit", "접두"),
                                                   ("suffixes", "suffixGroups", "suffixLimit", "접미")):
            groups = r.get(groups_key) or []
            for i in range(int(r.get(limit_key) or 0)):
                cur = ((r.get(table) or [])[i] if i < len(r.get(table) or []) else {}) or {}
                self.affix_rows.append(self._affix_row(bv, table, i + 1, name, groups, cur))
        self.crafted_lines = QLabel()
        self.crafted_lines.setTextFormat(Qt.TextFormat.RichText)
        self.crafted_lines.setWordWrap(True)
        bv.addWidget(self.crafted_lines)
        self.body_l.addWidget(box)
        self._fill_crafted_lines(r)
        self._update_used()

    # ---------------- 특수 모드 (에센스 / 훼손 / 타락) — PoB '모드 추가' 팝업과 같은 소스
    def _build_specials(self, r: dict) -> None:
        box = QFrame()
        bv = QVBoxLayout(box)
        bv.setContentsMargins(0, 8, 0, 0)
        bv.setSpacing(4)
        head = QLabel("특수 모드 추가  ·  게임의 특수 출처로만 붙는 옵션 (일반 접두·접미 칸과 별개로 한 줄씩 더 붙여요)")
        head.setObjectName("ConfigSub")
        bv.addWidget(head)
        row = QHBoxLayout()
        row.setSpacing(8)
        sl = QLabel("출처")
        sl.setStyleSheet(f"color: {DIM};")
        row.addWidget(sl)
        self.sp_source = QComboBox()
        self.sp_source.setMinimumWidth(110)
        self.sp_source.addItem("불러오는 중…", None)
        self.sp_source.setEnabled(False)
        self.sp_source.activated.connect(lambda _i: self._fill_special_mods())
        row.addWidget(self.sp_source)
        self.sp_mod = self._search_combo([], "옵션을 고르면 바로 추가 — 검색 가능 (예: 저항, 생명력)")
        self.sp_mod.setCurrentIndex(-1)
        self._bind_search(self.sp_mod, self._add_special)
        row.addWidget(self.sp_mod, 1)
        bv.addLayout(row)
        self.body_l.addWidget(box)
        self.client.call("draft_specials", {}, self._got_specials, lambda m: self.sp_source.setItemText(0, "불러오기 실패"))

    def _got_specials(self, r: dict) -> None:
        self._specials = {k: (r.get(k) or []) for k in SOURCE_KO}
        if not hasattr(self, "sp_source") or self.sp_source is None:
            return
        self.sp_source.blockSignals(True)
        self.sp_source.clear()
        for src, ko in SOURCE_KO.items():
            n = len(self._specials.get(src) or [])
            if n:
                self.sp_source.addItem(f"{ko} ({n})", src)
                self.sp_source.setItemData(self.sp_source.count() - 1, QColor(SOURCE_COL[src]), Qt.ItemDataRole.ForegroundRole)
        if self.sp_source.count() == 0:
            self.sp_source.addItem("이 베이스엔 특수 모드 없음", None)
            self.sp_source.setEnabled(False)
        else:
            self.sp_source.setEnabled(True)
        self.sp_source.blockSignals(False)
        self._fill_special_mods()

    def _fill_special_mods(self) -> None:
        src = self.sp_source.currentData()
        mods = (getattr(self, "_specials", {}) or {}).get(src) or []
        self.sp_mod.blockSignals(True)
        self.sp_mod.clear()
        for m in mods:
            lines = m.get("lines") or []
            label = " / ".join(ko2en.mod_ko(ln) for ln in lines)
            if m.get("note"):  # 에센스 이름 등
                label = f"{_nm(m['note'])} · {label}"
            self.sp_mod.addItem(label, m.get("key"))
            self.sp_mod.setItemData(self.sp_mod.count() - 1, " / ".join(lines), Qt.ItemDataRole.ToolTipRole)
        self.sp_mod.setCurrentIndex(-1)
        self.sp_mod.lineEdit().clear()
        self.sp_mod.blockSignals(False)

    def _add_special(self, i: int) -> None:
        key = self.sp_mod.itemData(i)
        src = self.sp_source.currentData()
        if not key or not src:
            return
        self.sp_mod.setCurrentIndex(-1)
        self.sp_mod.lineEdit().clear()
        self._edit({"special": {"source": src, "key": key}}, rebuild=True)

    def _affix_row(self, lay, table, index, name, groups, cur):
        h = QHBoxLayout()
        from PySide6.QtWidgets import QCheckBox

        chk = QCheckBox()
        chk.setToolTip("체크 해제 = 이 옵션 빼고 계산 (다시 체크하면 되돌림)")
        h.addWidget(chk)
        lab = QLabel(f"{name} {index}")
        lab.setFixedWidth(52)
        lab.setStyleSheet("color: #c8a96a;")
        h.addWidget(lab)
        gc = QComboBox()
        gc.addItem("(없음)", -1)
        sel_g, sel_t = -1, -1
        for gi, g in enumerate(groups):
            gc.addItem(ko2en.label_ko(g["label"]), gi)
            gc.setItemData(gc.count() - 1, g["label"], Qt.ItemDataRole.ToolTipRole)
            for ti, t in enumerate(g["tiers"]):
                if t["modId"] == cur.get("modId"):
                    sel_g, sel_t = gi, ti
        gc.setCurrentIndex(sel_g + 1)
        gc.setMinimumWidth(320)
        tc = QComboBox()
        tc.setMinimumWidth(230)
        sl = QSlider(Qt.Orientation.Horizontal)
        sl.setRange(0, 100)
        sl.setFixedWidth(130)
        sl.setValue(int(round((cur.get("range") if cur.get("range") is not None else 0.5) * 100)))
        rowd = {"table": table, "index": index, "groups": groups, "gc": gc, "tc": tc, "sl": sl}

        def fill_tiers(g_idx, keep=None):
            tc.blockSignals(True)
            tc.clear()
            if g_idx >= 0:
                tiers = groups[g_idx]["tiers"]
                n = len(tiers)
                for ti in range(n - 1, -1, -1):  # T1(최상) 먼저
                    t = tiers[ti]
                    tc.addItem(f"T{n - ti} · Lv{t['level']} · {ko2en.mod_ko(t['text'])}", t["modId"])
                    tc.setItemData(tc.count() - 1, t["text"], Qt.ItemDataRole.ToolTipRole)
                idx = next((k for k in range(tc.count()) if tc.itemData(k) == keep), 0)
                tc.setCurrentIndex(idx)
            tc.blockSignals(False)
            tc.setEnabled(g_idx >= 0)
            sl.setEnabled(g_idx >= 0)

        fill_tiers(sel_g, cur.get("modId"))

        def send():
            g_idx = gc.currentData()
            mod = tc.currentData() if g_idx is not None and g_idx >= 0 else "None"
            self._edit({"affix": {"table": table, "index": index, "modId": mod or "None", "range": sl.value() / 100}},
                       rebuild=False)
            self._update_used()

        chk.setChecked(sel_g >= 0)
        chk.setEnabled(sel_g >= 0)
        saved = {}

        def on_check(on):
            if not on:
                saved["g"], saved["t"] = gc.currentIndex(), tc.currentData()
                gc.setCurrentIndex(0)
                fill_tiers(-1)
                send()
            elif saved.get("g"):
                gc.setCurrentIndex(saved["g"])
                fill_tiers(gc.currentData(), saved.get("t"))
                send()

        def on_group(_i):
            fill_tiers(gc.currentData())
            chk.blockSignals(True)
            chk.setChecked(gc.currentData() is not None and gc.currentData() >= 0)
            chk.setEnabled(gc.currentData() is not None and gc.currentData() >= 0)
            chk.blockSignals(False)
            send()

        chk.toggled.connect(on_check)
        gc.activated.connect(on_group)
        tc.activated.connect(lambda _i: send())
        sl.valueChanged.connect(lambda _v: self._affix_timer(send))
        h.addWidget(gc, 1)
        h.addWidget(tc)
        h.addWidget(sl)
        lay.addLayout(h)
        return rowd

    def _affix_timer(self, fn) -> None:
        """슬라이더를 끄는 동안 너무 자주 계산하지 않게: 마지막 값만 0.16초 뒤에."""
        if not hasattr(self, "_atimer"):
            self._atimer = QTimer(self, singleShot=True, interval=160)
            self._atimer.timeout.connect(lambda: self._afn and self._afn())
        self._afn = fn
        self._atimer.start()

    def _update_used(self) -> None:
        """다른 칸에서 이미 고른 옵션 묶음(같은 group)은 고를 수 없게 (PoB 와 동일)."""
        rows = getattr(self, "affix_rows", [])
        for rd in rows:
            used = set()
            for other in rows:
                if other is rd:
                    continue
                gi = other["gc"].currentData()
                if gi is not None and gi >= 0:
                    used.add(other["groups"][gi].get("group"))
            model = rd["gc"].model()
            for k in range(1, rd["gc"].count()):
                g = rd["groups"][rd["gc"].itemData(k)]
                item = model.item(k)
                if item is not None:
                    item.setEnabled(not (g.get("group") and g.get("group") in used))

    def _fill_crafted_lines(self, r: dict) -> None:
        if not hasattr(self, "crafted_lines"):
            return
        try:
            lines = self._sorted_lines([ln for ln in r.get("lines") or [] if ln["kind"] == "explicit" and ln.get("active")])
            self.crafted_lines.setText("<br>".join(self._line_text(ln) for ln in lines) or
                                       f"<span style='color:{DIM}'>고른 옵션이 없습니다</span>")
        except RuntimeError:
            pass

    # ================================================================ 결과 / 장착
    def _render_result(self, r: dict) -> None:
        if self.add_mode and not self.slot:
            self.result.setText(f"<span style='color:{DIM}'>넣을 부위를 찾는 중…</span>")
            self.equip_btn.setEnabled(False)
            return
        if r.get("valid") is None:
            self.result.setText(f"<span style='color:#e0644c'>이 아이템은 {html.escape(self.slot_label)} 에 넣을 수 없습니다.</span>")
            self.equip_btn.setEnabled(False)
            return
        from equipment_panel import disp_name

        replacing = ""
        eq = (self.page.equip.data or {}).get("slots") or []
        for s in eq + [{"slot": f["slot"], "item": f.get("item")} for f in (self.page.equip.flasks or {}).get("flasks") or []]:
            if s["slot"] == self.slot and s.get("item"):
                replacing = disp_name(s["item"])  # 지금 그 자리 아이템 (한글 이름)
        fake = {"base_stats": r.get("base_stats") or {},
                "slots": [{"slot": self.slot, "label": self.slot_label, "stats": r.get("stats") or {}, "replacing": replacing}]}
        self.result.setText(Overlay._pob_html(fake))
        self.equip_btn.setEnabled(True)

    def _item_disp(self) -> str:
        """지금 만든 아이템의 한글 표시 이름 (팝업 안내용)."""
        from equipment_panel import disp_name

        r = self.info or {}
        return disp_name({"name": r.get("name"), "title": r.get("title"), "base": r.get("base"),
                          "rarity": r.get("rarity")})

    def _equip(self) -> None:
        if not self.info:
            return
        c = self.page._cur()
        if c is None or c["id"] != self.cid:
            self.popup.show_msg("캐릭터가 바뀌었어요", "이 창을 닫고 다시 열어 주세요.", "warn")
            return
        self.equip_btn.setEnabled(False)
        self.status.setText("추가 중…" if self.add_mode else "장착 중…")
        cid = self.cid

        def ok(res):
            if self.add_mode:
                msg = "아이템 목록에 추가"
            elif self.edit_mode:
                msg = f"{self.slot_label} 옵션 변경 적용"
            else:
                msg = f"{self.slot_label} 에 새 아이템 장착"
            self.page._apply_result(cid, res, msg)
            self.page.equip.refresh(full=True)
            tw = self.page._tree_win
            if tw is not None and tw.isVisible() and tw.cid == cid and self.slot.startswith("Jewel"):
                tw.bind(c)
            self.status.setText("")
            name = html.escape(self._item_disp())
            if self.add_mode:
                self.popup.show_msg("장비 목록에 추가했어요",
                                    f"<b>{name}</b><br><br>장비 칸 드롭다운에서 고르면 그때 장착돼요."
                                    f"<br><span style='color:{DIM}'>(자동으로 장착하지는 않아요)</span>")
            elif self.edit_mode:
                self.popup.show_msg("옵션 변경을 적용했어요",
                                    f"<b>{html.escape(self.slot_label)}</b> · {name}<br><br>빌드에 저장됐어요.")
            else:
                self.popup.show_msg(f"{self.slot_label} 에 장착했어요",
                                    f"<b>{name}</b><br><br>빌드에 저장됐어요."
                                    f"<br><span style='color:{DIM}'>장비 칸 드롭다운에서 예전 아이템으로 되돌릴 수 있어요.</span>")
            self.equip_btn.setEnabled(True)

        def fail(m):
            self.equip_btn.setEnabled(True)
            self._err(m)

        if self.add_mode:
            self.client.call("draft_add", {}, ok, fail)
        else:
            self.client.call("draft_replace" if self.edit_mode else "draft_equip", {"slot": self.slot}, ok, fail)
