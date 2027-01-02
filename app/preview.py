"""Final preview dialog: same scene, no editing chrome, caption preview."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QVBoxLayout, QWidget,
)

from . import theme
from .canvas import FigureScene, FigureView
from .widgets import PillLabel, make_button


class PreviewDialog(QDialog):
    exportRequested = Signal(str)
    copyRequested = Signal()

    def __init__(self, scene: FigureScene, caption: str, info: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("预览")
        self.setModal(True)
        avail_w, avail_h = theme.available_size(self)
        min_w = min(900, max(640, avail_w - 60))
        min_h = min(700, max(460, avail_h - 100))
        self.setMinimumSize(min_w, min_h)
        self.resize(
            max(min_w, min(1180, avail_w - 80)),
            max(min_h, min(850, avail_h - 100)),
        )
        self._scene = scene
        self._info = info

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(10)
        title = QLabel("预览")
        title.setObjectName("AppTitle")
        header.addWidget(title)
        self.status_pill = PillLabel("已组图", "ok")
        header.addWidget(self.status_pill)
        header.addStretch(1)

        self.zoom_label = QLabel("100%")
        self.zoom_label.setObjectName("Value")
        self.zoom_label.setFixedWidth(52)
        self.zoom_label.setAlignment(Qt.AlignCenter)
        fit_btn = make_button("适应窗口", ghost=True)
        minus = make_button("−", ghost=True)
        plus = make_button("+", ghost=True)
        minus.setFixedWidth(34)
        plus.setFixedWidth(34)
        header.addWidget(minus)
        header.addWidget(self.zoom_label)
        header.addWidget(plus)
        header.addWidget(fit_btn)
        root.addLayout(header)

        canvas_card = QFrame()
        canvas_card.setObjectName("Card")
        canvas_layout = QVBoxLayout(canvas_card)
        canvas_layout.setContentsMargins(1, 1, 1, 1)
        canvas_layout.setSpacing(0)
        self.view = FigureView(scene, canvas_card)
        self.view.set_read_only(True)
        self.view.setStyleSheet("background: transparent; border: none;")
        canvas_layout.addWidget(self.view)
        root.addWidget(canvas_card, 1)

        caption_card = QFrame()
        caption_card.setObjectName("Card")
        cap_layout = QVBoxLayout(caption_card)
        cap_layout.setContentsMargins(14, 11, 14, 12)
        cap_layout.setSpacing(7)
        cap_head = QHBoxLayout()
        cap_title = QLabel("图注")
        cap_title.setObjectName("SectionTitle")
        cap_head.addWidget(cap_title)
        hint = QLabel("按期刊要求单独放入正文，不烧进图片")
        hint.setObjectName("Hint")
        cap_head.addWidget(hint)
        cap_head.addStretch(1)
        self.copy_btn = make_button("复制", "copy", ghost=True)
        self.copy_btn.clicked.connect(self.copyRequested.emit)
        cap_head.addWidget(self.copy_btn)
        cap_layout.addLayout(cap_head)

        self.caption_edit = QPlainTextEdit()
        self.caption_edit.setObjectName("CaptionText")
        self.caption_edit.setReadOnly(True)
        self.caption_edit.setPlaceholderText(
            "当前没有图注：分图图注为空时不会生成"
        )
        self.caption_edit.setPlainText(caption)
        self.caption_edit.setFixedHeight(96)
        font = QFont("Times New Roman")
        font.setPointSizeF(10.5)
        self.caption_edit.setFont(font)
        cap_layout.addWidget(self.caption_edit)
        self._sync_caption_actions()
        root.addWidget(caption_card)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        self.check_label = QLabel(info)
        self.check_label.setObjectName("Hint")
        footer.addWidget(self.check_label)
        footer.addStretch(1)
        close_btn = make_button("关闭")
        copy_img_btn = make_button("复制图片", "copy", ghost=True)
        svg_btn = make_button("导出 SVG", "download")
        tiff_btn = make_button("导出 TIFF", "download")
        pdf_btn = make_button("导出 PDF", "download")
        png_btn = make_button("导出 PNG", "download", primary=True)
        close_btn.clicked.connect(self.accept)
        copy_img_btn.clicked.connect(lambda: self.exportRequested.emit("copy_image"))
        svg_btn.clicked.connect(lambda: self.exportRequested.emit("svg"))
        tiff_btn.clicked.connect(lambda: self.exportRequested.emit("tiff"))
        png_btn.clicked.connect(lambda: self.exportRequested.emit("png"))
        pdf_btn.clicked.connect(lambda: self.exportRequested.emit("pdf"))
        footer.addWidget(copy_img_btn)
        footer.addWidget(svg_btn)
        footer.addWidget(tiff_btn)
        footer.addWidget(pdf_btn)
        footer.addWidget(png_btn)
        footer.addWidget(close_btn)
        root.addLayout(footer)

        self.view.zoomChanged.connect(self._on_zoom)
        fit_btn.clicked.connect(self.view.fit_window)
        minus.clicked.connect(self.view.zoom_out)
        plus.clicked.connect(self.view.zoom_in)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._scene.clearSelection()
        QTimer.singleShot(30, self.view.fit_window)

    def _on_zoom(self, zoom: float) -> None:
        self.zoom_label.setText(f"{round(zoom * 100)}%")

    def _sync_caption_actions(self) -> None:
        has_caption = bool(self.caption_edit.toPlainText().strip())
        self.copy_btn.setEnabled(has_caption)
        self.copy_btn.setToolTip("" if has_caption else "没有可复制的图注")

    def set_caption(self, text: str) -> None:
        self.caption_edit.setPlainText(text)
        self._sync_caption_actions()

    def set_info(self, text: str) -> None:
        self.check_label.setText(text)
