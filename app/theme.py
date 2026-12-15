"""Apple-flavoured visual language for Figure Studio (Qt)."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QFont, QFontDatabase, QIcon, QLinearGradient, QPainter, QPixmap,
)
from PySide6.QtWidgets import QApplication, QGraphicsDropShadowEffect, QWidget

# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------
BG = "#F5F5F7"
BG_CANVAS = "#EDEDF0"
CARD = "#FFFFFF"
TEXT = "#1D1D1F"
TEXT_2 = "#6E6E73"
TEXT_3 = "#86868B"
BORDER = "#E5E5EA"
BORDER_STRONG = "#D2D2D7"
ACCENT = "#0071E3"
ACCENT_HOVER = "#0077ED"
ACCENT_PRESSED = "#0062C4"
GREEN = "#34C759"
ORANGE = "#FF9500"
RED = "#FF3B30"

def _assets_dir() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        return base / "assets" / "icons"
    return Path(__file__).resolve().parent.parent / "assets" / "icons"


ASSETS = _assets_dir()

_UI_FONT = "Segoe UI"


def ui_font_family() -> str:
    global _UI_FONT
    families = set(QFontDatabase.families())
    for name in ("SF Pro Display", "Inter", "Segoe UI Variable Display", "Segoe UI", "Microsoft YaHei UI"):
        if name in families:
            _UI_FONT = name
            return name
    return _UI_FONT


def available_size(widget: QWidget | None = None) -> tuple[int, int]:
    """Return the usable logical screen size for sizing windows and dialogs."""
    screen = widget.screen() if widget is not None else None
    if screen is None:
        screen = QApplication.primaryScreen()
    if screen is None:
        return 1440, 920
    geo = screen.availableGeometry()
    return max(640, geo.width()), max(480, geo.height())


def qcolor(value: str) -> QColor:
    c = QColor(value)
    return c if c.isValid() else QColor("#000000")


def mix(a: str, b: str, t: float) -> QColor:
    ca, cb = QColor(a), QColor(b)
    t = max(0.0, min(1.0, t))
    return QColor(
        round(ca.red() * (1 - t) + cb.red() * t),
        round(ca.green() * (1 - t) + cb.green() * t),
        round(ca.blue() * (1 - t) + cb.blue() * t),
    )


def card_shadow(widget: QWidget, blur: int = 22, dy: int = 3, alpha: int = 22) -> None:
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, dy)
    effect.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(effect)


def icon_url(name: str) -> str:
    return (ASSETS / f"{name}.svg").as_posix()


def icon(name: str, white: bool = False) -> QIcon:
    if white:
        candidate = ASSETS / f"{name}-white.svg"
        if candidate.exists():
            return QIcon(str(candidate))
    return QIcon(str(ASSETS / f"{name}.svg"))


def app_icon() -> QIcon:
    pix = QPixmap(256, 256)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    grad = QLinearGradient(QPointF(0, 0), QPointF(256, 256))
    grad.setColorAt(0, QColor("#2F8CFF"))
    grad.setColorAt(1, QColor("#0059C8"))
    p.setBrush(grad)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(8, 8, 240, 240), 58, 58)
    p.setPen(QColor(255, 255, 255))
    font = QFont("Times New Roman", 1)
    font.setPixelSize(138)
    font.setBold(True)
    p.setFont(font)
    p.drawText(QRectF(8, 8, 240, 240), Qt.AlignCenter, "F")
    p.end()
    return QIcon(pix)


# ---------------------------------------------------------------------------
# Stylesheet
# ---------------------------------------------------------------------------

def stylesheet() -> str:
    fam = ui_font_family()
    check = icon_url("check")
    chevron = icon_url("chevron-down")
    return f"""
    * {{
        font-family: "{fam}";
        font-size: 10pt;
        color: {TEXT};
        outline: none;
    }}
    QMainWindow, QDialog {{ background: {BG}; }}
    QWidget#Root {{ background: {BG}; }}

    QFrame#Card {{
        background: {CARD};
        border: 1px solid {BORDER};
        border-radius: 12px;
    }}
    QFrame#Inset {{
        background: {BG};
        border: 1px solid {BORDER};
        border-radius: 9px;
    }}

    QLabel#AppTitle {{ font-size: 15pt; font-weight: 700; letter-spacing: -0.2px; }}
    QLabel#AppSubtitle {{ color: {TEXT_2}; font-size: 9pt; }}
    QLabel#SectionTitle {{ font-size: 10.5pt; font-weight: 600; }}
    QLabel#FieldLabel {{ color: {TEXT_2}; font-size: 9pt; }}
    QLabel#Hint {{ color: {TEXT_3}; font-size: 8.5pt; }}
    QLabel#Value {{ color: {TEXT_2}; font-size: 9pt; }}
    QLabel#Pill {{
        background: #EAF3FE; color: {ACCENT};
        border-radius: 8px; padding: 2px 9px; font-size: 8.5pt; font-weight: 600;
    }}
    QLabel#PillWarn {{ background: #FFF3E0; color: #B26A00; border-radius: 8px; padding: 2px 9px; font-size: 8.5pt; font-weight: 600; }}
    QLabel#PillOk {{ background: #E8F8EC; color: #1B7F35; border-radius: 8px; padding: 2px 9px; font-size: 8.5pt; font-weight: 600; }}

    QPushButton {{
        background: {CARD};
        border: 1px solid {BORDER_STRONG};
        border-radius: 8px;
        padding: 5px 14px;
        font-size: 9.5pt;
    }}
    QPushButton:hover {{ background: #FAFAFC; }}
    QPushButton:pressed {{ background: #F0F0F2; }}
    QPushButton:disabled {{ color: #B4B4B9; background: #F6F6F8; border-color: {BORDER}; }}
    QPushButton#Primary {{
        background: {ACCENT}; color: white; border: none; font-weight: 600;
        padding: 6px 16px;
    }}
    QPushButton#Primary:hover {{ background: {ACCENT_HOVER}; }}
    QPushButton#Primary:pressed {{ background: {ACCENT_PRESSED}; }}
    QPushButton#Primary:disabled {{ background: #B7D8F8; color: #FFFFFF; }}
    QPushButton#Ghost {{ background: transparent; border: none; color: {ACCENT}; padding: 4px 6px; }}
    QPushButton#Ghost:hover {{ background: #EAF3FE; }}
    QPushButton#Ghost:disabled {{ background: transparent; color: #B4B4B9; }}
    QPushButton#Danger {{ color: {RED}; }}
    QPushButton#Danger:hover {{ background: #FFF0EF; border-color: #FFD3CF; }}

    QToolButton {{ background: transparent; border: none; border-radius: 7px; padding: 4px; }}
    QToolButton:hover {{ background: #ECECEE; }}
    QToolButton:pressed {{ background: #E2E2E5; }}

    QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background: {CARD};
        border: 1px solid {BORDER_STRONG};
        border-radius: 7px;
        padding: 4px 7px;
        selection-background-color: #B9D9FB;
        selection-color: {TEXT};
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus,
    QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
        border: 1px solid {ACCENT};
    }}
    QLineEdit:disabled, QPlainTextEdit:disabled, QComboBox:disabled {{
        color: #A8A8AD; background: #F7F7F9;
    }}
    QPlainTextEdit#CaptionPreview, QPlainTextEdit#CaptionText {{
        font-family: "Times New Roman";
        font-size: 10.5pt;
    }}
    QComboBox::drop-down {{ border: none; width: 20px; }}
    QComboBox::down-arrow {{ image: url({chevron}); width: 11px; height: 11px; }}
    QComboBox QAbstractItemView {{
        background: {CARD}; border: 1px solid {BORDER}; border-radius: 8px;
        padding: 4px; outline: none; selection-background-color: #EAF3FE;
        selection-color: {TEXT};
    }}
    QSpinBox::up-button, QSpinBox::down-button,
    QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; border: none; }}

    QSlider::groove:horizontal {{
        height: 4px; background: #DBDBDF; border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: {ACCENT}; border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        width: 15px; height: 15px; margin: -6px 0;
        background: white; border: 1px solid #C9C9CE; border-radius: 8px;
    }}
    QSlider::handle:horizontal:hover {{ border-color: #A9A9AE; }}
    QSlider::groove:horizontal:disabled {{ background: #EFEFF2; }}
    QSlider::sub-page:horizontal:disabled {{ background: #D9D9DE; }}
    QSlider::handle:horizontal:disabled {{
        background: #F7F7F9; border-color: #E1E1E5;
    }}

    QToolButton#ShapeAddButton {{
        background: #F7F7F9; border: 1px solid #E5E5EA; border-radius: 8px;
    }}
    QToolButton#ShapeAddButton:hover {{ background: #EDEDF0; border-color: #D5D5DA; }}
    QToolButton#ShapeAddButton:pressed {{ background: #E2E2E7; }}
    QCheckBox {{ spacing: 8px; color: {TEXT}; }}
    QCheckBox::indicator {{
        width: 16px; height: 16px; border-radius: 4px;
        border: 1px solid #C7C7CC; background: white;
    }}
    QCheckBox::indicator:checked {{
        background: {ACCENT}; border-color: {ACCENT}; image: url({check});
    }}

    QListWidget {{
        background: transparent; border: none; outline: none;
        selection-background-color: transparent;
    }}
    QListWidget::item {{ background: transparent; border: none; }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ background: transparent; width: 9px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: #C9C9CE; border-radius: 4px; min-height: 28px; }}
    QScrollBar::handle:vertical:hover {{ background: #B4B4B9; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    QScrollBar:horizontal {{ background: transparent; height: 9px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: #C9C9CE; border-radius: 4px; min-width: 28px; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

    QMenuBar {{ background: transparent; color: {TEXT_2}; padding: 2px 6px; }}
    QMenuBar::item {{ background: transparent; padding: 4px 9px; border-radius: 6px; }}
    QMenuBar::item:selected {{ background: #E9E9EC; color: {TEXT}; }}
    QMenu {{
        background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px;
        padding: 5px;
    }}
    QMenu::item {{ padding: 6px 26px 6px 12px; border-radius: 6px; }}
    QMenu::item:selected {{ background: #EAF3FE; color: {TEXT}; }}
    QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 8px; }}

    QStatusBar {{ background: transparent; color: {TEXT_3}; font-size: 9pt; }}
    QStatusBar::item {{ border: none; }}
    QToolTip {{
        background: #1D1D1F; color: white; border: none;
        padding: 5px 8px; border-radius: 6px; font-size: 9pt;
    }}
    QMessageBox {{ background: {CARD}; }}
    QSplitter::handle {{ background: transparent; }}
    """
