"""Small Apple-like controls used across the app."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QColorDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QPlainTextEdit, QPushButton, QSizePolicy, QSlider, QToolButton,
    QVBoxLayout, QWidget,
)

from . import theme


# ---------------------------------------------------------------------------
# Containers
# ---------------------------------------------------------------------------

class Card(QFrame):
    def __init__(self, parent: QWidget | None = None, shadow: bool = False):
        super().__init__(parent)
        self.setObjectName("Card")
        if shadow:
            theme.card_shadow(self)


class Section(Card):
    """A titled (optionally collapsible) settings card used in the inspector."""

    def __init__(
        self,
        title: str,
        parent: QWidget | None = None,
        collapsible: bool = False,
        collapsed: bool = False,
    ):
        super().__init__(parent)
        self._grid_rows = 0
        self._collapsible = collapsible
        self._collapsed = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 11, 14, 13)
        layout.setSpacing(9)

        header = QHBoxLayout()
        header.setSpacing(8)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("SectionTitle")
        header.addWidget(self.title_label)
        header.addStretch(1)
        self.header_extra = header

        self._toggle_btn: QToolButton | None = None
        if collapsible:
            btn = QToolButton()
            btn.setText("▾")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedSize(22, 22)
            btn.setStyleSheet(
                "QToolButton { border: none; background: transparent; "
                f"color: {theme.TEXT_2}; font-size: 13px; border-radius: 5px; }}"
                "QToolButton:hover { background: #EFEFF2; color: #1D1D1F; }"
            )
            btn.clicked.connect(lambda: self.set_collapsed(not self._collapsed))
            header.addWidget(btn)
            self._toggle_btn = btn
            self.title_label.setCursor(Qt.PointingHandCursor)
            self.title_label.mousePressEvent = (
                lambda event: self.set_collapsed(not self._collapsed)
                if event.button() == Qt.LeftButton else None
            )

        layout.addLayout(header)

        self._content = QWidget()
        self._content_layout = QVBoxLayout(self._content)
        self._content_layout.setContentsMargins(0, 0, 0, 0)
        self._content_layout.setSpacing(8)

        self.grid = QGridLayout()
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(10)
        self.grid.setVerticalSpacing(8)
        self.grid.setColumnStretch(1, 1)
        self._content_layout.addLayout(self.grid)

        layout.addWidget(self._content)
        self._layout = layout
        if collapsible and collapsed:
            self.set_collapsed(True)

    def is_collapsed(self) -> bool:
        return self._collapsed

    def set_collapsed(self, collapsed: bool) -> None:
        self._collapsed = bool(collapsed)
        self._content.setVisible(not self._collapsed)
        if self._toggle_btn is not None:
            self._toggle_btn.setText("▸" if self._collapsed else "▾")

    def add_header_widget(self, widget: QWidget) -> None:
        if self._toggle_btn is not None:
            idx = max(0, self.header_extra.count() - 1)
            self.header_extra.insertWidget(idx, widget)
        else:
            self.header_extra.addWidget(widget)

    def add_field(self, label: str, widget: QWidget, hint: str | None = None) -> QWidget:
        row = QWidget()
        col = QVBoxLayout(row)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(1)
        lab = QLabel(label)
        lab.setObjectName("FieldLabel")
        col.addWidget(lab)
        col.addWidget(widget)
        if hint:
            h = QLabel(hint)
            h.setObjectName("Hint")
            h.setWordWrap(True)
            col.addWidget(h)
        self.grid.addWidget(row, self._grid_rows, 0, 1, 2)
        self._grid_rows += 1
        return row

    def add_control_row(self, label: str, widget: QWidget) -> QWidget:
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(10)
        lab = QLabel(label)
        lab.setObjectName("FieldLabel")
        lab.setFixedWidth(88)
        h.addWidget(lab)
        h.addWidget(widget, 1)
        self.grid.addWidget(row, self._grid_rows, 0, 1, 2)
        self._grid_rows += 1
        return row

    def add_full(self, widget: QWidget) -> None:
        self.grid.addWidget(widget, self._grid_rows, 0, 1, 2)
        self._grid_rows += 1

    def add_widget(self, widget: QWidget) -> None:
        self._content_layout.addWidget(widget)


class MultiLineEdit(QPlainTextEdit):
    """Compact multi-line input compatible with QLineEdit's text()/setText()."""

    def __init__(self, placeholder: str = "", height: int = 58, parent: QWidget | None = None):
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        self.setTabChangesFocus(True)
        self.setFixedHeight(height)

    def text(self) -> str:
        return self.toPlainText()

    def setText(self, value: str) -> None:
        if self.toPlainText() == value:
            return
        self.setPlainText(value)


class Divider(QFrame):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(1)
        self.setStyleSheet(f"background: {theme.BORDER}; border: none;")


# ---------------------------------------------------------------------------
# Segmented control
# ---------------------------------------------------------------------------

class SegmentedControl(QWidget):
    currentChanged = Signal(int)

    def __init__(self, items: list[str], parent: QWidget | None = None):
        super().__init__(parent)
        self._items = list(items)
        self._index = 0
        self._hover = -1
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(30)

    def currentIndex(self) -> int:
        return self._index

    def setCurrentIndex(self, index: int, emit: bool = False) -> None:
        index = max(0, min(len(self._items) - 1, index))
        if index == self._index:
            return
        self._index = index
        self.update()
        if emit:
            self.currentChanged.emit(index)

    def _segment_width(self) -> float:
        return self.width() / max(1, len(self._items))

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E9E9EB"))
        p.drawRoundedRect(rect, 8, 8)

        seg = self._segment_width()
        pill = QRectF(self._index * seg + 2, 2, seg - 4, self.height() - 4)
        p.setBrush(QColor(255, 255, 255))
        p.setPen(QPen(QColor("#E0E0E4"), 1))
        p.drawRoundedRect(pill, 7, 7)

        font = QFont(theme.ui_font_family())
        font.setPointSizeF(9.3)
        for i, text in enumerate(self._items):
            if i == self._index:
                font.setWeight(QFont.DemiBold)
                p.setPen(QColor(theme.TEXT))
            else:
                font.setWeight(QFont.Normal)
                p.setPen(QColor(theme.TEXT_2))
            p.setFont(font)
            r = QRectF(i * seg, 0, seg, self.height())
            p.drawText(r, Qt.AlignCenter, text)

    def mouseMoveEvent(self, event) -> None:
        if self.width() > 0:
            idx = int(event.position().x() / self._segment_width())
            idx = max(0, min(len(self._items) - 1, idx))
            if idx != self._hover:
                self._hover = idx
                self.setCursor(Qt.PointingHandCursor)
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._items:
            idx = int(event.position().x() / max(1.0, self._segment_width()))
            idx = max(0, min(len(self._items) - 1, idx))
            if idx != self._index:
                self._index = idx
                self.update()
                self.currentChanged.emit(idx)
        super().mousePressEvent(event)


# ---------------------------------------------------------------------------
# Toggle switch
# ---------------------------------------------------------------------------

class ToggleSwitch(QAbstractButton):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(42, 24)
        self._offset = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self.toggled.connect(self._animate)

    def _animate(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def _on_anim(self, value) -> None:
        self._offset = float(value)
        self.update()

    def setChecked(self, checked: bool) -> None:
        super().setChecked(checked)
        self._offset = 1.0 if checked else 0.0
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        track = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        off = QColor("#E3E3E7")
        on = QColor(theme.GREEN)
        p.setPen(QPen(QColor("#D6D6DA") if not self.isChecked() else QColor("#2DB84F"), 1))
        p.setBrush(theme.mix(off.name(), on.name(), self._offset) if self._offset not in (0.0, 1.0) else (on if self.isChecked() else off))
        p.drawRoundedRect(track, track.height() / 2, track.height() / 2)

        knob_size = 18.0
        x = 3.0 + (self.width() - knob_size - 6.0) * self._offset
        knob = QRectF(x, (self.height() - knob_size) / 2, knob_size, knob_size)
        p.setPen(QPen(QColor(0, 0, 0, 24), 0.5))
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(knob)

    def sizeHint(self) -> QSize:
        return QSize(42, 24)


# ---------------------------------------------------------------------------
# Colour swatch button
# ---------------------------------------------------------------------------

class ColorButton(QPushButton):
    colorChanged = Signal(str)

    def __init__(self, color: str = "#000000", parent: QWidget | None = None):
        super().__init__(parent)
        self._color = color
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(28)
        self.setMinimumWidth(88)
        self.clicked.connect(self._choose)

    def color(self) -> str:
        return self._color

    def setColor(self, value: str) -> None:
        self._color = value
        self.update()

    def _choose(self) -> None:
        c = QColorDialog.getColor(QColor(self._color), self, "选择颜色")
        if c.isValid():
            self.setColor(c.name())
            self.colorChanged.emit(c.name())

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(theme.BORDER_STRONG), 1))
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(r, 7, 7)
        sw = QRectF(7, 7, 16, 14)
        p.setPen(QPen(QColor(0, 0, 0, 30), 1))
        p.setBrush(QColor(self._color))
        p.drawRoundedRect(sw, 4, 4)
        p.setPen(QColor(theme.TEXT_2))
        f = QFont(theme.ui_font_family())
        f.setPointSizeF(9.0)
        p.setFont(f)
        p.drawText(QRectF(30, 0, self.width() - 34, self.height()), Qt.AlignVCenter | Qt.AlignLeft, self._color.upper())


# ---------------------------------------------------------------------------
# Slider row
# ---------------------------------------------------------------------------

class SliderRow(QWidget):
    valueChanged = Signal(float)

    def __init__(
        self,
        title: str,
        minimum: float,
        maximum: float,
        value: float,
        step: float = 1.0,
        suffix: str = "",
        decimals: int = 0,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self._step = step
        self._scale = max(1, round(1.0 / step)) if step < 1 else 1
        self._suffix = suffix
        self._decimals = decimals
        self._loading = False

        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(10)
        lab = QLabel(title)
        lab.setObjectName("FieldLabel")
        lab.setFixedWidth(88)
        h.addWidget(lab)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(round(minimum * self._scale), round(maximum * self._scale))
        self.slider.setSingleStep(max(1, round(step * self._scale)))
        self.slider.setPageStep(max(1, round((maximum - minimum) * self._scale / 10)))
        self.slider.setValue(round(value * self._scale))
        self.slider.setCursor(Qt.PointingHandCursor)
        h.addWidget(self.slider, 1)

        self.value_label = QLabel()
        self.value_label.setObjectName("Value")
        self.value_label.setFixedWidth(56)
        self.value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        h.addWidget(self.value_label)

        self.slider.valueChanged.connect(self._on_slider)
        self._refresh_label()

    def _format(self, value: float) -> str:
        if self._decimals:
            text = f"{value:.{self._decimals}f}"
        else:
            text = str(int(round(value)))
        return f"{text}{self._suffix}"

    def _refresh_label(self) -> None:
        self.value_label.setText(self._format(self.value()))

    def _on_slider(self, _value: int) -> None:
        self._refresh_label()
        if not self._loading:
            self.valueChanged.emit(self.value())

    def value(self) -> float:
        return self.slider.value() / self._scale

    def setValue(self, value: float, emit: bool = False) -> None:
        self._loading = True
        self.slider.setValue(round(value * self._scale))
        self._loading = False
        self._refresh_label()
        if emit:
            self.valueChanged.emit(self.value())


# ---------------------------------------------------------------------------
# Buttons
# ---------------------------------------------------------------------------

class IconButton(QToolButton):
    def __init__(self, icon_name: str, tooltip: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setIcon(theme.icon(icon_name))
        self.setIconSize(QSize(18, 18))
        self.setToolTip(tooltip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(30, 30)


def make_button(
    text: str,
    icon_name: str | None = None,
    primary: bool = False,
    ghost: bool = False,
    danger: bool = False,
    tooltip: str = "",
) -> QPushButton:
    button = QPushButton(text)
    if icon_name:
        button.setIcon(theme.icon(icon_name, white=primary))
        button.setIconSize(QSize(16, 16))
    if primary:
        button.setObjectName("Primary")
    elif ghost:
        button.setObjectName("Ghost")
    elif danger:
        button.setObjectName("Danger")
    if tooltip:
        button.setToolTip(tooltip)
    button.setCursor(Qt.PointingHandCursor)
    return button


class PillLabel(QLabel):
    def __init__(self, text: str = "", kind: str = "info", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.set_kind(kind)
        self.setAlignment(Qt.AlignCenter)

    def set_kind(self, kind: str) -> None:
        self.setObjectName({"info": "Pill", "ok": "PillOk", "warn": "PillWarn"}.get(kind, "Pill"))
        self.style().unpolish(self)
        self.style().polish(self)
