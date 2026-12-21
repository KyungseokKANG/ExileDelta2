"""캐릭터 화면의 '영구 능력치' 탭: 캠페인 퀘스트로 영구히 받는 보상(PoB Configuration 의 Quest Rewards).

PoB 와 같은 설정 키를 쓰므로 PoB 코드로 내보내도 그대로 따라간다. 계정에서 가져온 캐릭터는 PoB 가
캐릭터 정보(quest_stats)를 보고 받은 보상을 자동으로 채워 준다.
"""
from __future__ import annotations

import html
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout)

import ko2en

DIM, GOLD = "#968b7a", "#e8b65a"

# PoB 문장이 게임 문장과 대소문자만 다른 경우 (예: 'Area Of Effect', 'Experience Gain')
_NORM = (("Maximum Mana", "maximum Mana"), ("Charges Gained", "Charges gained"), ("Area Of Effect", "Area of Effect"),
         ("Experience Gain", "Experience gain"))

_NUM = re.compile(r"\d+(?:\.\d+)?")


def act_ko(desc: str) -> str:
    m = re.match(r"Act (\d+)$", desc or "")
    if m:
        return f"{m.group(1)}막"
    m = re.match(r"Interlude (\d+)$", desc or "")
    if m:
        return f"막간 {m.group(1)}"
    return {"Epilog": "에필로그", "Epilogue": "에필로그", "Other": "기타"}.get(desc, desc)


def lines_of(text: str) -> list[str]:
    return [x.strip() for x in str(text or "").split("\n") if x.strip()]


def line_ko(line: str) -> str:
    norm = line
    for a, b in _NORM:
        norm = norm.replace(a, b)
    for cand in (line, norm):
        ko = ko2en.passive_ko(cand)
        if ko != cand:
            return ko
    return line


def text_ko(text: str) -> str:
    return " / ".join(line_ko(x) for x in lines_of(text))


def totals(quests: list[dict]) -> list[str]:
    """지금 받는 보상 줄을 같은 종류끼리 더해서 한글로."""
    order: list[str] = []
    sums: dict[str, float] = {}
    for q in quests:
        if q.get("type") == "check":
            src = q.get("stat") if q.get("value") else ""
        else:
            src = q.get("value") if q.get("value") not in (None, "None") else ""
        for ln in lines_of(src):
            nums = _NUM.findall(ln)
            if len(nums) != 1:
                key, val = ln, 0.0
            else:
                key, val = _NUM.sub("#", ln), float(nums[0])
            if key not in sums:
                order.append(key)
                sums[key] = 0.0
            sums[key] += val
    out = []
    for key in order:
        if "#" in key:
            v = sums[key]
            key = key.replace("#", str(int(v)) if v == int(v) else f"{v:g}")
        out.append(line_ko(key))
    return out


class QuestCard:
    def __init__(self, page, host: QVBoxLayout):
        self.page = page
        self.client = page.client
        self.quests: list[dict] = []

        self.info = QLabel(
            "캠페인 퀘스트로 영구히 받는 보상이에요. PoB2 0.27 부터는 패시브 트리의 <b>퀘스트 보상 노드</b>와 같은 값이라 "
            "여기서 바꾸면 트리에도, 트리에서 찍으면 여기에도 반영돼요.<br>"
            f"<span style='color:{DIM}'>계정에서 가져온 캐릭터는 받은 보상이 자동으로 체크돼요. "
            "바꾸면 바로 다시 계산하고, PoB 코드로 복사해도 그대로 들어가요. 하나만 고르는 보상은 목록에서 골라 주세요."
            "</span>")
        self.info.setObjectName("SectionLabel")
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.TextFormat.RichText)
        host.addWidget(self.info)
        # PoB 자료가 아직 1.0 이전(막간)이라 우리가 고쳐 넣었을 때만 보임 (PoB 가 1.0 자료면 PoB 것 그대로)
        self.patch_note = QLabel(
            f"<span style='color:{DIM}'>PoB2 자료는 아직 예전 막간(Interlude) 기준이라, 1.0 에 맞게 막간 보상을 빼고 "
            "5막 보상으로 바꿔 넣었어요 (6막에는 영구 능력치 보상이 없어요).</span>")
        self.patch_note.setObjectName("SectionLabel")
        self.patch_note.setWordWrap(True)
        self.patch_note.setTextFormat(Qt.TextFormat.RichText)
        self.patch_note.hide()
        host.addWidget(self.patch_note)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.all_on = QPushButton("고정 보상 전부 받음")
        self.all_on.setToolTip("고르는 게 없는 보상(체크 항목)을 모두 켭니다. 고르는 보상은 그대로 둬요.")
        self.all_on.clicked.connect(lambda: self._set_all(True))
        self.all_off = QPushButton("전부 안 받음")
        self.all_off.setToolTip("모든 퀘스트 보상을 끕니다 (캠페인을 아직 안 깬 캐릭터 계산용)")
        self.all_off.clicked.connect(lambda: self._set_all(False))
        row.addWidget(self.all_on)
        row.addWidget(self.all_off)
        row.addStretch(1)
        host.addLayout(row)

        self.sum_label = QLabel()
        self.sum_label.setObjectName("DefLine")
        self.sum_label.setWordWrap(True)
        self.sum_label.setTextFormat(Qt.TextFormat.RichText)
        host.addWidget(self.sum_label)

        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        host.addLayout(self.body)

    # ------------------------------------------------------------------
    def _set_all(self, on: bool) -> None:
        if not self.quests:
            return
        vals = {}
        for q in self.quests:
            if q.get("type") == "check":
                vals[q["var"]] = bool(on)
            elif not on:
                vals[q["var"]] = "None"
        self.page._call("set_configs", {"values": vals},
                        "퀘스트 보상 전부 받음" if on else "퀘스트 보상 전부 끔")

    def _set(self, var: str, value, msg: str = "영구 능력치 변경됨") -> None:
        self.page._call("set_config", {"var": var, "value": value}, msg)

    def render(self, s: dict) -> None:
        while self.body.count():
            it = self.body.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        quests = [q for q in (s.get("quests") or []) if isinstance(q, dict) and q.get("var")]
        self.quests = quests
        self.patch_note.setVisible(bool(s.get("quest10")))
        ready = self.client.state == "ready"
        self.all_on.setEnabled(ready and bool(quests))
        self.all_off.setEnabled(ready and bool(quests))
        if not quests:
            self.sum_label.setText("")
            w = QLabel("PoB 엔진에서 퀘스트 보상을 읽는 중…" if not s else "이 PoB 버전에는 퀘스트 보상 설정이 없어요")
            w.setObjectName("SectionLabel")
            self.body.addWidget(w)
            return

        tot = totals(quests)
        n_on = sum(1 for q in quests if (q.get("value") is True) or (q.get("type") == "list" and q.get("value") != "None"))
        self.sum_label.setText(
            f"받는 보상 <b style='color:{GOLD}'>{n_on}</b> / {len(quests)}개"
            + (f"<br><span style='color:{DIM}'>합계</span>&nbsp; " + " &nbsp;·&nbsp; ".join(
                f"<b>{html.escape(t)}</b>" for t in tot) if tot else ""))

        groups: list[tuple[str, list[dict]]] = []
        for q in quests:
            d = q.get("desc") or ""
            if not groups or groups[-1][0] != d:
                groups.append((d, []))
            groups[-1][1].append(q)

        for desc, items in groups:
            box = QFrame()
            box.setObjectName("ConfigSection")
            bv = QVBoxLayout(box)
            bv.setContentsMargins(12, 10, 12, 10)
            bv.setSpacing(6)
            title = QLabel(f"{html.escape(act_ko(desc))}  <span style='color:{DIM}; font-weight:normal'>"
                           f"· {html.escape(desc)}</span>")
            title.setObjectName("CardTitle")
            title.setTextFormat(Qt.TextFormat.RichText)
            bv.addWidget(title)
            grid = QGridLayout()
            grid.setHorizontalSpacing(14)
            grid.setVerticalSpacing(6)
            grid.setColumnStretch(1, 1)
            bv.addLayout(grid)
            for r, q in enumerate(items):
                self._row(grid, r, q, ready)
            self.body.addWidget(box)

    def _row(self, grid: QGridLayout, r: int, q: dict, ready: bool) -> None:
        where = " · ".join(x for x in (q.get("area"), q.get("info")) if x)
        place = QLabel(where)
        place.setTextFormat(Qt.TextFormat.PlainText)
        place.setStyleSheet(f"color: {DIM};")
        place.setMinimumWidth(230)
        grid.addWidget(place, r, 0, Qt.AlignmentFlag.AlignVCenter)
        if q.get("type") == "check":
            w = QCheckBox(text_ko(q.get("stat")))
            w.setChecked(bool(q.get("value")))
            w.setToolTip(f"PoB: {q.get('desc')}: {q.get('area')}\n{q.get('info')}\n\n{q.get('stat')}")
            if not q.get("value"):
                w.setStyleSheet(f"color: {DIM};")
            w.toggled.connect(lambda on, v=q["var"]: self._set(v, on))
            w.setEnabled(ready)
            grid.addWidget(w, r, 1)
            return
        cb = QComboBox()
        cb.addItem("안 받음 / 아직 안 고름", "None")
        for o in q.get("options") or []:
            cb.addItem(text_ko(o), o)
            cb.setItemData(cb.count() - 1, "\n".join(lines_of(o)), Qt.ItemDataRole.ToolTipRole)
        cur = q.get("value") or "None"
        idx = next((i for i in range(cb.count()) if cb.itemData(i) == cur), 0)
        cb.setCurrentIndex(idx)
        if idx:
            cb.setStyleSheet(f"color: {GOLD};")
        cb.setToolTip(f"PoB: {q.get('desc')}: {q.get('area')}\n{q.get('info')}\n\n하나만 고르는 보상\n"
                      + "\n".join(" / ".join(lines_of(o)) for o in q.get("options") or []))
        cb.activated.connect(lambda i, v=q["var"], w=cb: self._set(v, w.itemData(i)))
        cb.setEnabled(ready)
        grid.addWidget(cb, r, 1)
