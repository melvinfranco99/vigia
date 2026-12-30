"""Componentes visuales reutilizables."""

from __future__ import annotations

from collections import deque

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                               QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from vigia.theme import Theme

_ICON_CACHE: dict[tuple, QIcon] = {}


def human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}".replace(".", ",")
        n /= 1024
    return f"{n:.1f} TB"


def pct(v: float) -> str:
    if v < 0.05:
        return "0 %"
    if v < 10:
        return f"{v:.1f} %".replace(".", ",")
    return f"{v:.0f} %"


def letter_icon(text: str, color: str, size: int = 32) -> QIcon:
    key = (text[:1].upper(), color, size)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(0, 0, size, size), size * 0.28, size * 0.28)
    p.setPen(QColor("white"))
    f = QFont()
    f.setBold(True)
    f.setPixelSize(int(size * 0.5))
    p.setFont(f)
    p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, key[0] or "?")
    p.end()
    icon = QIcon(pm)
    _ICON_CACHE[key] = icon
    return icon


def app_icon(theme_name: str, fallback_text: str, color: str) -> QIcon:
    if theme_name:
        if theme_name.startswith("/"):
            icon = QIcon(theme_name)
        else:
            icon = QIcon.fromTheme(theme_name)
        if not icon.isNull():
            return icon
    return letter_icon(fallback_text, color)


class Sparkline(QWidget):
    def __init__(self, color: str, parent=None) -> None:
        super().__init__(parent)
        self.values: deque[float] = deque(maxlen=60)
        self.color = QColor(color)
        self.setMinimumHeight(34)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def push(self, v: float) -> None:
        self.values.append(max(0.0, min(100.0, v)))
        self.update()

    def paintEvent(self, _ev) -> None:
        if len(self.values) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        step = w / (self.values.maxlen - 1)
        offset = w - step * (len(self.values) - 1)
        path = QPainterPath()
        for i, v in enumerate(self.values):
            x = offset + i * step
            y = h - 2 - (h - 4) * v / 100
            path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
        fill = QPainterPath(path)
        fill.lineTo(w, h)
        fill.lineTo(offset, h)
        fill.closeSubpath()
        c = QColor(self.color)
        c.setAlpha(40)
        p.fillPath(fill, c)
        p.setPen(QPen(self.color, 1.8))
        p.drawPath(path)


class StatCard(QFrame):
    def __init__(self, title: str, color: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(2)
        top = QHBoxLayout()
        self.title = QLabel(title)
        self.title.setProperty("muted", True)
        self.value = QLabel("—")
        self.value.setObjectName("statvalue")
        top.addWidget(self.title)
        top.addStretch()
        lay.addLayout(top)
        lay.addWidget(self.value)
        self.detail = QLabel("")
        self.detail.setProperty("muted", True)
        lay.addWidget(self.detail)
        self.spark = Sparkline(color)
        lay.addWidget(self.spark)

    def set(self, value: str, detail: str, spark: float | None) -> None:
        self.value.setText(value)
        self.detail.setText(detail)
        if spark is not None:
            self.spark.push(spark)

    def set_color(self, color: str) -> None:
        self.spark.color = QColor(color)
        self.spark.update()


class Segmented(QWidget):
    """Grupo de botones excluyentes con aspecto de control segmentado."""
    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], parent=None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}
        for i, (key, label) in enumerate(options):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setProperty("seg", True)
            radius = "8px"
            css = ""
            if i == 0:
                css = f"border-top-left-radius:{radius}; border-bottom-left-radius:{radius};"
            if i == len(options) - 1:
                css += f"border-top-right-radius:{radius}; border-bottom-right-radius:{radius};"
            if i > 0:
                css += "margin-left:-1px;"
            b.setStyleSheet(f"QPushButton{{{css}}}")
            self.group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b)
            b.clicked.connect(lambda _=False, k=key: self.changed.emit(k))

    def set_current(self, key: str) -> None:
        b = self.buttons.get(key)
        if b:
            b.setChecked(True)

    def current(self) -> str:
        for k, b in self.buttons.items():
            if b.isChecked():
                return k
        return ""


class ShareBar(QWidget):
    """Barra apilada que muestra el reparto de CPU entre varios programas."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.parts: list[tuple[str, float, str]] = []
        self.track = QColor("#ddd")
        self.text = QColor("#fff")
        self.setMinimumHeight(30)

    def set_parts(self, parts: list[tuple[str, float, str]]) -> None:
        self.parts = parts
        self.update()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(r, 8, 8)
        p.setClipPath(clip)
        p.fillRect(r, self.track)
        total = sum(v for _, v, _ in self.parts) or 1
        x = r.left()
        f = p.font()
        f.setBold(True)
        f.setPointSize(9)
        p.setFont(f)
        for label, v, color in self.parts:
            w = r.width() * v / max(total, 100)
            seg = QRectF(x, r.top(), w, r.height())
            p.fillRect(seg, QColor(color))
            if w > 46:
                p.setPen(QColor("white"))
                p.drawText(seg.adjusted(6, 0, -4, 0), Qt.AlignVCenter | Qt.AlignLeft,
                           p.fontMetrics().elidedText(f"{label} {v:.0f}%", Qt.ElideRight, int(w - 10)))
            x += w


SERIES = ["#0f8b8d", "#2563eb", "#d97706", "#db2777", "#7c3aed", "#16a34a", "#dc2626", "#0891b2"]


# --------------------------------------------------------------------------- #
# Delegados de la tabla
# --------------------------------------------------------------------------- #

class BarDelegate(QStyledItemDelegate):
    """Dibuja una barra de porcentaje con su valor."""

    def __init__(self, theme: Theme, color_attr: str = "cpu", parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.color_attr = color_attr

    def paint(self, painter: QPainter, option, index) -> None:
        self.initStyleOption(option, index)
        style = option.widget.style() if option.widget else None
        option.text = ""
        if style:
            style.drawControl(QStyle.CE_ItemViewItem, option, painter, option.widget)
        value = index.data(Qt.UserRole) or 0.0
        text = index.data(Qt.DisplayRole) or ""
        t = self.theme
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        r = option.rect.adjusted(8, 0, -8, 0)
        bar = QRectF(r.left(), r.center().y() + 6, r.width(), 5)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(t.surface2))
        painter.drawRoundedRect(bar, 2.5, 2.5)
        color = index.data(Qt.UserRole + 1) or getattr(t, self.color_attr)
        painter.setBrush(QColor(color))
        painter.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * min(1.0, value / 100), bar.height()), 2.5, 2.5)
        painter.setPen(QColor(t.text))
        painter.drawText(QRectF(r.left(), r.top() + 2, r.width(), r.height() / 2 + 2),
                         Qt.AlignLeft | Qt.AlignVCenter, text)
        painter.restore()

    def sizeHint(self, option, index) -> QSize:
        return QSize(110, 46)


class ProgramDelegate(QStyledItemDelegate):
    """Celda con icono, nombre en español y nombre técnico debajo."""

    def __init__(self, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self.theme = theme

    def paint(self, painter: QPainter, option, index) -> None:
        self.initStyleOption(option, index)
        style = option.widget.style() if option.widget else None
        title = option.text
        option.text = ""
        option.icon = QIcon()
        if style:
            style.drawControl(QStyle.CE_ItemViewItem, option, painter, option.widget)
        sub = index.data(Qt.UserRole + 2) or ""
        icon: QIcon = index.data(Qt.DecorationRole)
        warn = index.data(Qt.UserRole + 3)
        t = self.theme
        painter.save()
        r = option.rect
        if icon:
            icon.paint(painter, r.left() + 10, r.top() + (r.height() - 28) // 2, 28, 28)
        x = r.left() + 48
        f = QFont(option.font)
        f.setBold(True)
        painter.setFont(f)
        painter.setPen(QColor(t.danger if warn else t.text))
        fm = painter.fontMetrics()
        painter.drawText(x, r.top() + r.height() // 2 - 3, fm.elidedText(title, Qt.ElideRight, r.right() - x - 6))
        f2 = QFont(option.font)
        f2.setPointSizeF(max(7.0, option.font.pointSizeF() - 1.5))
        painter.setFont(f2)
        painter.setPen(QColor(t.muted))
        fm2 = painter.fontMetrics()
        painter.drawText(x, r.top() + r.height() // 2 + fm2.ascent() + 1,
                         fm2.elidedText(sub, Qt.ElideRight, r.right() - x - 6))
        painter.restore()

    def sizeHint(self, option, index) -> QSize:
        return QSize(280, 46)


class BadgeDelegate(QStyledItemDelegate):
    """Dibuja una «píldora» de color con el texto de la celda."""

    def __init__(self, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self.theme = theme

    def paint(self, painter: QPainter, option, index) -> None:
        self.initStyleOption(option, index)
        style = option.widget.style() if option.widget else None
        text = option.text
        option.text = ""
        if style:
            style.drawControl(QStyle.CE_ItemViewItem, option, painter, option.widget)
        color = QColor(index.data(Qt.UserRole + 1) or self.theme.muted)
        if not text:
            return
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        f = QFont(option.font)
        f.setPointSizeF(max(7.0, option.font.pointSizeF() - 1))
        f.setBold(True)
        painter.setFont(f)
        fm = painter.fontMetrics()
        w = min(option.rect.width() - 12, fm.horizontalAdvance(text) + 18)
        h = fm.height() + 6
        rect = QRectF(option.rect.left() + 6, option.rect.center().y() - h / 2, w, h)
        bg = QColor(color)
        bg.setAlpha(36 if self.theme.name == "light" else 60)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(bg))
        painter.drawRoundedRect(rect, h / 2, h / 2)
        painter.setPen(color if self.theme.name == "light" else color.lighter(130))
        painter.drawText(rect, Qt.AlignCenter, fm.elidedText(text, Qt.ElideRight, int(w - 12)))
        painter.restore()


def hline() -> QFrame:
    f = QFrame()
    f.setObjectName("sep")
    return f


def chip(text: str, color: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("chip")
    c = QColor(color)
    lab.setStyleSheet(f"background: rgba({c.red()},{c.green()},{c.blue()},0.16); color: {color};")
    return lab
