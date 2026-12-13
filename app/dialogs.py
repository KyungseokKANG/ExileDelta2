"""테마에 맞춘 프레임리스 확인/알림 다이얼로그."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class SearchEdit(QLineEdit):
    """검색칸: 한글 조합 중인 마지막 글자까지 바로 검색 + Enter 로 창이 닫히거나 선택되지 않음.

    QLineEdit 의 text()/textChanged 는 한글 입력기가 아직 조합 중인 글자(예: '체지' 의 '지')를 빼고 줘서
    마지막 글자가 띄어쓰기나 포커스 이동으로 확정되기 전까지 검색이 한 글자 늦음 → 조합 중 글자를 끼워 넣어 알림.
    """

    searchChanged = Signal(str)

    def __init__(self, parent=None, swallow_enter: bool = True):
        super().__init__(parent)
        self._preedit = ""
        self._swallow_enter = swallow_enter
        self.textChanged.connect(lambda _t: self._emit())

    def live_text(self) -> str:
        """지금 보이는 글자 그대로 (조합 중인 글자 포함)."""
        t = self.text()
        if not self._preedit:
            return t
        c = self.cursorPosition()
        return t[:c] + self._preedit + t[c:]

    def _emit(self) -> None:
        self.searchChanged.emit(self.live_text())

    def inputMethodEvent(self, e):
        super().inputMethodEvent(e)
        pre = e.preeditString()
        if pre != self._preedit or e.commitString():
            self._preedit = pre
            self._emit()

    def focusOutEvent(self, e):
        self._preedit = ""
        super().focusOutEvent(e)

    def keyPressEvent(self, e):
        super().keyPressEvent(e)
        if self._swallow_enter and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            e.accept()  # 대화상자 기본 버튼(추가/선택)으로 넘어가지 않게


class DragHeader(QWidget):
    """눌러서 끌면 상위 창이 이동하는 헤더."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("DialogHeader")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()
        super().mousePressEvent(e)


class FramelessDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Dialog")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.frame = QFrame()
        self.frame.setObjectName("DialogFrame")
        outer.addWidget(self.frame)


class MessageDialog(FramelessDialog):
    def __init__(self, parent, title: str, text: str, ok_text: str, cancel_text: str | None, danger: bool):
        super().__init__(parent)
        self.setMinimumWidth(380)
        v = QVBoxLayout(self.frame)
        v.setContentsMargins(22, 18, 22, 16)
        v.setSpacing(12)
        t = QLabel(title)
        t.setObjectName("DialogTitle")
        v.addWidget(t)
        m = QLabel(text)
        m.setObjectName("DialogText")
        m.setWordWrap(True)
        v.addWidget(m)
        v.addSpacing(6)
        h = QHBoxLayout()
        h.addStretch(1)
        if cancel_text:
            c = QPushButton(cancel_text)
            c.clicked.connect(self.reject)
            h.addWidget(c)
        ok = QPushButton(ok_text)
        ok.setObjectName("DangerSolid" if danger else "Primary")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        h.addWidget(ok)
        v.addLayout(h)


class TextInputDialog(FramelessDialog):
    """여러 줄 글 붙여넣기 창 (확인 → accept, 글은 .text())."""

    def __init__(self, parent, title: str, hint: str, placeholder: str = "", ok_text: str = "확인"):
        super().__init__(parent)
        self.resize(560, 520)
        v = QVBoxLayout(self.frame)
        v.setContentsMargins(22, 18, 22, 16)
        v.setSpacing(10)
        head = DragHeader()
        hh = QHBoxLayout(head)
        hh.setContentsMargins(0, 0, 0, 0)
        t = QLabel(title)
        t.setObjectName("DialogTitle")
        hh.addWidget(t)
        v.addWidget(head)
        m = QLabel(hint)
        m.setObjectName("DialogText")
        m.setWordWrap(True)
        v.addWidget(m)
        self.edit = QPlainTextEdit()
        self.edit.setPlaceholderText(placeholder)
        v.addWidget(self.edit, 1)
        self.err = QLabel()
        self.err.setStyleSheet("color: #e07a6a;")
        self.err.setVisible(False)
        v.addWidget(self.err)
        h = QHBoxLayout()
        h.addStretch(1)
        c = QPushButton("취소")
        c.clicked.connect(self.reject)
        h.addWidget(c)
        ok = QPushButton(ok_text)
        ok.setObjectName("Primary")
        ok.clicked.connect(self._ok)
        h.addWidget(ok)
        v.addLayout(h)
        self.edit.setFocus()

    def _ok(self) -> None:
        if not self.text():
            self.err.setText("붙여넣은 내용이 없어요")
            self.err.setVisible(True)
            return
        self.accept()

    def text(self) -> str:
        return self.edit.toPlainText().strip()


def confirm(parent, title: str, text: str, ok_text: str = "확인", danger: bool = False) -> bool:
    return MessageDialog(parent, title, text, ok_text, "취소", danger).exec() == QDialog.DialogCode.Accepted


def ask_yes_no(parent, title: str, text: str, yes_text: str = "예", no_text: str = "아니오") -> bool:
    """예/아니오. 창을 그냥 닫으면 아니오."""
    return MessageDialog(parent, title, text, yes_text, no_text, False).exec() == QDialog.DialogCode.Accepted


def info(parent, title: str, text: str) -> None:
    MessageDialog(parent, title, text, "확인", None, False).exec()


class LayerPopup(QWidget):
    """창 안에 뜨는 레이어 팝업: 창 전체를 어둡게 덮고 가운데 카드로 안내.
    Esc · ✕ · 확인 · 바깥 클릭으로 닫힘. 창 크기가 바뀌면 따라서 덮음."""

    COLORS = {"ok": "#7fc46a", "warn": "#e8b65a", "error": "#e0644c"}

    def __init__(self, host: QWidget):
        super().__init__(host)
        self.setObjectName("LayerDim")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(
            "#LayerDim { background: rgba(0, 0, 0, 150); }"
            "#LayerCard { background: #1f1a13; border: 1px solid #8a7046; border-radius: 10px; }"
            "#LayerClose { background: transparent; border: none; color: #968b7a; font-size: 13pt; }"
            "#LayerClose:hover { color: #e6dcc8; }")
        outer = QVBoxLayout(self)
        outer.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.card = QFrame()
        self.card.setObjectName("LayerCard")
        self.card.setMinimumWidth(440)
        self.card.setMaximumWidth(680)
        v = QVBoxLayout(self.card)
        v.setContentsMargins(24, 16, 14, 18)
        v.setSpacing(10)
        top = QHBoxLayout()
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.RichText)
        self.title.setStyleSheet("font-size: 14pt; font-weight: bold;")
        top.addWidget(self.title, 1)
        x = QPushButton("✕")
        x.setObjectName("LayerClose")
        x.setFixedSize(32, 32)
        x.setToolTip("닫기 (Esc)")
        x.setCursor(Qt.CursorShape.PointingHandCursor)
        x.clicked.connect(self.close_popup)
        top.addWidget(x, 0, Qt.AlignmentFlag.AlignTop)
        v.addLayout(top)
        self.text = QLabel()
        self.text.setTextFormat(Qt.TextFormat.RichText)
        self.text.setWordWrap(True)
        self.text.setStyleSheet("font-size: 11pt; color: #e6dcc8; padding-right: 10px;")
        v.addWidget(self.text)
        b = QHBoxLayout()
        b.addStretch(1)
        self.ok = QPushButton("확인")
        self.ok.setObjectName("Primary")
        self.ok.setMinimumWidth(96)
        self.ok.clicked.connect(self.close_popup)
        b.addWidget(self.ok)
        b.addSpacing(10)
        v.addLayout(b)
        row.addWidget(self.card)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(1)
        host.installEventFilter(self)
        self.hide()

    def show_msg(self, title: str, text: str = "", kind: str = "ok") -> None:
        import html as _html

        icon = {"ok": "✔", "warn": "⚠", "error": "✖"}.get(kind, "")
        col = self.COLORS.get(kind, "#c8a96a")
        self.title.setText(f"<span style='color:{col}'>{icon} {_html.escape(title)}</span>")
        self.text.setText(text)
        self.text.setVisible(bool(text))
        self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()
        self.ok.setFocus()

    def close_popup(self) -> None:
        self.hide()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.close_popup()
            e.accept()
            return
        super().keyPressEvent(e)

    def mousePressEvent(self, e):
        if not self.card.geometry().contains(e.position().toPoint()):
            self.close_popup()  # 카드 바깥(어두운 곳)을 누르면 닫힘
        e.accept()

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent

        if obj is self.parentWidget() and ev.type() == QEvent.Type.Resize and self.isVisible():
            self.setGeometry(obj.rect())
        return False
