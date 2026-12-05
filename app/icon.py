"""앱 아이콘(금색 다이아몬드 안에 Δ)을 코드로 그린다."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF


def _diamond(cx: float, cy: float, r: float) -> QPolygonF:
    return QPolygonF([QPointF(cx, cy - r), QPointF(cx + r, cy), QPointF(cx, cy + r), QPointF(cx - r, cy)])


def make_pixmap(size: int) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = float(size)
    c = s / 2
    pen_w = max(1.0, s * 0.07)
    p.setPen(QPen(QColor("#e8cf94"), pen_w))
    p.setBrush(QColor("#17120c"))
    p.drawPolygon(_diamond(c, c, c - pen_w))
    g = QLinearGradient(0, s * 0.25, 0, s * 0.75)
    g.setColorAt(0, QColor("#f4dea6"))
    g.setColorAt(1, QColor("#9a7438"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    # 가운데 Δ (델타 = 변화량)
    r = s * 0.25
    p.drawPolygon(QPolygonF([QPointF(c, c - r * 0.95), QPointF(c + r * 0.95, c + r * 0.62),
                             QPointF(c - r * 0.95, c + r * 0.62)]))
    # 오른쪽 아래 '2' 배지 (Exile Delta 1 아이콘과 구분)
    small = s <= 24  # 탐색기 작은 아이콘(16~24px): 배지·숫자를 크게 해야 2 로 읽힘
    br = s * (0.36 if small else 0.235)
    bx, by = s - br, s - br
    p.setPen(QPen(QColor("#17120c"), max(1.0, s * 0.035)) if not small else Qt.PenStyle.NoPen)
    p.setBrush(QColor("#1f6fe0") if small else QColor("#2f86ff"))
    p.drawEllipse(QPointF(bx, by), br, br)
    # 숫자 2 를 선으로 그림 (글꼴 없이도 똑같이 나오게)
    h = br * (1.3 if small else 1.05)  # 글자 높이
    w = h * (0.7 if small else 0.62)
    top, left = by - h / 2, bx - w / 2
    ar = w / 2  # 윗부분 둥근 곡선 반지름
    path = QPainterPath()
    path.arcMoveTo(QRectF(left, top, w, ar * 2), 160)
    path.arcTo(QRectF(left, top, w, ar * 2), 160, -195)
    path.lineTo(left, top + h)
    path.lineTo(left + w, top + h)
    pen = QPen(QColor("#ffffff"), max(1.3, br * (0.24 if small else 0.32)))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)
    p.end()
    return pm


def app_icon() -> QIcon:
    icon = QIcon()
    for s in (16, 20, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(make_pixmap(s))
    return icon
