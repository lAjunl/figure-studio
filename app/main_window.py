"""Main window for Figure Studio."""
from __future__ import annotations

import os
import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction, QColor, QFont, QIcon, QImage, QImageReader, QKeySequence, QPainter,
)
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QStackedWidget,
    QVBoxLayout, QWidget,
)

from . import exporter, project_io, theme
from .canvas import ArrowItem, FigureScene, FigureView, GraphicShapeItem, PanelItem
from .content import analyze_image
from .crop_dialog import CropDialog
from .graphic_arrows import SHAPE_LABELS, annotation_font
from .help_dialog import AboutDialog, HelpDialog, open_url
from .inspector import Inspector
from .layout import content_order, effective_mode, layout_panels
from .models import ArrowSettings, GraphicShape, Panel, Project
from .panel_list import PanelList, make_thumbnail
from .preview import PreviewDialog
from .version import ISSUES_URL, REPO_URL
from .widgets import (
    Card, IconButton, PillLabel, make_button,
)

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"}
IMAGE_FILTER = "图片 (*.png *.jpg *.jpeg *.tif *.tiff *.webp *.bmp)"


def load_image(path: str) -> QImage:
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    try:
        reader.setAllocationLimit(0)
    except Exception:
        pass
    return reader.read()


class _InlineEdit(QLineEdit):
    cancelled = Signal()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.cancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class _MultiInlineEdit(QPlainTextEdit):
    committed = Signal()
    cancelled = Signal()

    def text(self) -> str:
        return self.toPlainText()

    def setText(self, value: str) -> None:
        self.setPlainText(value)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.cancelled.emit()
            event.accept()
            return
        if (
            event.key() in (Qt.Key_Return, Qt.Key_Enter)
            and (event.modifiers() & Qt.ControlModifier)
        ):
            self.committed.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self.committed.emit()


def cropped_image(image: QImage, crop) -> QImage:
    if image.isNull() or not crop:
        return image
    rect = QRect(
        round(crop[0] * image.width()), round(crop[1] * image.height()),
        max(1, round(crop[2] * image.width())),
        max(1, round(crop[3] * image.height())),
    ).intersected(image.rect())
    if rect.isEmpty():
        return image
    return image.copy(rect)


def placeholder_image() -> QImage:
    image = QImage(800, 600, QImage.Format_ARGB32)
    image.fill(QColor("#F1F1F4"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing, True)
    font = QFont(theme.ui_font_family())
    font.setPointSizeF(18)
    painter.setFont(font)
    painter.setPen(QColor("#9A9AA0"))
    painter.drawText(image.rect(), Qt.AlignCenter, "图片缺失")
    painter.end()
    return image


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.project = Project()
        self.images: dict[str, QImage] = {}
        self.thumbs: dict[str, QImage] = {}
        self.composed = False
        self._rects = []
        self._layout_mode_seen = "stack"
        self._dirty = False
        self.project_path: Path | None = None
        self._sync_selection = False
        self._selected_arrow_id: str | None = None
        self._selected_shape_id: str | None = None
        self._inline_editor: _InlineEdit | None = None
        self._undo_stack: list[dict] = []
        self._redo_stack: list[dict] = []
        self._pending_undo_snapshot: dict | None = None
        self._pending_undo_tag = ""
        self._last_undo_tag = ""
        self._last_undo_time = 0.0
        self._manual_canvas_width: float | None = None
        self._shape_clipboard: list[dict] = []
        self._last_dir = str(Path.home())

        self.setWindowTitle("未命名 — Figure Studio")
        self.setWindowIcon(theme.app_icon())
        avail_w, avail_h = theme.available_size()
        min_w = min(960, max(640, avail_w - 40))
        min_h = min(600, max(480, avail_h - 80))
        self.setMinimumSize(min_w, min_h)
        self.resize(
            max(min_w, min(1440, avail_w - 80)),
            max(min_h, min(920, avail_h - 100)),
        )
        self.setAcceptDrops(True)

        self.scene = FigureScene(self)
        self.inspector = Inspector(self)
        self.panel_list = PanelList()

        self._build_ui()
        self._build_menu()
        self.inspector.bind(self.project)
        self._connect()
        self._refresh_all(fit=True)
        self._apply_compact_layout()

        self._autosave_path = (
            Path(os.environ.get("LOCALAPPDATA") or Path.home())
            / "FigureStudio"
            / "autosave.figureproj"
        )
        self._autosave_timer = QTimer(self)
        self._autosave_timer.setInterval(30_000)
        self._autosave_timer.timeout.connect(self._run_autosave)
        if not os.environ.get("FIGURESTUDIO_NO_AUTOSAVE"):
            self._autosave_timer.start()
            QTimer.singleShot(400, self._check_autosave_recovery)

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("Root")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 14, 18, 10)
        root.setSpacing(12)

        root.addLayout(self._build_header())

        body = QHBoxLayout()
        body.setSpacing(14)
        body.addWidget(self._build_left())
        body.addWidget(self._build_center(), 1)
        body.addWidget(self.inspector)
        root.addLayout(body, 1)

        self.statusBar().showMessage("准备就绪")

    def _build_header(self) -> QHBoxLayout:
        header = QHBoxLayout()
        header.setSpacing(8)

        title_col = QVBoxLayout()
        title_col.setSpacing(0)
        title = QLabel("Figure Studio")
        title.setObjectName("AppTitle")
        subtitle = QLabel("科研组图 · 按纵横比自动等高排版")
        subtitle.setObjectName("AppSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header.addLayout(title_col)
        header.addSpacing(12)

        self.gate_pill = PillLabel("等待导入", "info")
        header.addWidget(self.gate_pill)
        header.addStretch(1)

        self.import_btn = make_button("导入图片", "plus")
        self.auto_btn = make_button("自动组图", "wand", primary=True)
        self.preview_btn = make_button("预览", "eye")
        self.export_btn = make_button("导出", "download")
        for button in (self.import_btn, self.auto_btn, self.preview_btn, self.export_btn):
            button.setMinimumHeight(32)
            header.addWidget(button)
        return header

    def _build_left(self) -> QWidget:
        card = Card()
        card.setFixedWidth(278)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(8)
        title = QLabel("图片")
        title.setObjectName("SectionTitle")
        head.addWidget(title)
        self.count_label = QLabel("0")
        self.count_label.setObjectName("Value")
        head.addWidget(self.count_label)
        head.addStretch(1)
        add_btn = IconButton("plus", "导入图片")
        head.addWidget(add_btn)
        self.left_delete_btn = IconButton("trash", "移除选中的图片")
        self.left_delete_btn.setEnabled(False)
        head.addWidget(self.left_delete_btn)
        layout.addLayout(head)

        hint = QLabel(
            "拖动可调整阅读顺序；自动模式下画布拖拽交换位置，手动模式下直接移动。"
        )
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        layout.addWidget(self.panel_list, 1)
        add_btn.clicked.connect(self.import_images)
        self.left_delete_btn.clicked.connect(self._remove_selected_panel)
        return card

    def _build_center(self) -> QWidget:
        wrap = QWidget()
        layout = QVBoxLayout(wrap)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        label = QLabel("画布")
        label.setObjectName("SectionTitle")
        bar.addWidget(label)
        self.state_pill = PillLabel("未导入", "info")
        bar.addWidget(self.state_pill)
        self.undo_btn = make_button("撤销", ghost=True)
        self.redo_btn = make_button("重做", ghost=True)
        self.undo_btn.setEnabled(False)
        self.redo_btn.setEnabled(False)
        bar.addWidget(self.undo_btn)
        bar.addWidget(self.redo_btn)
        bar.addStretch(1)

        self.zoom_label = QLabel("100%")
        self.zoom_label.setObjectName("Value")
        self.zoom_label.setFixedWidth(46)
        self.zoom_label.setAlignment(Qt.AlignCenter)
        minus = make_button("−", ghost=True)
        plus = make_button("+", ghost=True)
        fit = make_button("适应宽度", ghost=True)
        for b in (minus, plus):
            b.setFixedWidth(32)
        bar.addWidget(minus)
        bar.addWidget(self.zoom_label)
        bar.addWidget(plus)
        bar.addWidget(fit)
        layout.addLayout(bar)

        card = Card()
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(1, 1, 1, 1)
        card_layout.setSpacing(0)

        self.stack = QStackedWidget()
        self.empty_page = self._build_empty_page()
        self.view_page = QWidget()
        view_layout = QVBoxLayout(self.view_page)
        view_layout.setContentsMargins(0, 0, 0, 0)
        self.view = FigureView(self.scene)
        self.view.setStyleSheet("background: transparent; border: none;")
        view_layout.addWidget(self.view)
        self.stack.addWidget(self.empty_page)
        self.stack.addWidget(self.view_page)
        card_layout.addWidget(self.stack)
        layout.addWidget(card, 1)

        self.zoom_minus_btn = minus
        self.zoom_plus_btn = plus
        self.fit_btn = fit
        return wrap

    def _build_empty_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(26, 26, 26, 26)

        zone = QFrame()
        zone.setObjectName("DropZone")
        zone.setStyleSheet(
            "QFrame#DropZone { background: #FBFBFC; border: 1.5px dashed #C9C9CE;"
            " border-radius: 14px; }"
        )
        inner = QVBoxLayout(zone)
        inner.setContentsMargins(40, 40, 40, 40)
        inner.setSpacing(10)
        inner.addStretch(1)

        icon = QLabel()
        icon.setPixmap(theme.icon("image").pixmap(QSize(54, 54)))
        icon.setAlignment(Qt.AlignCenter)
        inner.addWidget(icon)

        title = QLabel("把图片拖到这里")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 14pt; font-weight: 600; color: #1D1D1F;")
        inner.addWidget(title)

        subtitle = QLabel(
            "支持 PNG / JPG / TIFF / WebP，可一次多选\n"
            "导入后可直接自动组图；分图图注可选，填了才会生成"
        )
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setWordWrap(True)
        subtitle.setObjectName("Hint")
        subtitle.setStyleSheet("font-size: 9.5pt; color: #86868B;")
        inner.addWidget(subtitle)

        inner.addSpacing(8)
        button_row = QHBoxLayout()
        button_row.addStretch(1)
        self.empty_import_btn = make_button("选择图片", "plus", primary=True)
        button_row.addWidget(self.empty_import_btn)
        button_row.addStretch(1)
        inner.addLayout(button_row)
        inner.addStretch(1)

        layout.addWidget(zone)
        return page

    def _build_menu(self) -> None:
        menu = self.menuBar()
        file_menu = menu.addMenu("文件")

        def add(text: str, shortcut: str | None, slot):
            action = QAction(text, self)
            if shortcut:
                action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(slot)
            file_menu.addAction(action)
            return action

        add("新建工程", "Ctrl+N", self.new_project)
        add("导入图片…", "Ctrl+I", self.import_images)
        file_menu.addSeparator()
        add("打开工程…", "Ctrl+O", self.open_project)
        add("保存", "Ctrl+S", self.save_project)
        add("另存为…", "Ctrl+Shift+S", self.save_project_as)
        file_menu.addSeparator()
        add("导出 PNG…", "Ctrl+E", self.export_png)
        add("导出 TIFF…", None, self.export_tiff)
        add("导出 PDF…", None, self.export_pdf)
        add("导出 SVG…", None, self.export_svg)
        add("复制图片到剪贴板", None, self.copy_figure_image)
        add("复制图注", "Ctrl+Shift+C", self.copy_caption)
        file_menu.addSeparator()
        add("退出", "Ctrl+Q", self.close)

        edit_menu = menu.addMenu("编辑")

        def add_edit(target_menu, text: str, shortcut: str | None, slot):
            action = QAction(text, self)
            if shortcut:
                action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(slot)
            target_menu.addAction(action)
            return action

        add_edit(edit_menu, "复制选中标注", "Ctrl+C", self.copy_selected_shapes)
        add_edit(edit_menu, "粘贴（标注 / 图片）", "Ctrl+V", self.paste_clipboard_image)
        add_edit(edit_menu, "创建副本", "Ctrl+D", self.duplicate_selected_shapes)
        edit_menu.addSeparator()
        arrange_menu = edit_menu.addMenu("排列对齐")
        for label, mode in (
            ("左对齐", "left"), ("水平居中", "hcenter"), ("右对齐", "right"),
            (None, None),
            ("顶端对齐", "top"), ("垂直居中", "vcenter"), ("底端对齐", "bottom"),
            (None, None),
            ("横向等距分布", "dist_h"), ("纵向等距分布", "dist_v"),
        ):
            if label is None:
                arrange_menu.addSeparator()
                continue
            add_edit(
                arrange_menu, label, None,
                lambda checked=False, m=mode: self.align_or_distribute_selected(m),
            )

        insert_menu = menu.addMenu("插入")
        for kind, label in SHAPE_LABELS.items():
            action = QAction(label, self)
            action.triggered.connect(
                lambda checked=False, k=kind: self.add_graphic_arrow(k)
            )
            insert_menu.addAction(action)

        help_menu = menu.addMenu("帮助")
        help_action = QAction("使用帮助", self)
        help_action.setShortcut(QKeySequence("F1"))
        help_action.triggered.connect(self._help)
        help_menu.addAction(help_action)
        help_menu.addSeparator()
        repo_action = QAction("GitHub 项目主页", self)
        repo_action.triggered.connect(lambda: open_url(REPO_URL))
        help_menu.addAction(repo_action)
        issue_action = QAction("报告问题", self)
        issue_action.triggered.connect(lambda: open_url(ISSUES_URL))
        help_menu.addAction(issue_action)
        help_menu.addSeparator()
        about = QAction("关于 Figure Studio", self)
        about.triggered.connect(self._about)
        help_menu.addAction(about)

    # ------------------------------------------------------------------
    # signal wiring
    # ------------------------------------------------------------------
    def _connect(self) -> None:
        self.import_btn.clicked.connect(self.import_images)
        self.empty_import_btn.clicked.connect(self.import_images)
        self.auto_btn.clicked.connect(self.auto_compose)
        self.preview_btn.clicked.connect(self.open_preview)
        self.export_btn.clicked.connect(self._show_export_menu)
        self.fit_btn.clicked.connect(self.view.fit_width)
        self.zoom_minus_btn.clicked.connect(self.view.zoom_out)
        self.zoom_plus_btn.clicked.connect(self.view.zoom_in)
        self.undo_btn.clicked.connect(self._undo)
        self.redo_btn.clicked.connect(self._redo)

        self.panel_list.orderChanged.connect(self._on_list_order)
        self.panel_list.panelSelected.connect(self._on_list_selected)
        self.panel_list.deleteRequested.connect(self._remove_panel)
        self.scene.selectionChanged.connect(self._on_scene_selection)
        self.view.swapRequested.connect(self._on_canvas_swap)
        self.view.filesDropped.connect(self._on_files_dropped)
        self.view.arrowConnectRequested.connect(self._connect_arrow)
        self.view.arrowEditRequested.connect(self._edit_arrow_label)
        self.view.arrowDeleteRequested.connect(self._remove_arrow)
        self.view.arrowAnchorChanged.connect(self._on_arrow_anchor)
        self.view.arrowLabelOffsetChanged.connect(self._on_arrow_label_offset)
        self.view.arrowWaypointAdded.connect(self._on_arrow_waypoint_added)
        self.view.arrowWaypointMoved.connect(self._on_arrow_waypoint_moved)
        self.view.arrowWaypointRemoved.connect(self._on_arrow_waypoint_removed)
        self.view.arrowRoiChanged.connect(self._on_arrow_roi_changed)
        self.view.shapeGeometryChanged.connect(self._on_shape_geometry)
        self.view.shapeEditRequested.connect(self._edit_shape_label)
        self.view.shapeLabelOffsetChanged.connect(self._on_shape_label_offset)
        self.view.shapesBatchMoved.connect(self._on_shapes_batch_moved)
        self.view.shapeDeleteRequested.connect(self._remove_shape)
        self.view.batchDeleteRequested.connect(self._remove_batch)
        self.view.contextAlignRequested.connect(self.align_or_distribute_selected)
        self.view.nudgeRequested.connect(self._on_nudge)
        self.view.manualEditFinished.connect(self._on_manual_edit)
        self.view.undoRequested.connect(self._undo)
        self.view.redoRequested.connect(self._redo)
        self.view.handleHoverChanged.connect(self._on_handle_hint)
        self.inspector.cropRequested.connect(self._crop_panel)
        self.inspector.shapeAddRequested.connect(self.add_graphic_arrow)
        self.inspector.shapeDeleteRequested.connect(self._remove_shape)
        self.view.zoomChanged.connect(lambda z: self.zoom_label.setText(f"{round(z * 100)}%"))

        self.inspector.settingsWillChange.connect(self._on_settings_will_change)
        self.inspector.settingsChanged.connect(self._on_settings)
        self.inspector.removePanelRequested.connect(self._remove_panel)
        self.inspector.exportRequested.connect(self._on_inspector_export)
        self.inspector.exportOptionsChanged.connect(self._update_export_info)
        self.inspector.arrowAddRequested.connect(self._add_arrow)
        self.inspector.arrowRemoveRequested.connect(self._remove_arrow)
        self.inspector.convertToManualRequested.connect(self.convert_to_manual_layout)
        self.inspector.arrowResetWaypointsRequested.connect(
            lambda aid: self._on_arrow_waypoint_removed(aid, -1)
        )

    # ------------------------------------------------------------------
    # state helpers
    # ------------------------------------------------------------------
    def _refresh_all(self, fit: bool = False) -> None:
        self._refresh_list()
        self._apply_layout(fit=fit)
        self._refresh_caption()
        self._update_export_info()
        self._refresh_gate()
        self._update_title()

    def _refresh_list(self, selected_id: str | None = None) -> None:
        for panel in self.project.panels:
            if panel.id not in self.thumbs:
                image = self.images.get(panel.id)
                if image is None:
                    image = placeholder_image()
                self.thumbs[panel.id] = make_thumbnail(image)
        self.panel_list.refresh(
            self.project.panels, self.thumbs, self.project.markers(), selected_id
        )
        self.count_label.setText(str(len(self.project.panels)))
        self.inspector.refresh_arrows(self.project, select_arrow_id=self._selected_arrow_id)
        if self._selected_arrow_id is None and self.inspector.panel is not None:
            self.inspector.clear_arrow_selection()
        self._update_left_delete()

    def _apply_layout(self, fit: bool = False) -> None:
        if not self.project.panels:
            self._selected_arrow_id = None
            self._selected_shape_id = None
            self.scene.clear_panels()
            self._rects = []
            self.stack.setCurrentIndex(0)
            self._refresh_gate()
            self._update_export_info()
            return

        self.stack.setCurrentIndex(1)
        if self.composed:
            settings = self.project.layout
            mode = effective_mode(self.project.panels, settings)
        else:
            settings = replace(self.project.layout, mode="stack")
            mode = "stack"
        mode_changed = mode != self._layout_mode_seen
        self._layout_mode_seen = mode
        if mode == "manual":
            if self._manual_canvas_width is None:
                self._manual_canvas_width = settings.canvas_width_mm
            elif abs(settings.canvas_width_mm - self._manual_canvas_width) > 0.01:
                ratio = settings.canvas_width_mm / max(1e-6, self._manual_canvas_width)
                for panel in self.project.panels:
                    if panel.manual_rect:
                        panel.manual_rect = [v * ratio for v in panel.manual_rect]
                self._manual_canvas_width = settings.canvas_width_mm
        else:
            self._manual_canvas_width = None

        self._rects = layout_panels(self.project.panels, settings)
        self.view.set_margin(settings.margin_mm)
        self.view.set_canvas_width(settings.canvas_width_mm)
        self.view.set_smart_guides(
            bool(getattr(settings, "smart_guides", True))
        )
        self.view.set_allow_overlap(
            bool(getattr(settings, "allow_overlap", False))
        )
        self.view.set_manual_mode(mode == "manual")
        self._sync_selection = True
        self.scene.sync(self.project, self.images, self._rects, settings.margin_mm)
        self._sync_selection = False
        self._restore_arrow_selection()
        self.inspector.refresh_panel_header()
        self._update_layout_hint(mode)
        if fit or mode_changed:
            if mode in ("stack", "grid", "vertical", "manual"):
                QTimer.singleShot(0, self.view.fit_window)
            else:
                QTimer.singleShot(0, self.view.fit_width)
        self.panel_list.update_markers(self.project.markers())
        self._refresh_gate()
        self._refresh_caption()
        self._update_export_info()

    # ------------------------------------------------------------------
    # manual layout
    # ------------------------------------------------------------------
    def _snapshot_state(self) -> dict:
        """Capture every mutable part of the project, including images."""
        return {
            "project": self.project.to_dict(),
            "composed": bool(self.composed),
            "images": dict(self.images),
            "thumbs": dict(self.thumbs),
        }

    def _ensure_manual_rects(self) -> None:
        for index, panel in enumerate(self.project.panels):
            if panel.manual_rect:
                continue
            if index < len(self._rects):
                rect = self._rects[index]
                panel.manual_rect = [rect.x, rect.y, rect.w, rect.h]
            else:
                width = self.project.layout.canvas_width_mm
                height = width / max(0.05, panel.aspect)
                panel.manual_rect = [0.0, 0.0, width, height]

    def _push_undo(
        self,
        snapshot: dict,
        tag: str | None = None,
        coalesce: bool = False,
    ) -> None:
        if not snapshot:
            return
        if (
            snapshot.get("project") == self.project.to_dict()
            and bool(snapshot.get("composed")) == bool(self.composed)
        ):
            return
        now = time.monotonic()
        if (
            coalesce
            and tag
            and tag == self._last_undo_tag
            and now - self._last_undo_time < 0.8
        ):
            self._last_undo_time = now
            self._redo_stack.clear()
            self._update_undo_buttons()
            return
        self._undo_stack.append(snapshot)
        if len(self._undo_stack) > 50:
            self._undo_stack.pop(0)
        self._redo_stack.clear()
        self._last_undo_tag = tag or ""
        self._last_undo_time = now
        self._update_undo_buttons()

    def _resolve_manual_collisions(self, moved_id: str) -> None:
        panels = self.project.panels
        if not panels:
            return
        order = [p.id for p in panels if p.id == moved_id] + [
            p.id for p in panels if p.id != moved_id
        ]
        gap = self.project.layout.gap_mm
        rects = {p.id: list(p.manual_rect) for p in panels if p.manual_rect}
        if moved_id not in rects:
            return

        def overlap(a: list[float], b: list[float]) -> bool:
            return not (
                a[0] + a[2] <= b[0] + 1e-6
                or b[0] + b[2] <= a[0] + 1e-6
                or a[1] + a[3] <= b[1] + 1e-6
                or b[1] + b[3] <= a[1] + 1e-6
            )

        for _ in range(60):
            changed = False
            for i in range(len(order)):
                for j in range(i + 1, len(order)):
                    a = rects.get(order[i])
                    b = rects.get(order[j])
                    if a is None or b is None:
                        continue
                    if overlap(a, b):
                        b[1] = a[1] + a[3] + gap
                        changed = True
            if not changed:
                break
        for panel in panels:
            if panel.id in rects:
                panel.manual_rect = rects[panel.id]

    def _manual_moves(self) -> dict[str, tuple[float, float, float, float]]:
        margin = self.project.layout.margin_mm
        moves: dict[str, tuple[float, float, float, float]] = {}
        for item_panel in self.project.panels:
            if not item_panel.manual_rect:
                continue
            item = self.scene.panel_items.get(item_panel.id)
            if item is None:
                continue
            current = (
                item.pos().x() - margin, item.pos().y() - margin,
                item.rect.width(), item.rect.height(),
            )
            target = tuple(item_panel.manual_rect)
            if any(abs(a - b) > 0.05 for a, b in zip(current, target)):
                moves[item_panel.id] = target
        return moves

    def _on_manual_edit(
        self, panel_id: str, x: float, y: float, w: float, h: float
    ) -> None:
        if not self.composed or self.project.layout.mode != "manual":
            return
        panel = next((p for p in self.project.panels if p.id == panel_id), None)
        if panel is None:
            return
        self._ensure_manual_rects()
        snapshot = self._snapshot_state()
        panel.manual_rect = [x, y, w, h]
        allow_ov = bool(getattr(self.project.layout, "allow_overlap", False))
        if not allow_ov:
            self._resolve_manual_collisions(panel_id)
        self._push_undo(snapshot)

        moves = self._manual_moves()
        self._set_dirty(True)
        if moves:
            self.view.animate_geometry(
                moves, 180, done=lambda: self._apply_layout(fit=False)
            )
        else:
            self._apply_layout(fit=False)
        msg = "手动布局已更新（允许重叠插图）" if allow_ov else "手动布局已更新，其他图片自动让位"
        self.statusBar().showMessage(msg, 3000)

    def convert_to_manual_layout(self) -> bool:
        if not self.project.panels:
            self.statusBar().showMessage("请先导入图片", 2500)
            return False
        if self.project.layout.mode == "manual" and self.composed:
            return False
        if not self._rects:
            self._rects = layout_panels(self.project.panels, self.project.layout)
        snapshot = self._snapshot_state()
        self.composed = True
        self.project.composed = True
        for panel, rect in zip(self.project.panels, self._rects):
            panel.manual_rect = [round(rect.x, 2), round(rect.y, 2), round(rect.w, 2), round(rect.h, 2)]
        self.project.layout.mode = "manual"
        self._push_undo(snapshot)
        self._set_dirty(True)
        self.inspector.bind(self.project)
        self._apply_layout(fit=False)
        self.statusBar().showMessage("已转为手动布局（保留当前位置），Ctrl+Z 可还原", 4000)
        return True

    def _crop_panel(self, panel_id: str) -> None:
        panel = next((p for p in self.project.panels if p.id == panel_id), None)
        image = self.images.get(panel_id)
        if panel is None or image is None or image.isNull():
            return
        dialog = CropDialog(image, panel.crop, self)
        if dialog.exec() != QDialog.Accepted:
            return
        self._apply_crop(panel_id, dialog.crop())

    def _apply_crop(self, panel_id: str, crop: list[float] | None) -> None:
        panel = next((p for p in self.project.panels if p.id == panel_id), None)
        if panel is None:
            return
        new_crop = list(crop) if crop else None
        if new_crop == panel.crop:
            return
        image = self.images.get(panel_id)
        snapshot = self._snapshot_state()
        panel.crop = new_crop
        if image is not None and not image.isNull():
            panel.detected_kind = analyze_image(cropped_image(image, panel.crop_rect))
        self._push_undo(snapshot)
        self._set_dirty(True)

        manual_locked = (
            self.composed
            and self.project.layout.mode == "manual"
            and panel.manual_rect
            and panel.aspect_locked
        )
        if manual_locked:
            self._ensure_manual_rects()
            x, y, w, _h = panel.manual_rect
            panel.manual_rect = [x, y, w, w / max(0.05, panel.aspect)]
            self._resolve_manual_collisions(panel_id)
            moves = self._manual_moves()
            if moves:
                self.view.animate_geometry(
                    moves, 180, done=lambda: self._apply_layout(fit=False)
                )
            else:
                self._apply_layout(fit=False)
        else:
            self._apply_layout(fit=False)
        self.statusBar().showMessage("已应用裁剪", 3000)

    def _restore_state(self, snapshot: dict) -> None:
        if self._inline_editor is not None:
            self._inline_editor.deleteLater()
            self._inline_editor = None
        self.project = Project.from_dict(snapshot.get("project", {}))
        self.composed = bool(snapshot.get("composed", self.project.composed))
        self.project.composed = self.composed
        self.images = dict(snapshot.get("images", {}))
        self.thumbs = dict(snapshot.get("thumbs", {}))
        self._selected_arrow_id = None
        self._selected_shape_id = None
        self._pending_undo_snapshot = None
        self._pending_undo_tag = ""
        self.inspector.bind(self.project)
        self.inspector.set_selected_panel(None)
        self.inspector.clear_arrow_selection()
        self.inspector.clear_shape_selection()
        self.scene.clear_panels()
        self._refresh_list()
        self._apply_layout(fit=False)
        self._refresh_caption()
        self._update_export_info()
        self._refresh_gate()
        self._update_title()

    def _undo(self) -> None:
        if not self._undo_stack or self.view._animating:
            return
        current = self._snapshot_state()
        snapshot = self._undo_stack.pop()
        self._redo_stack.append(current)
        self._restore_state(snapshot)
        self._last_undo_tag = ""
        self._last_undo_time = 0.0
        self._set_dirty(True)
        self._update_undo_buttons()
        self.statusBar().showMessage("已撤销", 2500)

    def _redo(self) -> None:
        if not self._redo_stack or self.view._animating:
            return
        current = self._snapshot_state()
        snapshot = self._redo_stack.pop()
        self._undo_stack.append(current)
        self._restore_state(snapshot)
        self._last_undo_tag = ""
        self._last_undo_time = 0.0
        self._set_dirty(True)
        self._update_undo_buttons()
        self.statusBar().showMessage("已重做", 2500)

    def _update_undo_buttons(self) -> None:
        if hasattr(self, "undo_btn"):
            self.undo_btn.setEnabled(bool(self._undo_stack))
            self.redo_btn.setEnabled(bool(self._redo_stack))

    def _resync(self) -> None:
        """Re-render label/border changes without recomputing the layout."""
        if not self.project.panels or not self._rects:
            return
        self._sync_selection = True
        self.scene.sync(
            self.project, self.images, self._rects, self.project.layout.margin_mm
        )
        self._sync_selection = False
        self._restore_arrow_selection()
        self._update_export_info()

    def _update_layout_hint(self, mode: str) -> None:
        layout = self.project.layout
        if not self.composed:
            self.inspector.set_layout_hint(
                "草稿：点击「自动组图」按当前设置排版；分图图注可留空"
            )
            return
        narrow = ""
        if self._rects:
            min_w = min(r.w for r in self._rects)
            if min_w < 30.0:
                narrow = f"；有分图仅 {min_w:.0f} mm 宽，可切纵向排列"
        if layout.mode == "auto":
            names = {
                "smart": "横向智能", "vertical": "纵向排列",
                "grid": "固定网格", "content": "内容感知",
            }
            limit = f"（限高 {layout.auto_max_height_mm:.0f} mm）" if mode == "smart" else ""
            detail = "（主图 + 示意图成组）" if mode == "content" else ""
            self.inspector.set_layout_hint(
                f"自动选择：{names.get(mode, mode)}{detail}{limit}{narrow}"
            )
        elif layout.mode == "vertical":
            self.inspector.set_layout_hint(
                f"纵向排列：每图单独一行，最高 {layout.vertical_max_height_mm:.0f} mm，"
                "超出则等比缩小并居中"
            )
        elif layout.mode == "smart":
            self.inspector.set_layout_hint(
                f"横向智能：等高行排列，每行最多 {layout.max_per_row} 张{narrow}"
            )
        elif layout.mode == "grid":
            self.inspector.set_layout_hint("固定网格：单元格等宽，按完整显示或裁切填满")
        elif layout.mode == "manual":
            self.inspector.set_layout_hint(
                "手动布局：拖动图片移动，四角缩放；拖动时自动吸附，松手后其他图让位"
            )

    def _refresh_gate(self) -> None:
        n = len(self.project.panels)
        missing = self.project.missing_caption_count()
        if n == 0:
            self.gate_pill.setText("等待导入")
            self.gate_pill.set_kind("info")
            self.state_pill.setText("未导入")
            self.state_pill.set_kind("info")
            self.auto_btn.setEnabled(False)
            self.preview_btn.setEnabled(False)
            self.export_btn.setEnabled(False)
            self.inspector.set_export_enabled(False)
            self.auto_btn.setToolTip("请先导入图片")
            self.preview_btn.setToolTip("请先导入图片")
            self.export_btn.setToolTip("请先导入图片")
            return

        if missing:
            self.gate_pill.setText(f"图注 {n - missing}/{n}（可选）")
            self.gate_pill.set_kind("info")
        else:
            self.gate_pill.setText("图注齐全")
            self.gate_pill.set_kind("ok")

        self.auto_btn.setEnabled(True)
        self.auto_btn.setToolTip("按图片纵横比自动排版；未填分图图注会自动跳过")
        ready = bool(self.composed)
        self.preview_btn.setEnabled(ready)
        self.export_btn.setEnabled(ready)
        self.preview_btn.setToolTip("" if ready else "请先自动组图")
        self.export_btn.setToolTip("" if ready else "请先自动组图")
        self.inspector.set_export_enabled(ready)
        self.state_pill.setText("已组图" if self.composed else "草稿")
        self.state_pill.set_kind("ok" if self.composed else "warn")

    def _refresh_caption(self) -> None:
        self.inspector.set_caption_preview(self.project.caption_text())

    def _update_export_info(self) -> None:
        if not self.project.panels:
            self.inspector.set_export_info("")
            return
        rect = self.scene.content_rect()
        dpi = self.inspector.export_dpi()
        px_w = round(rect.width() / 25.4 * dpi)
        px_h = round(rect.height() / 25.4 * dpi)
        prefix = "" if self.composed else "草稿布局\n"
        self.inspector.set_export_info(
            f"{prefix}图形 {rect.width():.1f} × {rect.height():.1f} mm\n"
            f"PNG 约 {px_w} × {px_h} px（{dpi} dpi）"
        )

    def _set_dirty(self, value: bool = True) -> None:
        self._dirty = value
        self._update_title()

    def _update_title(self) -> None:
        name = self.project_path.name if self.project_path else "未命名"
        star = " *" if self._dirty else ""
        self.setWindowTitle(f"{name}{star} — Figure Studio")

    # ------------------------------------------------------------------
    # import
    # ------------------------------------------------------------------
    def import_images(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择图片", self._last_dir, IMAGE_FILTER
        )
        if paths:
            self._last_dir = str(Path(paths[0]).parent)
            self._add_paths(paths)

    def _on_files_dropped(self, paths: list[str]) -> None:
        proj_files = [p for p in paths if Path(p).suffix.lower() == ".figureproj"]
        if proj_files:
            if self._confirm_discard():
                self.load_project_file(proj_files[0])
            return
        images = [p for p in paths if Path(p).suffix.lower() in IMAGE_EXTS]
        if images:
            self._add_paths(images)

    def paste_clipboard_image(self) -> bool:
        focus = QApplication.focusWidget()
        if isinstance(focus, (QLineEdit,)) or (
            focus is not None and focus.inherits("QPlainTextEdit")
        ):
            # Let text inputs handle their own Ctrl+V paste.
            return False
        image = QApplication.clipboard().image()
        if image.isNull() and self._shape_clipboard:
            return self.paste_shapes()
        if image.isNull():
            self.statusBar().showMessage("剪贴板中没有图片或已复制的标注", 2500)
            return False
        paste_dir = self._autosave_path.parent / "pasted"
        paste_dir.mkdir(parents=True, exist_ok=True)
        path = paste_dir / f"pasted_{int(time.time() * 1000)}.png"
        if not image.save(str(path), "PNG"):
            self.statusBar().showMessage("无法保存剪贴板图片", 3000)
            return False
        self._add_paths([str(path)])
        self.statusBar().showMessage("已从剪贴板粘贴图片", 3000)
        return True

    def copy_selected_shapes(self) -> int:
        focus = QApplication.focusWidget()
        if isinstance(focus, (QLineEdit,)) or (
            focus is not None and focus.inherits("QPlainTextEdit")
        ):
            if hasattr(focus, "copy"):
                focus.copy()
            return 0
        from dataclasses import asdict
        selected_ids = {
            i.settings.id for i in self.scene.selectedItems()
            if isinstance(i, GraphicShapeItem)
        }
        if not selected_ids:
            return 0
        self._shape_clipboard = [
            asdict(s) for s in self.project.shapes if s.id in selected_ids
        ]
        # Clear any stale clipboard image? No, only inform user.
        self.statusBar().showMessage(f"已复制 {len(self._shape_clipboard)} 个标注", 2500)
        return len(self._shape_clipboard)

    def paste_shapes(self, offset_mm: float = 4.0) -> bool:
        if not self._shape_clipboard:
            return False
        import uuid
        snapshot = self._snapshot_state()
        new_ids: list[str] = []
        for raw in self._shape_clipboard:
            data = dict(raw)
            data["id"] = uuid.uuid4().hex[:8]
            data["x"] = float(data.get("x", 0.0)) + offset_mm
            data["y"] = float(data.get("y", 0.0)) + offset_mm
            shape = GraphicShape(**data)
            self.project.shapes.append(shape)
            new_ids.append(shape.id)
        self._push_undo(snapshot)
        self._set_dirty(True)
        self._resync()
        self._sync_selection = True
        self.scene.clearSelection()
        for sid in new_ids:
            if sid in self.scene.shape_items:
                self.scene.shape_items[sid].setSelected(True)
        self._sync_selection = False
        self._on_scene_selection()
        self.statusBar().showMessage(f"已粘贴 {len(new_ids)} 个标注", 2500)
        return True

    def duplicate_selected_shapes(self) -> bool:
        if self.copy_selected_shapes() <= 0:
            return False
        return self.paste_shapes(offset_mm=4.0)

    def _on_shapes_batch_moved(self, moves: list[tuple[str, float, float]]) -> None:
        if not moves:
            return
        by_id = {s.id: s for s in self.project.shapes}
        changed = any(
            sid in by_id and (abs(by_id[sid].x - nx) > 1e-6 or abs(by_id[sid].y - ny) > 1e-6)
            for sid, nx, ny in moves
        )
        if not changed:
            return
        snapshot = self._snapshot_state()
        for sid, nx, ny in moves:
            if sid in by_id:
                by_id[sid].x = nx
                by_id[sid].y = ny
        self._push_undo(snapshot)
        self._set_dirty(True)
        self._resync()
        self._sync_selection = True
        self.scene.clearSelection()
        for sid, _nx, _ny in moves:
            if sid in self.scene.shape_items:
                self.scene.shape_items[sid].setSelected(True)
        self._sync_selection = False
        self.statusBar().showMessage(f"已移动 {len(moves)} 个标注", 2500)

    def _remove_batch(self, shape_ids: list[str], arrow_ids: list[str]) -> None:
        s_set = set(shape_ids)
        a_set = set(arrow_ids)
        if not s_set and not a_set:
            return
        snapshot = self._snapshot_state()
        self.project.shapes = [s for s in self.project.shapes if s.id not in s_set]
        self.project.arrows = [a for a in self.project.arrows if a.id not in a_set]
        self._selected_shape_id = None
        self._selected_arrow_id = None
        self._push_undo(snapshot)
        self._set_dirty(True)
        self.inspector.clear_shape_selection()
        self.inspector.clear_arrow_selection()
        self.inspector.refresh_arrows(self.project)
        self._resync()
        self.statusBar().showMessage(f"已删除 {len(s_set) + len(a_set)} 个标注", 3000)

    def align_or_distribute_selected(self, mode: str) -> bool:
        selected = self.scene.selectedItems()
        shapes = [i.settings for i in selected if isinstance(i, GraphicShapeItem)]
        panels = [i.panel for i in selected if isinstance(i, PanelItem)]
        if len(shapes) >= 2:
            items = shapes
            is_shape = True
        elif len(panels) >= 2 and self.project.layout.mode == "manual":
            items = [p for p in panels if p.manual_rect and len(p.manual_rect) == 4]
            is_shape = False
        else:
            self.statusBar().showMessage("请先选中至少 2 个标注（或手动模式下至少 2 张图片）", 3000)
            return False

        is_dist = mode in ("dist_h", "dist_v")
        if is_dist and len(items) < 3:
            self.statusBar().showMessage("等距分布至少需要选中 3 个对象", 3000)
            return False

        def get_rect(obj) -> list[float]:
            return [obj.x, obj.y, obj.w, obj.h] if is_shape else list(obj.manual_rect)

        def set_pos(obj, x: float, y: float) -> None:
            if is_shape:
                obj.x, obj.y = round(x, 2), round(y, 2)
            else:
                obj.manual_rect[0], obj.manual_rect[1] = round(x, 2), round(y, 2)

        rects = [(obj, get_rect(obj)) for obj in items]
        snapshot = self._snapshot_state()
        if mode == "left":
            target = min(r[0] for _, r in rects)
            for obj, r in rects:
                set_pos(obj, target, r[1])
        elif mode == "right":
            target = max(r[0] + r[2] for _, r in rects)
            for obj, r in rects:
                set_pos(obj, target - r[2], r[1])
        elif mode == "hcenter":
            min_x = min(r[0] for _, r in rects)
            max_x = max(r[0] + r[2] for _, r in rects)
            center = (min_x + max_x) / 2.0
            for obj, r in rects:
                set_pos(obj, center - r[2] / 2.0, r[1])
        elif mode == "top":
            target = min(r[1] for _, r in rects)
            for obj, r in rects:
                set_pos(obj, r[0], target)
        elif mode == "bottom":
            target = max(r[1] + r[3] for _, r in rects)
            for obj, r in rects:
                set_pos(obj, r[0], target - r[3])
        elif mode == "vcenter":
            min_y = min(r[1] for _, r in rects)
            max_y = max(r[1] + r[3] for _, r in rects)
            center = (min_y + max_y) / 2.0
            for obj, r in rects:
                set_pos(obj, r[0], center - r[3] / 2.0)
        elif mode == "dist_h":
            ordered = sorted(rects, key=lambda pair: pair[1][0])
            total_w = sum(r[2] for _, r in ordered)
            span = (ordered[-1][1][0] + ordered[-1][1][2]) - ordered[0][1][0]
            gap = (span - total_w) / max(1, len(ordered) - 1)
            cursor = ordered[0][1][0]
            for obj, r in ordered:
                set_pos(obj, cursor, r[1])
                cursor += r[2] + gap
        elif mode == "dist_v":
            ordered = sorted(rects, key=lambda pair: pair[1][1])
            total_h = sum(r[3] for _, r in ordered)
            span = (ordered[-1][1][1] + ordered[-1][1][3]) - ordered[0][1][1]
            gap = (span - total_h) / max(1, len(ordered) - 1)
            cursor = ordered[0][1][1]
            for obj, r in ordered:
                set_pos(obj, r[0], cursor)
                cursor += r[3] + gap
        else:
            return False

        self._push_undo(snapshot)
        self._set_dirty(True)
        if is_shape:
            self._resync()
        else:
            self._apply_layout(fit=False)
        self._sync_selection = True
        self.scene.clearSelection()
        if is_shape:
            for obj in items:
                if obj.id in self.scene.shape_items:
                    self.scene.shape_items[obj.id].setSelected(True)
        else:
            for obj in items:
                if obj.id in self.scene.panel_items:
                    self.scene.panel_items[obj.id].setSelected(True)
        self._sync_selection = False
        self.statusBar().showMessage(f"已排列 {len(items)} 个对象", 2500)
        return True

    def _add_paths(self, paths: list[str]) -> None:
        added: list[Panel] = []
        failed: list[str] = []
        snapshot = self._snapshot_state()
        for path in paths:
            image = load_image(path)
            if image.isNull():
                failed.append(Path(path).name)
                continue
            panel = Panel(
                path=str(Path(path).resolve()),
                width_px=image.width(),
                height_px=image.height(),
                detected_kind=analyze_image(image),
            )
            self.project.panels.append(panel)
            self.images[panel.id] = image
            self.thumbs[panel.id] = make_thumbnail(image)
            added.append(panel)

        if added:
            self._push_undo(snapshot)
            self.composed = False
            self.project.composed = False
            self._set_dirty(True)
            selected = added[-1].id
            self._refresh_list(selected)
            self._apply_layout(fit=True)
            self._select_scene_panel(selected)
            self.statusBar().showMessage(
                f"已导入 {len(added)} 张图片；可直接自动组图，填写图注后会生成整图图注",
                5000,
            )

        if failed:
            QMessageBox.warning(
                self, "部分图片无法读取", "以下文件无法作为图片打开：\n" + "\n".join(failed)
            )

    # ------------------------------------------------------------------
    # compose / settings
    # ------------------------------------------------------------------
    def auto_compose(self) -> None:
        if not self.project.panels:
            return
        snapshot = self._snapshot_state()
        missing = self.project.missing_caption_count()

        # Content-aware layouts read best when the list order is the spatial
        # reading order (hero pair first, then the chart rows).
        if self.project.layout.mode in ("auto", "content"):
            if effective_mode(self.project.panels, self.project.layout) == "content":
                ordered = content_order(self.project.panels)
                if [p.id for p in ordered] != [p.id for p in self.project.panels]:
                    selected = self.inspector.panel.id if self.inspector.panel else None
                    self.project.panels = ordered
                    self._refresh_list(selected)

        self.composed = True
        self.project.composed = True
        self._push_undo(snapshot)
        self._apply_layout(fit=True)
        self._set_dirty(True)
        message = "已按图片纵横比完成自动组图"
        if missing:
            message += f"；{missing} 张图注未填，图注中将跳过"
        self.statusBar().showMessage(message, 5000)

    def _on_settings_will_change(self, section: str) -> None:
        if self._pending_undo_snapshot is not None:
            return
        ident = ""
        if section == "shape" and self.inspector.shape is not None:
            ident = self.inspector.shape.id
        elif section == "arrows" and self.inspector.arrow is not None:
            ident = self.inspector.arrow.id
        elif section.startswith("panel") and self.inspector.panel is not None:
            ident = self.inspector.panel.id
        self._pending_undo_snapshot = self._snapshot_state()
        self._pending_undo_tag = f"{section}:{ident}" if ident else section

    def _on_settings(self, section: str) -> None:
        if section == "layout":
            if (
                self.project.layout.mode == "manual"
                and self.project.panels
                and not self.composed
            ):
                # Entering manual layout is itself a composed layout.  Without
                # this, a draft (e.g. imported with optional captions) would
                # ignore the manual mode and its push animation.
                self.composed = True
                self.project.composed = True
            if self.project.layout.mode == "manual" and self._rects:
                if not any(p.manual_rect for p in self.project.panels):
                    for panel, rect in zip(self.project.panels, self._rects):
                        panel.manual_rect = [rect.x, rect.y, rect.w, rect.h]
            self._apply_layout(fit=False)
        elif section in ("labels", "border"):
            self._resync()
            self.panel_list.update_markers(self.project.markers())
            self.inspector.refresh_arrows(self.project)
            self._refresh_caption()
        elif section == "arrows":
            self._resync()
        elif section == "caption":
            self._refresh_caption()
        elif section == "panel":
            if self.inspector.panel is not None:
                self.panel_list.update_status(
                    self.inspector.panel.id, self.inspector.panel.has_caption
                )
                self.panel_list.update_markers(self.project.markers())
                self.inspector.refresh_arrows(self.project)
                self._refresh_gate()
                self._refresh_caption()
                self._resync()
        elif section == "panel_layout":
            if self.composed:
                self._apply_layout(fit=False)
            self._refresh_gate()
        elif section == "panel_content":
            if self.composed:
                self._apply_layout(fit=False)
            else:
                self._refresh_caption()
        elif section == "panel_labels":
            self._resync()
            self.panel_list.update_markers(self.project.markers())
        elif section == "panel_manual":
            if self.composed and self.project.layout.mode == "manual":
                self._apply_layout(fit=False)
        elif section == "shape":
            self._resync()
        snapshot = self._pending_undo_snapshot
        tag = self._pending_undo_tag
        self._pending_undo_snapshot = None
        self._pending_undo_tag = ""
        if snapshot is not None:
            self._push_undo(snapshot, tag=f"settings:{tag or section}", coalesce=True)
        self._set_dirty(True)

    # ------------------------------------------------------------------
    # selection
    # ------------------------------------------------------------------
    def _on_scene_selection(self) -> None:
        if self._sync_selection:
            return
        selected_items = self.scene.selectedItems()
        selected_shapes = [i for i in selected_items if isinstance(i, GraphicShapeItem)]
        selected_panels = [i for i in selected_items if isinstance(i, PanelItem)]
        if len(selected_shapes) > 1:
            self.statusBar().showMessage(
                f"已选中 {len(selected_shapes)} 个标注：可整体拖动、右键对齐/分布、Ctrl+D 创建副本或 Delete 删除",
                5000,
            )
        elif len(selected_panels) > 1 and self.project.layout.mode == "manual":
            self.statusBar().showMessage(
                f"已选中 {len(selected_panels)} 张图片：右键可批量对齐或等距分布",
                5000,
            )
        panel = None
        arrow = None
        shape = None
        for item in self.scene.selectedItems():
            if isinstance(item, PanelItem):
                panel = item.panel
            elif isinstance(item, ArrowItem):
                arrow = item.settings
            elif isinstance(item, GraphicShapeItem):
                shape = item.settings
        self._sync_selection = True
        if shape is not None:
            self._selected_shape_id = shape.id
            self._selected_arrow_id = None
            self.inspector.set_selected_panel(None)
            self.inspector.clear_arrow_selection()
            self.inspector.select_shape(shape, reveal=True)
            self.panel_list.clearSelection()
        elif arrow is not None:
            self._selected_shape_id = None
            self._selected_arrow_id = arrow.id
            self.inspector.set_selected_panel(None)
            self.inspector.clear_shape_selection()
            self.inspector.select_arrow(arrow.id, reveal=True)
            self.panel_list.clearSelection()
        else:
            self._selected_shape_id = None
            self._selected_arrow_id = None
            self.inspector.clear_shape_selection()
            self.inspector.set_selected_panel(panel, reveal=panel is not None)
            self.inspector.clear_arrow_selection()
            if panel is not None:
                self.panel_list.select_panel(panel.id)
            else:
                self.panel_list.clearSelection()
        self._sync_selection = False
        self._update_left_delete()

    def _on_list_selected(self, panel_id: str) -> None:
        if self._sync_selection:
            return
        item = self.scene.panel_items.get(panel_id)
        if item is None:
            return
        self._selected_arrow_id = None
        self._selected_shape_id = None
        self._sync_selection = True
        self.scene.clearSelection()
        item.setSelected(True)
        self._sync_selection = False
        self.inspector.set_selected_panel(item.panel, reveal=True)
        self.inspector.clear_arrow_selection()
        self.inspector.clear_shape_selection()
        self.view.ensureVisible(item, 40, 40)
        self._update_left_delete()

    def _select_scene_panel(self, panel_id: str) -> None:
        item = self.scene.panel_items.get(panel_id)
        if item is None:
            return
        self._selected_arrow_id = None
        self._selected_shape_id = None
        self._sync_selection = True
        self.scene.clearSelection()
        item.setSelected(True)
        self.panel_list.select_panel(panel_id)
        self._sync_selection = False
        self.inspector.set_selected_panel(item.panel, reveal=True)
        self.inspector.clear_arrow_selection()
        self.inspector.clear_shape_selection()
        self.view.ensureVisible(item, 40, 40)
        self._update_left_delete()

    def _arrow_item(self, arrow_id: str) -> ArrowItem | None:
        for item in self.scene.arrow_items:
            if item.settings.id == arrow_id:
                return item
        return None

    def _select_scene_arrow(self, arrow_id: str) -> None:
        item = self._arrow_item(arrow_id)
        if item is None:
            return
        self._selected_arrow_id = arrow_id
        self._selected_shape_id = None
        self._sync_selection = True
        self.scene.clearSelection()
        item.setSelected(True)
        self._sync_selection = False
        self.panel_list.clearSelection()
        self.inspector.set_selected_panel(None)
        self.inspector.clear_shape_selection()
        self.inspector.select_arrow(arrow_id, reveal=True)
        self._update_left_delete()

    def _select_scene_shape(self, shape_id: str) -> None:
        item = self.scene.shape_items.get(shape_id)
        if item is None:
            return
        self._selected_shape_id = shape_id
        self._selected_arrow_id = None
        self._sync_selection = True
        self.scene.clearSelection()
        item.setSelected(True)
        self._sync_selection = False
        self.panel_list.clearSelection()
        self.inspector.set_selected_panel(None)
        self.inspector.clear_arrow_selection()
        self.inspector.select_shape(item.settings, reveal=True)
        self._update_left_delete()

    def _restore_arrow_selection(self) -> None:
        if not self._selected_arrow_id:
            return
        item = self._arrow_item(self._selected_arrow_id)
        if item is None:
            self._selected_arrow_id = None
            return
        self._sync_selection = True
        self.scene.clearSelection()
        item.setSelected(True)
        self._sync_selection = False
        self.inspector.clear_shape_selection()
        self.inspector.select_arrow(self._selected_arrow_id)

    def _on_handle_hint(self, text: str) -> None:
        if text:
            self.statusBar().showMessage(text, 0)
        else:
            self.statusBar().clearMessage()

    def _update_left_delete(self) -> None:
        if hasattr(self, "left_delete_btn"):
            self.left_delete_btn.setEnabled(self.inspector.panel is not None)

    def _remove_selected_panel(self) -> None:
        if self.inspector.panel is not None:
            self._remove_panel(self.inspector.panel.id)

    # ------------------------------------------------------------------
    # reorder / remove
    # ------------------------------------------------------------------
    def _on_list_order(self, ids: list[str]) -> None:
        by_id = {p.id: p for p in self.project.panels}
        if set(ids) != set(by_id):
            return
        snapshot = self._snapshot_state()
        self.project.panels = [by_id[i] for i in ids]
        self._push_undo(snapshot)
        self._apply_layout(fit=False)
        self.inspector.refresh_arrows(self.project)
        self._set_dirty(True)
        self.statusBar().showMessage("顺序已更新", 2500)

    def _on_canvas_swap(self, id_a: str, id_b: str) -> None:
        panels = self.project.panels
        index = {p.id: i for i, p in enumerate(panels)}
        if id_a not in index or id_b not in index:
            return
        ia, ib = index[id_a], index[id_b]
        snapshot = self._snapshot_state()
        panels[ia], panels[ib] = panels[ib], panels[ia]
        self._push_undo(snapshot)
        selected = self.inspector.panel.id if self.inspector.panel else None
        self._apply_layout(fit=False)
        self._refresh_list(selected)
        if selected:
            self._select_scene_panel(selected)
        self._set_dirty(True)
        self.statusBar().showMessage("已交换两张图片的位置", 2500)

    def _add_arrow(self, from_id: str, to_id: str) -> None:
        self._create_arrow(from_id, to_id, "auto", "auto")

    def _connect_arrow(
        self, from_id: str, to_id: str, from_side: str, to_side: str
    ) -> None:
        self._create_arrow(from_id, to_id, from_side, to_side)

    def _create_arrow(
        self, from_id: str, to_id: str, from_side: str, to_side: str
    ) -> None:
        if not from_id or not to_id or from_id == to_id:
            return
        for arrow in self.project.arrows:
            if arrow.from_panel == from_id and arrow.to_panel == to_id:
                self._selected_arrow_id = arrow.id
                self.inspector.refresh_arrows(
                    self.project, select_arrow_id=arrow.id
                )
                self._select_scene_arrow(arrow.id)
                self.statusBar().showMessage("这两张图之间已经有箭头了", 3000)
                return
        snapshot = self._snapshot_state()
        arrow = ArrowSettings(
            from_panel=from_id, to_panel=to_id,
            from_side=from_side, to_side=to_side,
        )
        self.project.arrows.append(arrow)
        self._push_undo(snapshot)
        self._selected_arrow_id = arrow.id
        self.inspector.refresh_arrows(self.project, select_arrow_id=arrow.id)
        if self._rects:
            self._resync()
        else:
            self._apply_layout(fit=False)
        self._select_scene_arrow(arrow.id)
        self._set_dirty(True)
        self.statusBar().showMessage("已添加箭头，可拖动圆点或双击线条修改", 4000)

    def _edit_arrow_label(self, arrow_id: str) -> None:
        item = self._arrow_item(arrow_id)
        if item is None:
            return
        arrow = item.settings
        target = getattr(item, "_edit_label_target", "primary")
        item._edit_label_target = "primary"
        is_secondary = target == "secondary"
        current_text = arrow.label_secondary if is_secondary else arrow.label
        if self._inline_editor is not None:
            self._inline_editor.deleteLater()
            self._inline_editor = None

        editor = _InlineEdit(self.view.viewport())
        font = annotation_font(
            getattr(arrow, "label_font_family", "Times New Roman")
        )
        font.setPointSizeF(max(5.0, arrow.label_font_size_pt))
        font.setBold(arrow.label_bold)
        font.setItalic(arrow.label_italic)
        editor.setFont(font)
        editor.setText(current_text)
        editor.setPlaceholderText("下方箭头文字" if is_secondary else "箭头文字")
        editor.setStyleSheet(
            "QLineEdit { background: #FFFFFF; border: 1.5px solid #0071E3;"
            f" border-radius: 5px; padding: 2px 5px; color: {arrow.label_color}; }}"
        )
        width = max(90, min(360, editor.fontMetrics().horizontalAdvance(current_text) + 46))
        editor.setFixedSize(width, 30)

        has_label = item._has_label2 if is_secondary else item._has_label
        anchor = (
            (item._label2_box if is_secondary else item._label_box).center()
            if has_label
            else item._path.pointAtPercent(0.5)
        )
        point = self.view.mapFromScene(anchor)
        editor.move(
            max(4, point.x() - width // 2),
            max(4, point.y() - (15 if has_label else (0 if is_secondary else 30))),
        )
        editor.selectAll()
        editor.show()
        editor.setFocus()
        self._inline_editor = editor
        done = [False]

        def finish(commit: bool) -> None:
            if done[0]:
                return
            done[0] = True
            if commit:
                snapshot = self._snapshot_state()
                if is_secondary:
                    arrow.label_secondary = editor.text().strip()
                else:
                    arrow.label = editor.text().strip()
                self._push_undo(snapshot)
                self._set_dirty(True)
            editor.hide()
            editor.deleteLater()
            self._inline_editor = None
            self.view.setFocus()
            if commit:
                self._resync()
                self.inspector.select_arrow(arrow_id)
                self._restore_arrow_selection()

        editor.editingFinished.connect(lambda: finish(True))
        editor.cancelled.connect(lambda: finish(False))

    def _on_arrow_anchor(
        self, arrow_id: str, endpoint: str, side: str, t: float
    ) -> None:
        arrow = next((a for a in self.project.arrows if a.id == arrow_id), None)
        if arrow is None:
            return
        old_side = arrow.from_side if endpoint == "from" else arrow.to_side
        old_t = arrow.from_t if endpoint == "from" else arrow.to_t
        if old_side == side and abs(old_t - t) < 1e-6:
            return
        snapshot = self._snapshot_state()
        if endpoint == "from":
            arrow.from_side = side
            arrow.from_t = max(0.0, min(1.0, float(t)))
        else:
            arrow.to_side = side
            arrow.to_t = max(0.0, min(1.0, float(t)))
        self._push_undo(snapshot)
        self._set_dirty(True)
        self.inspector.refresh_arrows(self.project, select_arrow_id=arrow_id)
        self._resync()
        self._select_scene_arrow(arrow_id)
        self.statusBar().showMessage("箭头锚点已更新", 3000)

    def _on_arrow_waypoint_added(
        self, arrow_id: str, index: int, x_mm: float, y_mm: float
    ) -> None:
        arrow = next((a for a in self.project.arrows if a.id == arrow_id), None)
        if arrow is None:
            return
        snapshot = self._snapshot_state()
        wps = [list(p) for p in (getattr(arrow, "waypoints", None) or [])]
        idx = max(0, min(len(wps), int(index)))
        wps.insert(idx, [round(float(x_mm), 2), round(float(y_mm), 2)])
        arrow.waypoints = wps
        self._push_undo(snapshot)
        self._set_dirty(True)
        self._resync()
        self._select_scene_arrow(arrow_id)
        self.statusBar().showMessage("已添加箭头拐点（可拖动调整，右键可删除或重置）", 3500)

    def _on_arrow_waypoint_moved(
        self, arrow_id: str, index: int, x_mm: float, y_mm: float
    ) -> None:
        arrow = next((a for a in self.project.arrows if a.id == arrow_id), None)
        if arrow is None:
            return
        wps = [list(p) for p in (getattr(arrow, "waypoints", None) or [])]
        if not (0 <= index < len(wps)):
            return
        nx, ny = round(float(x_mm), 2), round(float(y_mm), 2)
        if abs(wps[index][0] - nx) < 1e-6 and abs(wps[index][1] - ny) < 1e-6:
            return
        snapshot = self._snapshot_state()
        wps[index] = [nx, ny]
        arrow.waypoints = wps
        self._push_undo(snapshot)
        self._set_dirty(True)
        self._resync()
        self._select_scene_arrow(arrow_id)
        self.statusBar().showMessage("箭头拐点已更新", 2500)

    def _on_arrow_waypoint_removed(self, arrow_id: str, index: int) -> None:
        arrow = next((a for a in self.project.arrows if a.id == arrow_id), None)
        if arrow is None:
            return
        wps = [list(p) for p in (getattr(arrow, "waypoints", None) or [])]
        if not wps:
            return
        snapshot = self._snapshot_state()
        if index < 0:
            arrow.waypoints = []
            msg = "已重置为自动避让路由"
        elif 0 <= index < len(wps):
            wps.pop(index)
            arrow.waypoints = wps
            msg = "已删除箭头拐点"
        else:
            return
        self._push_undo(snapshot)
        self._set_dirty(True)
        self._resync()
        self._select_scene_arrow(arrow_id)
        self.statusBar().showMessage(msg, 3000)

    def _on_arrow_roi_changed(
        self, arrow_id: str, rx: float, ry: float, rw: float, rh: float
    ) -> None:
        arrow = next((a for a in self.project.arrows if a.id == arrow_id), None)
        if arrow is None:
            return
        new_roi = [round(rx, 4), round(ry, 4), round(rw, 4), round(rh, 4)]
        if getattr(arrow, "roi_rect", None) == new_roi:
            return
        snapshot = self._snapshot_state()
        arrow.roi_rect = new_roi
        self._push_undo(snapshot)
        self._set_dirty(True)
        self._resync()
        self._select_scene_arrow(arrow_id)
        self.statusBar().showMessage("局部放大框区域已更新", 2500)

    def _on_arrow_label_offset(
        self, arrow_id: str, is_secondary: bool, ox: float, oy: float
    ) -> None:
        arrow = next((a for a in self.project.arrows if a.id == arrow_id), None)
        if arrow is None:
            return
        cur_x = getattr(arrow, "label_secondary_offset_x_mm", 0.0) if is_secondary else arrow.label_offset_x_mm
        cur_y = getattr(arrow, "label_secondary_offset_y_mm", 0.0) if is_secondary else arrow.label_offset_y_mm
        if abs(cur_x - ox) < 1e-6 and abs(cur_y - oy) < 1e-6:
            return
        snapshot = self._snapshot_state()
        if is_secondary:
            arrow.label_secondary_offset_x_mm = ox
            arrow.label_secondary_offset_y_mm = oy
        else:
            arrow.label_offset_x_mm = ox
            arrow.label_offset_y_mm = oy
        self._push_undo(snapshot)
        self._set_dirty(True)
        self._resync()
        self._select_scene_arrow(arrow_id)
        self.statusBar().showMessage("箭头文字位置已更新", 2500)

    def _on_shape_label_offset(
        self, shape_id: str, ox: float, oy: float
    ) -> None:
        shape = next((s for s in self.project.shapes if s.id == shape_id), None)
        if shape is None:
            return
        if abs(shape.label_offset_x_mm - ox) < 1e-6 and abs(shape.label_offset_y_mm - oy) < 1e-6:
            return
        snapshot = self._snapshot_state()
        shape.label_offset_x_mm = ox
        shape.label_offset_y_mm = oy
        self._push_undo(snapshot)
        self._set_dirty(True)
        self._resync()
        self._select_scene_shape(shape_id)
        self.statusBar().showMessage("标注文字位置已更新", 2500)

    def _edit_shape_label(self, shape_id: str) -> None:
        item = self.scene.shape_items.get(shape_id)
        if item is None:
            return
        shape = item.settings
        if self._inline_editor is not None:
            self._inline_editor.deleteLater()
            self._inline_editor = None

        editor = _MultiInlineEdit(self.view.viewport())
        font = annotation_font(
            getattr(shape, "label_font_family", "Times New Roman")
        )
        font.setPointSizeF(max(8.0, min(18.0, shape.label_font_size_pt)))
        font.setBold(shape.label_bold)
        font.setItalic(shape.label_italic)
        editor.setFont(font)
        editor.setPlainText(shape.label)
        editor.setPlaceholderText("输入标注文字（Enter 换行，Ctrl+Enter 完成）")
        editor.setStyleSheet(
            "QPlainTextEdit { background: #FFFFFF; border: 1.5px solid #0071E3;"
            " border-radius: 6px; padding: 4px 6px; color: #1D1D1F; }"
        )
        scene_box = item.mapRectToScene(
            item._label_box if item._has_label else QRect(0, 0, int(max(12, item._w)), int(max(8, item._h)))
        )
        view_rect = self.view.mapFromScene(scene_box).boundingRect()
        width = max(150, min(380, view_rect.width() + 44))
        lines = max(2, shape.label.count("\n") + 1)
        height = max(56, min(180, lines * 22 + 20))
        editor.setFixedSize(width, height)
        cx, cy = view_rect.center().x(), view_rect.center().y()
        vp = self.view.viewport().rect()
        editor.move(
            max(4, min(vp.width() - width - 4, cx - width // 2)),
            max(4, min(vp.height() - height - 4, cy - height // 2)),
        )
        editor.selectAll()
        editor.show()
        editor.setFocus()
        self._inline_editor = editor
        done = [False]

        def finish(commit: bool) -> None:
            if done[0]:
                return
            done[0] = True
            new_text = editor.toPlainText().strip()
            changed = commit and (new_text != shape.label)
            if changed:
                snapshot = self._snapshot_state()
                shape.label = new_text
                self._push_undo(snapshot)
                self._set_dirty(True)
            editor.hide()
            editor.deleteLater()
            self._inline_editor = None
            self.view.setFocus()
            if changed:
                self._resync()
                self._select_scene_shape(shape_id)

        editor.committed.connect(lambda: finish(True))
        editor.cancelled.connect(lambda: finish(False))

    def _on_nudge(self, dx: float, dy: float) -> None:
        selected = self.scene.selectedItems()
        shapes = [i.settings for i in selected if isinstance(i, GraphicShapeItem)]
        panels = [i.panel for i in selected if isinstance(i, PanelItem)]
        if shapes:
            snapshot = self._snapshot_state()
            for s in shapes:
                s.x = round(max(0.0, s.x + dx), 2)
                s.y = round(max(0.0, s.y + dy), 2)
            self._push_undo(snapshot, tag="nudge:shapes", coalesce=True)
            self._set_dirty(True)
            self._resync()
            self._sync_selection = True
            self.scene.clearSelection()
            for s in shapes:
                if s.id in self.scene.shape_items:
                    self.scene.shape_items[s.id].setSelected(True)
            self._sync_selection = False
        elif panels and self.project.layout.mode == "manual":
            self._ensure_manual_rects()
            snapshot = self._snapshot_state()
            max_w = self.project.layout.canvas_width_mm
            for p in panels:
                if p.manual_rect and len(p.manual_rect) == 4:
                    w = p.manual_rect[2]
                    p.manual_rect[0] = round(max(0.0, min(max_w - w, p.manual_rect[0] + dx)), 2)
                    p.manual_rect[1] = round(max(0.0, p.manual_rect[1] + dy), 2)
            self._push_undo(snapshot, tag="nudge:panels", coalesce=True)
            self._set_dirty(True)
            self._apply_layout(fit=False)
            self._sync_selection = True
            self.scene.clearSelection()
            for p in panels:
                if p.id in self.scene.panel_items:
                    self.scene.panel_items[p.id].setSelected(True)
            self._sync_selection = False

    def add_graphic_arrow(self, kind: str) -> None:
        if not self.project.panels:
            self.statusBar().showMessage("请先导入图片，再添加图形形状", 3000)
            return
        if kind not in SHAPE_LABELS:
            kind = "block"
        if kind == "textbox":
            width, height = 36.0, 14.0
        elif kind == "scalebar":
            width, height = 22.0, 4.5
        elif kind in ("bent", "curved", "cycle"):
            width, height = 22.0, 22.0
        elif kind in ("bracket", "brace"):
            width, height = 11.0, 26.0
        elif kind in ("ellipse", "cylinder", "document"):
            width, height = 22.0, 24.0
        elif kind in ("rect", "round_rect", "triangle", "diamond", "hexagon", "parallelogram"):
            width, height = 24.0, 17.0
        else:
            width, height = 30.0, 14.0
        center = self.view.mapToScene(self.view.viewport().rect().center())
        margin = self.project.layout.margin_mm
        x = center.x() - margin - width / 2
        y = center.y() - margin - height / 2
        cascade = (len(self.project.shapes) % 6) * 4.0
        x += cascade
        y += cascade
        x = max(0.0, min(self.project.layout.canvas_width_mm - width, x))
        y = max(0.0, y)
        if kind == "textbox":
            shape = GraphicShape(
                kind="textbox", x=round(x, 1), y=round(y, 1),
                w=width, h=height,
                fill_enabled=False,
                border_width_pt=0.0,
                label="文本框",
                label_color="#1D1D1F",
                label_auto_color=True,
                label_placement="inside",
                label_align="center",
                label_wrap=True,
            )
        elif kind == "scalebar":
            shape = GraphicShape(
                kind="scalebar", x=round(x, 1), y=round(y, 1),
                w=width, h=height,
                fill_enabled=True,
                fill_color="#1D1D1F",
                border_color="#FFFFFF",
                border_width_pt=0.35,
                label="50 μm",
                label_color="#1D1D1F",
                label_auto_color=False,
                label_bold=True,
                label_font_size_pt=8.5,
                label_placement="above",
                label_padding_mm=0.3,
                label_wrap=False,
                scalebar_ticks=True,
            )
        else:
            shape = GraphicShape(
                kind=kind, x=round(x, 1), y=round(y, 1),
                w=width, h=height,
                label_color="#FFFFFF",
            )
        snapshot = self._snapshot_state()
        self.project.shapes.append(shape)
        self._push_undo(snapshot)
        self._set_dirty(True)
        self._resync()
        self._select_scene_shape(shape.id)
        if kind == "textbox":
            self.statusBar().showMessage("已添加文本框，双击可原位编辑，支持换行、缩放和旋转", 4000)
        elif kind == "scalebar":
            self.statusBar().showMessage("已添加显微标尺（宽度即物理长度 mm，双击可改如 50 μm / 200 nm）", 4500)
        else:
            self.statusBar().showMessage("已添加图形形状，可拖动、缩放和旋转", 4000)

    def _on_shape_geometry(
        self, shape_id: str, x: float, y: float, w: float, h: float, rotation: float
    ) -> None:
        shape = next((s for s in self.project.shapes if s.id == shape_id), None)
        if shape is None:
            return
        old = (shape.x, shape.y, shape.w, shape.h, shape.rotation)
        new = (x, y, w, h, rotation)
        if all(abs(a - b) < 1e-6 for a, b in zip(old, new)):
            return
        snapshot = self._snapshot_state()
        shape.x, shape.y, shape.w, shape.h, shape.rotation = new
        self._push_undo(snapshot)
        self._set_dirty(True)
        self._resync()
        self._select_scene_shape(shape_id)
        self.statusBar().showMessage("图形形状已更新", 2500)

    def _remove_shape(self, shape_id: str) -> None:
        shape = next((s for s in self.project.shapes if s.id == shape_id), None)
        if shape is None:
            return
        snapshot = self._snapshot_state()
        self.project.shapes = [s for s in self.project.shapes if s.id != shape_id]
        self._push_undo(snapshot)
        self._selected_shape_id = None
        self._sync_selection = True
        self.scene.clearSelection()
        self._sync_selection = False
        self.inspector.clear_shape_selection()
        self._set_dirty(True)
        self._resync()
        self.statusBar().showMessage("已删除图形形状", 2500)

    def _remove_arrow(self, arrow_id: str) -> None:
        selected = self._selected_arrow_id == arrow_id
        snapshot = self._snapshot_state()
        self.project.arrows = [a for a in self.project.arrows if a.id != arrow_id]
        self._push_undo(snapshot)
        if selected:
            self._selected_arrow_id = None
            self._sync_selection = True
            self.scene.clearSelection()
            self._sync_selection = False
        self.inspector.refresh_arrows(self.project)
        if selected:
            self.inspector.clear_arrow_selection()
        if self._rects:
            self._resync()
        self._set_dirty(True)
        self.statusBar().showMessage("已删除箭头", 3000)

    def _remove_panel(self, panel_id: str) -> None:
        panel = next((p for p in self.project.panels if p.id == panel_id), None)
        if panel is None:
            return
        answer = QMessageBox.question(
            self, "移除图片",
            "移除这张图片及其图注？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        snapshot = self._snapshot_state()
        self.project.panels = [p for p in self.project.panels if p.id != panel_id]
        self.images.pop(panel_id, None)
        self.thumbs.pop(panel_id, None)
        self.project.arrows = [
            a for a in self.project.arrows
            if a.from_panel != panel_id and a.to_panel != panel_id
        ]
        if self._selected_arrow_id not in {a.id for a in self.project.arrows}:
            self._selected_arrow_id = None
            self.inspector.clear_arrow_selection()
        if not self.project.panels:
            self.composed = False
        self.project.composed = bool(self.composed)
        self._push_undo(snapshot)
        self.inspector.set_selected_panel(None)
        self._apply_layout(fit=False)
        self._refresh_list()
        self._set_dirty(True)
        self.statusBar().showMessage("已移除图片", 3000)

    # ------------------------------------------------------------------
    # preview / export
    # ------------------------------------------------------------------
    def open_preview(self) -> None:
        if not self.composed:
            return
        rect = self.scene.content_rect()
        total = len(self.project.panels)
        filled = total - self.project.missing_caption_count()
        info = (
            f"{rect.width():.1f} × {rect.height():.1f} mm · "
            f"{self.inspector.export_dpi()} dpi · 图注 {filled}/{total}"
        )
        dialog = PreviewDialog(
            self.scene, self.project.caption_text(), info, self
        )
        dialog.exportRequested.connect(lambda kind: self._do_export(kind, dialog))
        dialog.copyRequested.connect(self.copy_caption)
        dialog.exec()
        if self.inspector.panel is not None:
            self._select_scene_panel(self.inspector.panel.id)

    def _show_export_menu(self) -> None:
        if not self.composed:
            return
        menu = QMenu(self)
        png = menu.addAction("导出 PNG…")
        tiff = menu.addAction("导出 TIFF…")
        pdf = menu.addAction("导出 PDF…")
        svg = menu.addAction("导出 SVG…")
        menu.addSeparator()
        copy_img = menu.addAction("复制图片到剪贴板")
        copy = menu.addAction("复制图注")
        copy.setEnabled(bool(self.project.caption_text().strip()))
        png.triggered.connect(self.export_png)
        tiff.triggered.connect(self.export_tiff)
        pdf.triggered.connect(self.export_pdf)
        svg.triggered.connect(self.export_svg)
        copy_img.triggered.connect(self.copy_figure_image)
        copy.triggered.connect(self.copy_caption)
        point = self.export_btn.mapToGlobal(QPoint(0, self.export_btn.height() + 4))
        menu.exec(point)

    def _on_inspector_export(self, kind: str) -> None:
        if kind == "caption":
            self.copy_caption()
            return
        if kind == "copy_image":
            self.copy_figure_image()
            return
        self._do_export(kind, self)

    def _do_export(self, kind: str, parent=None) -> None:
        if not self.composed:
            return
        if kind == "copy_image":
            self.copy_figure_image()
        elif kind == "png":
            self.export_png(parent)
        elif kind == "tiff":
            self.export_tiff(parent)
        elif kind == "svg":
            self.export_svg(parent)
        else:
            self.export_pdf(parent)

    def export_svg(self, parent=None) -> None:
        if not self.composed:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 SVG", self._default_export_path(".svg"), "SVG 矢量图 (*.svg)"
        )
        if not path:
            return
        if not path.lower().endswith(".svg"):
            path += ".svg"
        try:
            exporter.export_svg(
                self.scene, path,
                transparent=self.inspector.export_transparent(),
            )
        except Exception as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        self.statusBar().showMessage(f"已导出 {Path(path).name}", 6000)

    def export_tiff(self, parent=None) -> None:
        if not self.composed:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 TIFF", self._default_export_path(".tiff"), "TIFF 图片 (*.tiff *.tif)"
        )
        if not path:
            return
        if not path.lower().endswith((".tiff", ".tif")):
            path += ".tiff"
        try:
            exporter.export_tiff(
                self.scene, path,
                dpi=self.inspector.export_dpi(),
                transparent=self.inspector.export_transparent(),
            )
        except Exception as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        self.statusBar().showMessage(f"已导出 {Path(path).name}", 6000)

    def copy_figure_image(self) -> None:
        if not self.composed:
            return
        image = exporter.render_image(
            self.scene,
            dpi=self.inspector.export_dpi(),
            transparent=self.inspector.export_transparent(),
        )
        QApplication.clipboard().setImage(image)
        self.statusBar().showMessage("已复制图片到剪贴板", 3000)

    def _default_export_path(self, suffix: str) -> str:
        stem = self.project_path.stem if self.project_path else "figure"
        base = self.project_path.parent if self.project_path else Path(self._last_dir)
        return str(base / f"{stem}{suffix}")

    def export_png(self, parent=None) -> None:
        if not self.composed:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 PNG", self._default_export_path(".png"), "PNG 图片 (*.png)"
        )
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        try:
            exporter.export_png(
                self.scene, path,
                dpi=self.inspector.export_dpi(),
                transparent=self.inspector.export_transparent(),
            )
        except Exception as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        self.statusBar().showMessage(f"已导出 {Path(path).name}", 6000)

    def export_pdf(self, parent=None) -> None:
        if not self.composed:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 PDF", self._default_export_path(".pdf"), "PDF 文件 (*.pdf)"
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        try:
            exporter.export_pdf(
                self.scene, path, dpi=self.inspector.export_dpi()
            )
        except Exception as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        self.statusBar().showMessage(f"已导出 {Path(path).name}", 6000)

    def copy_caption(self) -> None:
        text = self.project.caption_text()
        if not text.strip():
            self.statusBar().showMessage(
                "当前没有可复制的图注（分图图注为空时不会生成）", 4000
            )
            return
        QApplication.clipboard().setText(text)
        self.statusBar().showMessage("图注已复制到剪贴板", 4000)

    # ------------------------------------------------------------------
    # project files
    # ------------------------------------------------------------------
    def _confirm_discard(self) -> bool:
        if not self._dirty:
            return True
        box = QMessageBox(self)
        box.setWindowTitle("未保存的更改")
        box.setText("当前组图工程已修改，是否保存？")
        box.setIcon(QMessageBox.Warning)
        box.setStandardButtons(
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel
        )
        result = box.exec()
        if result == QMessageBox.Save:
            return self.save_project()
        if result == QMessageBox.Cancel:
            return False
        return True

    def new_project(self) -> None:
        if not self._confirm_discard():
            return
        self.project = Project()
        self.images.clear()
        self.thumbs.clear()
        self._selected_arrow_id = None
        self._selected_shape_id = None
        self.composed = False
        self._rects = []
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._update_undo_buttons()
        self._manual_canvas_width = None
        self.project_path = None
        self.inspector.bind(self.project)
        self.inspector.set_selected_panel(None)
        self.inspector.clear_shape_selection()
        self.scene.clear_panels()
        self._refresh_all(fit=True)
        self._set_dirty(False)
        self.statusBar().showMessage("已新建工程", 3000)

    def open_project(self) -> None:
        if not self._confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "打开工程", self._last_dir, "组图工程 (*.figureproj);;所有文件 (*)"
        )
        if path:
            self.load_project_file(path)

    def load_project_file(self, path: str | Path) -> bool:
        try:
            project = project_io.load_project(path)
        except Exception as exc:
            QMessageBox.critical(self, "无法打开工程", str(exc))
            return False

        images: dict[str, QImage] = {}
        thumbs: dict[str, QImage] = {}
        missing = 0
        for panel in project.panels:
            image = load_image(panel.path)
            if image.isNull():
                missing += 1
                image = placeholder_image()
            else:
                panel.width_px = image.width()
                panel.height_px = image.height()
            panel.detected_kind = analyze_image(
                cropped_image(image, panel.crop_rect)
            )
            images[panel.id] = image
            thumbs[panel.id] = make_thumbnail(image)

        self.project = project
        self.images = images
        self.thumbs = thumbs
        self._selected_arrow_id = None
        self._selected_shape_id = None
        self.composed = bool(project.composed)
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._update_undo_buttons()
        self._manual_canvas_width = None
        self.project_path = Path(path)
        self._last_dir = str(Path(path).parent)
        self.inspector.bind(self.project)
        self.inspector.set_selected_panel(None)
        self.inspector.clear_shape_selection()
        self.scene.clear_panels()
        self._refresh_list()
        self._apply_layout(fit=True)
        self._set_dirty(False)
        self._update_title()
        self.statusBar().showMessage(f"已打开 {Path(path).name}", 5000)
        if missing:
            QMessageBox.warning(
                self, "部分图片缺失",
                f"有 {missing} 张图片无法找到或读取，已用占位图代替。",
            )
        return True

    def save_project(self) -> bool:
        if self.project_path is None:
            return self.save_project_as()
        return self._write_project(self.project_path)

    def save_project_as(self) -> bool:
        default = str(
            (self.project_path.with_suffix(".figureproj"))
            if self.project_path
            else (Path(self._last_dir) / "未命名.figureproj")
        )
        path, _ = QFileDialog.getSaveFileName(
            self, "保存工程", default, "组图工程 (*.figureproj)"
        )
        if not path:
            return False
        if not path.lower().endswith(".figureproj"):
            path += ".figureproj"
        return self._write_project(Path(path))

    def _write_project(self, path: Path) -> bool:
        self.project.composed = bool(self.composed)
        try:
            project_io.save_project(self.project, path)
        except Exception as exc:
            QMessageBox.critical(self, "保存失败", str(exc))
            return False
        self.project_path = path
        self._last_dir = str(path.parent)
        self._clear_autosave()
        self._set_dirty(False)
        self.statusBar().showMessage(f"已保存 {path.name}", 5000)
        return True

    def _run_autosave(self) -> None:
        if not self._dirty or not self.project.panels:
            return
        try:
            self._autosave_path.parent.mkdir(parents=True, exist_ok=True)
            self.project.composed = bool(self.composed)
            project_io.save_project(self.project, self._autosave_path)
        except Exception:
            pass

    def _clear_autosave(self) -> None:
        try:
            if self._autosave_path.exists():
                self._autosave_path.unlink()
        except OSError:
            pass

    def _check_autosave_recovery(self) -> None:
        if self._dirty or self.project.panels or not self._autosave_path.exists():
            return
        reply = QMessageBox.question(
            self,
            "恢复未保存的工程",
            "检测到上次未保存的自动备份，是否恢复？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if reply == QMessageBox.Yes:
            self.load_project_file(self._autosave_path)
            self.project_path = None
            self._set_dirty(True)
            self.statusBar().showMessage("已恢复自动备份，请及时另存为", 6000)
        else:
            self._clear_autosave()

    # ------------------------------------------------------------------
    # misc
    # ------------------------------------------------------------------
    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_compact_layout()

    def _apply_compact_layout(self) -> None:
        if not hasattr(self, "fit_btn"):
            return
        narrow = self.width() < 1150
        if getattr(self, "_compact_layout", None) == narrow:
            return
        self._compact_layout = narrow
        self.undo_btn.setText("↶" if narrow else "撤销")
        self.undo_btn.setToolTip("撤销 (Ctrl+Z)")
        self.redo_btn.setText("↷" if narrow else "重做")
        self.redo_btn.setToolTip("重做 (Ctrl+Shift+Z)")
        self.fit_btn.setText("适应" if narrow else "适应宽度")
        self.zoom_label.setVisible(not narrow)

    def _help(self) -> None:
        HelpDialog(self).exec()

    def _about(self) -> None:
        AboutDialog(self).exec()

    def dragEnterEvent(self, event) -> None:
        urls = event.mimeData().urls()
        allowed = IMAGE_EXTS | {".figureproj"}
        if any(u.isLocalFile() and Path(u.toLocalFile()).suffix.lower() in allowed for u in urls):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        allowed = IMAGE_EXTS | {".figureproj"}
        paths = [
            u.toLocalFile() for u in event.mimeData().urls()
            if u.isLocalFile() and Path(u.toLocalFile()).suffix.lower() in allowed
        ]
        if paths:
            self._on_files_dropped(paths)
            event.acceptProposedAction()

    def closeEvent(self, event) -> None:
        if self._confirm_discard():
            self._clear_autosave()
            event.accept()
        else:
            event.ignore()
