"""Right-hand inspector: layout, markers, border, caption and export."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QPlainTextEdit, QScrollArea, QSpinBox, QToolButton,
    QVBoxLayout, QWidget,
)

from . import theme
from .content import KIND_LABELS, resolve_kind
from .graphic_arrows import (
    DEFAULT_ANNOTATION_FONT, FONT_CHOICES, SHAPE_GROUPS, SHAPE_LABELS,
    shape_icon,
)
from .models import (
    LABEL_FORMAT_OPTIONS, LABEL_POSITION_OPTIONS, ArrowSettings,
    BorderSettings, CaptionSettings, GraphicShape, LabelSettings,
    LayoutSettings, Panel, Project,
)
from .widgets import (
    ColorButton, MultiLineEdit, Section, SegmentedControl, SliderRow,
    ToggleSwitch, make_button,
)

MODE_ORDER = ["auto", "smart", "vertical", "grid", "manual"]


class Inspector(QScrollArea):
    settingsWillChange = Signal(str)       # emitted before the model is modified
    settingsChanged = Signal(str)          # layout | labels | border | caption | panel
    removePanelRequested = Signal(str)
    exportRequested = Signal(str)          # png | pdf | caption
    exportOptionsChanged = Signal()
    arrowAddRequested = Signal(str, str)
    arrowRemoveRequested = Signal(str)
    cropRequested = Signal(str)
    shapeAddRequested = Signal(str)
    shapeDeleteRequested = Signal(str)
    convertToManualRequested = Signal()
    arrowResetWaypointsRequested = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.project: Project | None = None
        self.panel: Panel | None = None
        self.arrow: ArrowSettings | None = None
        self.shape: GraphicShape | None = None
        self.arrow_text_fields: list[QWidget] = []
        self._loading = False
        self._wired = False

        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QScrollArea.NoFrame)
        self.setFixedWidth(322)
        self.setViewportMargins(0, 42, 0, 0)

        self._tab_wrap = QWidget(self)
        tab_layout = QHBoxLayout(self._tab_wrap)
        tab_layout.setContentsMargins(0, 0, 2, 0)
        tab_layout.setSpacing(0)
        self.tab_bar = SegmentedControl(["排版", "标注", "导出"], self._tab_wrap)
        tab_layout.addWidget(self.tab_bar)
        self.tab_bar.currentChanged.connect(self._on_tab_changed)

        body = QWidget()
        body.setObjectName("InspectorBody")
        body.setAttribute(Qt.WA_StyledBackground, True)
        body.setStyleSheet("QWidget#InspectorBody { background: transparent; }")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 2, 14)
        layout.setSpacing(12)
        self.setWidget(body)

        self.layout_section = self._build_layout_section()
        self.panel_section = self._build_panel_section()
        self.label_section = self._build_label_section()
        self.border_section = self._build_border_section()
        self.arrow_section = self._build_arrow_section()
        self.arrow_text_section = self._build_arrow_text_section()
        self.shape_section = self._build_shape_section()
        self.caption_section = self._build_caption_section()
        self.export_section = self._build_export_section()

        self._tabs: list[list[QWidget]] = [
            [self.layout_section, self.panel_section, self.label_section, self.border_section],
            [self.shape_section, self.arrow_section, self.arrow_text_section],
            [self.caption_section, self.export_section],
        ]
        self._section_tab: dict[QWidget, int] = {}
        for tab_idx, sections in enumerate(self._tabs):
            for sec in sections:
                layout.addWidget(sec)
                self._section_tab[sec] = tab_idx
        layout.addStretch(1)
        self._current_tab = 0
        self._apply_tab(0)
        self._position_tab_bar()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._position_tab_bar()

    def _position_tab_bar(self) -> None:
        if hasattr(self, "_tab_wrap"):
            self._tab_wrap.setGeometry(0, 0, self.width(), 34)

    def _on_tab_changed(self, index: int) -> None:
        self._apply_tab(index)
        self.verticalScrollBar().setValue(0)

    def _apply_tab(self, index: int) -> None:
        self._current_tab = max(0, min(len(self._tabs) - 1, index))
        for tab_idx, sections in enumerate(self._tabs):
            show = tab_idx == self._current_tab
            for sec in sections:
                if sec is self.arrow_text_section:
                    sec.setVisible(show and self.arrow is not None)
                else:
                    sec.setVisible(show)

    def set_tab(self, index: int) -> None:
        index = max(0, min(len(self._tabs) - 1, index))
        if self.tab_bar.currentIndex() != index:
            self.tab_bar.setCurrentIndex(index)
        self._apply_tab(index)

    # ------------------------------------------------------------------
    # construction helpers
    # ------------------------------------------------------------------
    def _build_layout_section(self) -> Section:
        sec = Section("布局")
        self.mode_control = SegmentedControl(["自动", "横向", "纵向", "网格", "手动"])
        sec.add_full(self.mode_control)

        self.width_spin = QDoubleSpinBox()
        self.width_spin.setRange(40.0, 210.0)
        self.width_spin.setDecimals(1)
        self.width_spin.setSingleStep(1.0)
        self.width_spin.setSuffix(" mm")
        self.width_spin.setKeyboardTracking(False)
        self.width_spin.setValue(180.0)
        sec.add_field("画布宽度", self.width_spin, "上限 210 mm（A4 宽度）")

        self.gap_row = SliderRow("图间距", 0.0, 15.0, 3.0, 0.5, " mm", 1)
        sec.add_full(self.gap_row)

        self.margin_row = SliderRow("外边距", 0.0, 20.0, 0.0, 0.5, " mm", 1)
        sec.add_full(self.margin_row)

        self.auto_height_row = SliderRow("自动限高", 120.0, 297.0, 245.0, 1.0, " mm", 0)
        sec.add_full(self.auto_height_row)

        self.max_row_box = QWidget()
        mh = QHBoxLayout(self.max_row_box)
        mh.setContentsMargins(0, 0, 0, 0)
        lab = QLabel("每行最多")
        lab.setObjectName("FieldLabel")
        lab.setFixedWidth(88)
        self.max_per_row = QComboBox()
        for n in (2, 3, 4, 5, 6):
            self.max_per_row.addItem(f"{n} 张", n)
        self.max_per_row.setCurrentIndex(2)
        mh.addWidget(lab)
        mh.addWidget(self.max_per_row, 1)
        sec.add_full(self.max_row_box)

        self.vertical_row = SliderRow("单图最大高", 30.0, 180.0, 85.0, 1.0, " mm", 0)
        sec.add_full(self.vertical_row)
        self.vertical_row.setVisible(False)

        self.grid_box = QWidget()
        gv = QVBoxLayout(self.grid_box)
        gv.setContentsMargins(0, 0, 0, 0)
        gv.setSpacing(8)
        gh = QHBoxLayout()
        gh.setSpacing(8)
        self.grid_rows = QSpinBox()
        self.grid_rows.setRange(1, 8)
        self.grid_rows.setKeyboardTracking(False)
        self.grid_rows.setValue(2)
        self.grid_cols = QSpinBox()
        self.grid_cols.setRange(1, 8)
        self.grid_cols.setKeyboardTracking(False)
        self.grid_cols.setValue(2)
        for label, widget in (("行", self.grid_rows), ("列", self.grid_cols)):
            col = QVBoxLayout()
            col.setSpacing(2)
            l = QLabel(label)
            l.setObjectName("FieldLabel")
            col.addWidget(l)
            col.addWidget(widget)
            gh.addLayout(col, 1)
        gv.addLayout(gh)
        self.grid_fit = QComboBox()
        self.grid_fit.addItem("完整显示（留白）", "contain")
        self.grid_fit.addItem("填满裁切", "cover")
        gv.addWidget(self.grid_fit)
        sec.add_full(self.grid_box)
        self.grid_box.setVisible(False)

        smart_row = QWidget()
        sh = QHBoxLayout(smart_row)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.setSpacing(8)
        smart_lab = QLabel("智能对齐")
        smart_lab.setObjectName("FieldLabel")
        smart_lab.setFixedWidth(88)
        self.smart_guides = ToggleSwitch()
        sh.addWidget(smart_lab)
        sh.addWidget(self.smart_guides)
        sh.addStretch(1)
        sec.add_full(smart_row)
        smart_hint = QLabel("手动拖动时吸附边线、中心与等距；按住 Alt 临时关闭")
        smart_hint.setObjectName("Hint")
        smart_hint.setWordWrap(True)
        sec.add_full(smart_hint)

        self.overlap_row = QWidget()
        ovh = QHBoxLayout(self.overlap_row)
        ovh.setContentsMargins(0, 0, 0, 0)
        ovh.setSpacing(8)
        ov_lab = QLabel("允许重叠（插图）")
        ov_lab.setObjectName("FieldLabel")
        ov_lab.setFixedWidth(96)
        self.allow_overlap = ToggleSwitch()
        ovh.addWidget(ov_lab)
        ovh.addWidget(self.allow_overlap)
        ovh.addStretch(1)
        sec.add_full(self.overlap_row)
        self.overlap_row.setVisible(False)

        self.to_manual_btn = make_button("转为手动微调（保留当前排版）", ghost=True)
        self.to_manual_btn.clicked.connect(self.convertToManualRequested.emit)
        sec.add_full(self.to_manual_btn)

        self.layout_hint = QLabel("自动：按纵横比选择横向或纵向")
        self.layout_hint.setObjectName("Hint")
        self.layout_hint.setWordWrap(True)
        sec.add_full(self.layout_hint)
        return sec

    def _build_label_section(self) -> Section:
        sec = Section("序号", collapsible=True, collapsed=False)
        self.label_enabled = ToggleSwitch()
        sec.add_header_widget(self.label_enabled)

        self.label_format = QComboBox()
        for text, value in LABEL_FORMAT_OPTIONS:
            self.label_format.addItem(text, value)
        sec.add_field("序号样式", self.label_format)

        self.label_size = QDoubleSpinBox()
        self.label_size.setRange(5.0, 24.0)
        self.label_size.setSingleStep(0.5)
        self.label_size.setDecimals(1)
        self.label_size.setSuffix(" pt")
        self.label_size.setKeyboardTracking(False)
        self.label_size.setValue(9.0)
        sec.add_field("字号", self.label_size, "字体固定为 Times New Roman")

        style_row = QWidget()
        sh = QHBoxLayout(style_row)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.setSpacing(16)
        self.label_bold = ToggleSwitch()
        self.label_italic = ToggleSwitch()
        for text, sw in (("加粗", self.label_bold), ("斜体", self.label_italic)):
            wrap = QHBoxLayout()
            wrap.setSpacing(7)
            lab = QLabel(text)
            lab.setObjectName("FieldLabel")
            wrap.addWidget(sw)
            wrap.addWidget(lab)
            wrap.addStretch(1)
            sh.addLayout(wrap)
        sec.add_full(style_row)

        self.label_position = QComboBox()
        for text, value in LABEL_POSITION_OPTIONS:
            self.label_position.addItem(text, value)
        sec.add_field("位置", self.label_position)

        self.label_color = ColorButton("#000000")
        sec.add_field("颜色", self.label_color)

        self.offset_x = SliderRow("水平偏移", 0.0, 12.0, 1.6, 0.2, " mm", 1)
        self.offset_y = SliderRow("垂直偏移", 0.0, 12.0, 1.6, 0.2, " mm", 1)
        sec.add_full(self.offset_x)
        sec.add_full(self.offset_y)

        halo_row = QWidget()
        hh = QHBoxLayout(halo_row)
        hh.setContentsMargins(0, 0, 0, 0)
        hh.setSpacing(8)
        lab = QLabel("白色描边")
        lab.setObjectName("FieldLabel")
        lab.setFixedWidth(88)
        self.label_halo = ToggleSwitch()
        hh.addWidget(lab)
        hh.addWidget(self.label_halo)
        hh.addStretch(1)
        sec.add_full(halo_row)
        self.halo_width = SliderRow("描边宽度", 0.1, 1.5, 0.35, 0.05, " mm", 2)
        sec.add_full(self.halo_width)

        bg_row = QWidget()
        bgh = QHBoxLayout(bg_row)
        bgh.setContentsMargins(0, 0, 0, 0)
        bgh.setSpacing(8)
        bg_lab = QLabel("底色角标")
        bg_lab.setObjectName("FieldLabel")
        bg_lab.setFixedWidth(88)
        self.label_bg_enabled = ToggleSwitch()
        self.label_bg_color = ColorButton("#FFFFFF")
        bgh.addWidget(bg_lab)
        bgh.addWidget(self.label_bg_enabled)
        bgh.addWidget(self.label_bg_color, 1)
        sec.add_full(bg_row)

        return sec

    def _build_border_section(self) -> Section:
        sec = Section("虚线边框", collapsible=True, collapsed=True)
        self.border_enabled = ToggleSwitch()
        sec.add_header_widget(self.border_enabled)

        self.border_width = QDoubleSpinBox()
        self.border_width.setRange(0.25, 3.0)
        self.border_width.setSingleStep(0.25)
        self.border_width.setDecimals(2)
        self.border_width.setSuffix(" pt")
        self.border_width.setKeyboardTracking(False)
        self.border_width.setValue(0.75)
        sec.add_field("线宽", self.border_width)

        self.border_color = ColorButton("#000000")
        sec.add_field("颜色", self.border_color)

        dash_row = QWidget()
        dh = QHBoxLayout(dash_row)
        dh.setContentsMargins(0, 0, 0, 0)
        dh.setSpacing(8)
        lab = QLabel("虚线")
        lab.setObjectName("FieldLabel")
        lab.setFixedWidth(88)
        self.border_dashed = ToggleSwitch()
        self.border_dashed.setChecked(True)
        dh.addWidget(lab)
        dh.addWidget(self.border_dashed)
        dh.addStretch(1)
        sec.add_full(dash_row)

        self.dash_len = SliderRow("线段长度", 0.5, 8.0, 2.0, 0.1, " mm", 1)
        self.dash_gap = SliderRow("间隔", 0.5, 8.0, 1.0, 0.1, " mm", 1)
        sec.add_full(self.dash_len)
        sec.add_full(self.dash_gap)

        self.border_radius = SliderRow("圆角", 0.0, 8.0, 0.0, 0.5, " mm", 1)
        self.border_padding = SliderRow("外扩", 0.0, 6.0, 0.0, 0.5, " mm", 1)
        sec.add_full(self.border_radius)
        sec.add_full(self.border_padding)
        return sec

    def _build_arrow_section(self) -> Section:
        sec = Section("箭头")

        self.arrow_from = QComboBox()
        self.arrow_to = QComboBox()
        sec.add_field("起点图片", self.arrow_from)
        sec.add_field("终点图片", self.arrow_to)

        self.arrow_add_btn = make_button("添加箭头", "plus")
        self.arrow_add_btn.clicked.connect(self._on_arrow_add)
        sec.add_full(self.arrow_add_btn)

        self.arrow_select = QComboBox()
        sec.add_field("已有箭头", self.arrow_select)

        self.arrow_from_side = QComboBox()
        self.arrow_to_side = QComboBox()
        for combo in (self.arrow_from_side, self.arrow_to_side):
            combo.addItem("自动", "auto")
            combo.addItem("左侧", "left")
            combo.addItem("右侧", "right")
            combo.addItem("上方", "top")
            combo.addItem("下方", "bottom")
        sec.add_field("起点边", self.arrow_from_side)
        self.arrow_from_t = SliderRow("起点位置", 0.0, 100.0, 50.0, 1.0, " %", 0)
        sec.add_full(self.arrow_from_t)
        sec.add_field("终点边", self.arrow_to_side)
        self.arrow_to_t = SliderRow("终点位置", 0.0, 100.0, 50.0, 1.0, " %", 0)
        sec.add_full(self.arrow_to_t)
        port_hint = QLabel("边选「自动」时位置由路由决定；选具体边后可调位置")
        port_hint.setObjectName("Hint")
        port_hint.setWordWrap(True)
        sec.add_full(port_hint)

        self.arrow_avoid = ToggleSwitch()
        avoid_row = QWidget()
        ah = QHBoxLayout(avoid_row)
        ah.setContentsMargins(0, 0, 0, 0)
        ah.setSpacing(8)
        avoid_lab = QLabel("自动避开图片")
        avoid_lab.setObjectName("FieldLabel")
        avoid_lab.setFixedWidth(88)
        ah.addWidget(avoid_lab)
        ah.addWidget(self.arrow_avoid)
        ah.addStretch(1)
        sec.add_full(avoid_row)

        self.arrow_hop = ToggleSwitch()
        hop_row = QWidget()
        hh = QHBoxLayout(hop_row)
        hh.setContentsMargins(0, 0, 0, 0)
        hh.setSpacing(8)
        hop_lab = QLabel("跨线隆起")
        hop_lab.setObjectName("FieldLabel")
        hop_lab.setFixedWidth(88)
        hh.addWidget(hop_lab)
        hh.addWidget(self.arrow_hop)
        hh.addStretch(1)
        sec.add_full(hop_row)
        self.arrow_hop_radius = SliderRow("隆起大小", 0.5, 4.0, 2.0, 0.1, " mm", 1)
        sec.add_full(self.arrow_hop_radius)

        self.arrow_style = QComboBox()
        self.arrow_style.addItem("直线", "straight")
        self.arrow_style.addItem("曲线", "curve")
        self.arrow_style.addItem("折线", "elbow")
        self.arrow_style.addItem("局部放大引出框", "callout")
        sec.add_field("走线 / 类型", self.arrow_style)

        self.arrow_curvature = SliderRow("曲率", 0.0, 0.8, 0.25, 0.05, "", 2)
        sec.add_full(self.arrow_curvature)

        self.arrow_color = ColorButton("#1D1D1F")
        sec.add_field("颜色", self.arrow_color)

        self.arrow_width = QDoubleSpinBox()
        self.arrow_width.setRange(0.25, 3.0)
        self.arrow_width.setSingleStep(0.25)
        self.arrow_width.setDecimals(2)
        self.arrow_width.setSuffix(" pt")
        self.arrow_width.setKeyboardTracking(False)
        self.arrow_width.setValue(1.0)
        sec.add_field("线宽", self.arrow_width)

        dash_row = QWidget()
        dh = QHBoxLayout(dash_row)
        dh.setContentsMargins(0, 0, 0, 0)
        dh.setSpacing(8)
        lab = QLabel("虚线")
        lab.setObjectName("FieldLabel")
        lab.setFixedWidth(88)
        self.arrow_dashed = ToggleSwitch()
        dh.addWidget(lab)
        dh.addWidget(self.arrow_dashed)
        dh.addStretch(1)
        sec.add_full(dash_row)

        self.arrow_head = QComboBox()
        for label, value in (
            ("实心三角", "triangle"), ("开放箭头", "open"), ("燕尾", "stealth"),
            ("竖杠", "bar"), ("圆点", "dot"), ("无", "none"),
        ):
            self.arrow_head.addItem(label, value)
        sec.add_field("箭头形状", self.arrow_head)

        self.arrow_head_size = SliderRow("箭头大小", 1.0, 6.0, 2.6, 0.1, " mm", 1)
        sec.add_full(self.arrow_head_size)

        start_row = QWidget()
        sh = QHBoxLayout(start_row)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.setSpacing(8)
        lab = QLabel("起点也加箭头")
        lab.setObjectName("FieldLabel")
        lab.setFixedWidth(88)
        self.arrow_start_head = ToggleSwitch()
        sh.addWidget(lab)
        sh.addWidget(self.arrow_start_head)
        sh.addStretch(1)
        sec.add_full(start_row)

        self.arrow_reset_wp_btn = make_button("重置自动路由（清除拐点）", ghost=True)
        self.arrow_reset_wp_btn.clicked.connect(self._on_arrow_reset_waypoints)
        sec.add_full(self.arrow_reset_wp_btn)

        self.arrow_delete_btn = make_button("删除箭头", "trash", danger=True)
        self.arrow_delete_btn.clicked.connect(self._on_arrow_remove)
        sec.add_full(self.arrow_delete_btn)

        self.arrow_empty_hint = QLabel("选中画布上的箭头，或在上方选择起终点添加")
        self.arrow_empty_hint.setObjectName("Hint")
        self.arrow_empty_hint.setWordWrap(True)
        sec.add_full(self.arrow_empty_hint)

        self.arrow_detail_rows = [
            sec.grid.itemAtPosition(r, 0).widget()
            for r in range(4, sec._grid_rows - 1)
            if sec.grid.itemAtPosition(r, 0) is not None
            and sec.grid.itemAtPosition(r, 0).widget() is not None
        ]

        self.arrow_fields = [
            self.arrow_from_side, self.arrow_to_side,
            self.arrow_from_t, self.arrow_to_t,
            self.arrow_avoid, self.arrow_hop, self.arrow_hop_radius,
            self.arrow_style, self.arrow_curvature, self.arrow_color,
            self.arrow_width, self.arrow_dashed, self.arrow_head,
            self.arrow_head_size, self.arrow_start_head,
            self.arrow_reset_wp_btn, self.arrow_delete_btn,
        ]
        self._set_arrow_enabled(False)
        return sec

    def _build_arrow_text_section(self) -> Section:
        sec = Section("箭头文字", collapsible=True, collapsed=False)
        hint = QLabel("支持换行（Enter）；上下可同时加文字，双击画布文字也可编辑")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        sec.add_full(hint)

        self.arrow_label = MultiLineEdit("可选，如 ×2、100 nm\n支持换行", height=54)
        sec.add_field("主文字（如上方）", self.arrow_label)
        self.arrow_label_place = QComboBox()
        for text, value in (
            ("自由位置", "free"), ("线上居中", "center"),
            ("线上方", "above"), ("线下方", "below"),
            ("起点附近", "start"), ("终点附近", "end"),
        ):
            self.arrow_label_place.addItem(text, value)
        sec.add_field("主文字位置", self.arrow_label_place)
        self.arrow_label_dx = SliderRow("主水平偏移", -30.0, 30.0, 0.0, 0.5, " mm", 1)
        self.arrow_label_dy = SliderRow("主垂直偏移", -30.0, 30.0, 0.0, 0.5, " mm", 1)
        sec.add_full(self.arrow_label_dx)
        sec.add_full(self.arrow_label_dy)

        self.arrow_label_2 = MultiLineEdit("可选，如 25 °C、10 min\n可与主文字同时显示", height=54)
        sec.add_field("副文字（如下方）", self.arrow_label_2)
        self.arrow_label_2_place = QComboBox()
        for text, value in (
            ("线下方", "below"), ("线上方", "above"),
            ("线上居中", "center"), ("起点附近", "start"),
            ("终点附近", "end"), ("自由位置", "free"),
        ):
            self.arrow_label_2_place.addItem(text, value)
        sec.add_field("副文字位置", self.arrow_label_2_place)
        self.arrow_label_2_dx = SliderRow("副水平偏移", -30.0, 30.0, 0.0, 0.5, " mm", 1)
        self.arrow_label_2_dy = SliderRow("副垂直偏移", -30.0, 30.0, 0.0, 0.5, " mm", 1)
        sec.add_full(self.arrow_label_2_dx)
        sec.add_full(self.arrow_label_2_dy)

        style_header = QLabel("共用文字样式")
        style_header.setObjectName("Hint")
        sec.add_full(style_header)

        self.arrow_label_font = QComboBox()
        for label, family in FONT_CHOICES:
            self.arrow_label_font.addItem(label, family)
        sec.add_field("字体", self.arrow_label_font)

        self.arrow_label_size = QDoubleSpinBox()
        self.arrow_label_size.setRange(5.0, 24.0)
        self.arrow_label_size.setSingleStep(0.5)
        self.arrow_label_size.setDecimals(1)
        self.arrow_label_size.setSuffix(" pt")
        self.arrow_label_size.setKeyboardTracking(False)
        self.arrow_label_size.setValue(8.0)
        sec.add_field("字号", self.arrow_label_size)

        style_row = QWidget()
        sh = QHBoxLayout(style_row)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.setSpacing(16)
        self.arrow_label_bold = ToggleSwitch()
        self.arrow_label_italic = ToggleSwitch()
        for text, sw in (("加粗", self.arrow_label_bold), ("斜体", self.arrow_label_italic)):
            wrap = QHBoxLayout()
            wrap.setSpacing(7)
            lab = QLabel(text)
            lab.setObjectName("FieldLabel")
            wrap.addWidget(sw)
            wrap.addWidget(lab)
            wrap.addStretch(1)
            sh.addLayout(wrap)
        sec.add_full(style_row)

        self.arrow_label_color = ColorButton("#000000")
        sec.add_field("文字颜色", self.arrow_label_color)

        self.arrow_label_bg = ColorButton("#FFFFFF")
        sec.add_field("背景色", self.arrow_label_bg)

        self.arrow_label_border_style = QComboBox()
        for label, value in (("无边框", "none"), ("实线", "solid"),
                             ("虚线", "dashed"), ("点线", "dotted")):
            self.arrow_label_border_style.addItem(label, value)
        sec.add_field("文字边框", self.arrow_label_border_style)

        self.arrow_label_border_width = QDoubleSpinBox()
        self.arrow_label_border_width.setRange(0.25, 3.0)
        self.arrow_label_border_width.setSingleStep(0.25)
        self.arrow_label_border_width.setDecimals(2)
        self.arrow_label_border_width.setSuffix(" pt")
        self.arrow_label_border_width.setKeyboardTracking(False)
        self.arrow_label_border_width.setValue(0.5)
        sec.add_field("边框粗细", self.arrow_label_border_width)

        self.arrow_label_border_color = ColorButton("#000000")
        sec.add_field("边框颜色", self.arrow_label_border_color)

        self.arrow_text_fields = [
            self.arrow_label, self.arrow_label_font, self.arrow_label_place,
            self.arrow_label_dx, self.arrow_label_dy,
            self.arrow_label_2, self.arrow_label_2_place,
            self.arrow_label_2_dx, self.arrow_label_2_dy,
            self.arrow_label_size,
            self.arrow_label_bold,
            self.arrow_label_italic, self.arrow_label_color, self.arrow_label_bg,
            self.arrow_label_border_style, self.arrow_label_border_width,
            self.arrow_label_border_color,
        ]
        for widget in self.arrow_text_fields:
            widget.setEnabled(False)
        return sec

    def _build_shape_section(self) -> Section:
        sec = Section("文本框与形状", collapsible=True, collapsed=False)
        quick_row = QWidget()
        qrh = QHBoxLayout(quick_row)
        qrh.setContentsMargins(0, 0, 0, 0)
        qrh.setSpacing(8)
        self.add_textbox_btn = make_button("添加文本框", "plus", primary=True)
        self.add_scalebar_btn = make_button("添加标尺", "plus")
        self.add_textbox_btn.clicked.connect(
            lambda: self.shapeAddRequested.emit("textbox")
        )
        self.add_scalebar_btn.clicked.connect(
            lambda: self.shapeAddRequested.emit("scalebar")
        )
        qrh.addWidget(self.add_textbox_btn, 1)
        qrh.addWidget(self.add_scalebar_btn, 1)
        sec.add_full(quick_row)

        hint = QLabel("点击下方图标添加形状；选中后展开属性设置")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        sec.add_full(hint)

        gallery = QWidget()
        grid = QGridLayout(gallery)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        row = 0
        for group, kinds in SHAPE_GROUPS:
            group_label = QLabel(group)
            group_label.setObjectName("Hint")
            grid.addWidget(group_label, row, 0, 1, 4)
            row += 1
            for i, kind in enumerate(kinds):
                button = QToolButton()
                button.setObjectName("ShapeAddButton")
                button.setIcon(QIcon(shape_icon(kind, 40)))
                button.setIconSize(QSize(36, 36))
                button.setFixedSize(56, 44)
                button.setToolTip(SHAPE_LABELS.get(kind, kind))
                button.setCursor(Qt.PointingHandCursor)
                button.clicked.connect(
                    lambda checked=False, k=kind: self.shapeAddRequested.emit(k)
                )
                grid.addWidget(button, row + i // 4, i % 4)
            row += (len(kinds) + 3) // 4
        sec.add_full(gallery)

        self.shape_hint = QLabel("选中画布上的文本框或形状后可调属性")
        self.shape_hint.setObjectName("Hint")
        self.shape_hint.setWordWrap(True)
        sec.add_full(self.shape_hint)
        self._shape_detail_start_row = sec._grid_rows

        self.shape_kind = QComboBox()
        for kind, label in SHAPE_LABELS.items():
            self.shape_kind.addItem(label, kind)
        sec.add_field("形状", self.shape_kind)

        self.shape_w = QDoubleSpinBox()
        self.shape_w.setRange(2.0, 200.0)
        self.shape_w.setSingleStep(1.0)
        self.shape_w.setDecimals(1)
        self.shape_w.setSuffix(" mm")
        self.shape_w.setKeyboardTracking(False)
        sec.add_field("宽度", self.shape_w)

        self.shape_h = QDoubleSpinBox()
        self.shape_h.setRange(2.0, 200.0)
        self.shape_h.setSingleStep(1.0)
        self.shape_h.setDecimals(1)
        self.shape_h.setSuffix(" mm")
        self.shape_h.setKeyboardTracking(False)
        sec.add_field("高度", self.shape_h)

        self.shape_rotation = SliderRow("旋转", 0.0, 360.0, 0.0, 1.0, "°", 0)
        sec.add_full(self.shape_rotation)
        self.shape_opacity = SliderRow("不透明度", 10.0, 100.0, 100.0, 1.0, " %", 0)
        sec.add_full(self.shape_opacity)

        flip_row = QWidget()
        fh = QHBoxLayout(flip_row)
        fh.setContentsMargins(0, 0, 0, 0)
        fh.setSpacing(8)
        flip_lab = QLabel("水平翻转")
        flip_lab.setObjectName("FieldLabel")
        flip_lab.setFixedWidth(88)
        self.shape_flip = ToggleSwitch()
        fh.addWidget(flip_lab)
        fh.addWidget(self.shape_flip)
        fh.addStretch(1)
        sec.add_full(flip_row)

        self.shape_ticks_row = QWidget()
        tkh = QHBoxLayout(self.shape_ticks_row)
        tkh.setContentsMargins(0, 0, 0, 0)
        tkh.setSpacing(8)
        tk_lab = QLabel("标尺端帽 |---|")
        tk_lab.setObjectName("FieldLabel")
        tk_lab.setFixedWidth(88)
        self.shape_scalebar_ticks = ToggleSwitch()
        self.shape_scalebar_ticks.setChecked(True)
        tkh.addWidget(tk_lab)
        tkh.addWidget(self.shape_scalebar_ticks)
        tkh.addStretch(1)
        sec.add_full(self.shape_ticks_row)

        fill_row = QWidget()
        fh2 = QHBoxLayout(fill_row)
        fh2.setContentsMargins(0, 0, 0, 0)
        fh2.setSpacing(8)
        fill_lab = QLabel("填充")
        fill_lab.setObjectName("FieldLabel")
        fill_lab.setFixedWidth(88)
        self.shape_fill_enabled = ToggleSwitch()
        self.shape_fill = ColorButton("#1D1D1F")
        fh2.addWidget(fill_lab)
        fh2.addWidget(self.shape_fill_enabled)
        fh2.addWidget(self.shape_fill, 1)
        sec.add_full(fill_row)

        self.shape_border = ColorButton("#1D1D1F")
        sec.add_field("边框颜色", self.shape_border)
        self.shape_border_style = QComboBox()
        for text, value in (("实线", "solid"), ("虚线", "dashed"), ("点线", "dotted")):
            self.shape_border_style.addItem(text, value)
        sec.add_field("边框样式", self.shape_border_style)
        self.shape_border_width = QDoubleSpinBox()
        self.shape_border_width.setRange(0.0, 5.0)
        self.shape_border_width.setSingleStep(0.1)
        self.shape_border_width.setDecimals(2)
        self.shape_border_width.setSuffix(" pt")
        self.shape_border_width.setKeyboardTracking(False)
        sec.add_field("边框粗细", self.shape_border_width)

        layer_row = QWidget()
        lh = QHBoxLayout(layer_row)
        lh.setContentsMargins(0, 0, 0, 0)
        lh.setSpacing(8)
        layer_lab = QLabel("在图片上层")
        layer_lab.setObjectName("FieldLabel")
        layer_lab.setFixedWidth(88)
        self.shape_on_top = ToggleSwitch()
        lh.addWidget(layer_lab)
        lh.addWidget(self.shape_on_top)
        lh.addStretch(1)
        sec.add_full(layer_row)

        self.shape_label = MultiLineEdit("可选：支持多行（Enter 换行）与自动折行", height=60)
        sec.add_field("文字", self.shape_label)
        self.shape_label_align = QComboBox()
        for text, value in (("居中", "center"), ("左对齐", "left"), ("右对齐", "right")):
            self.shape_label_align.addItem(text, value)
        sec.add_field("对齐方式", self.shape_label_align)
        wrap_row = QWidget()
        wrh = QHBoxLayout(wrap_row)
        wrh.setContentsMargins(0, 0, 0, 0)
        wrh.setSpacing(8)
        wrap_lab = QLabel("自动换行")
        wrap_lab.setObjectName("FieldLabel")
        wrap_lab.setFixedWidth(88)
        self.shape_label_wrap = ToggleSwitch()
        self.shape_label_wrap.setChecked(True)
        wrh.addWidget(wrap_lab)
        wrh.addWidget(self.shape_label_wrap)
        wrh.addStretch(1)
        sec.add_full(wrap_row)
        self.shape_label_font = QComboBox()
        for label, family in FONT_CHOICES:
            self.shape_label_font.addItem(label, family)
        sec.add_field("文字字体", self.shape_label_font)
        self.shape_label_place = QComboBox()
        for text, value in (
            ("内部居中", "inside"), ("上方", "above"), ("下方", "below"),
            ("左侧", "left"), ("右侧", "right"), ("自由位置", "free"),
        ):
            self.shape_label_place.addItem(text, value)
        sec.add_field("文字位置", self.shape_label_place)
        self.shape_label_dx = SliderRow("水平偏移", -40.0, 40.0, 0.0, 0.5, " mm", 1)
        self.shape_label_dy = SliderRow("垂直偏移", -40.0, 40.0, 0.0, 0.5, " mm", 1)
        sec.add_full(self.shape_label_dx)
        sec.add_full(self.shape_label_dy)
        self.shape_label_size = QDoubleSpinBox()
        self.shape_label_size.setRange(5.0, 36.0)
        self.shape_label_size.setSingleStep(0.5)
        self.shape_label_size.setDecimals(1)
        self.shape_label_size.setSuffix(" pt")
        self.shape_label_size.setKeyboardTracking(False)
        sec.add_field("文字字号", self.shape_label_size)
        auto_text = QWidget()
        ath = QHBoxLayout(auto_text)
        ath.setContentsMargins(0, 0, 0, 0)
        ath.setSpacing(8)
        auto_lab = QLabel("自动文字颜色")
        auto_lab.setObjectName("FieldLabel")
        auto_lab.setFixedWidth(88)
        self.shape_label_auto = ToggleSwitch()
        ath.addWidget(auto_lab)
        ath.addWidget(self.shape_label_auto)
        ath.addStretch(1)
        sec.add_full(auto_text)
        self.shape_label_color = ColorButton("#FFFFFF")
        sec.add_field("文字颜色", self.shape_label_color)
        text_style = QWidget()
        th = QHBoxLayout(text_style)
        th.setContentsMargins(0, 0, 0, 0)
        th.setSpacing(16)
        self.shape_label_bold = ToggleSwitch()
        self.shape_label_italic = ToggleSwitch()
        for text, sw in (("加粗", self.shape_label_bold), ("斜体", self.shape_label_italic)):
            wrap = QHBoxLayout()
            wrap.setSpacing(7)
            lab = QLabel(text)
            lab.setObjectName("FieldLabel")
            wrap.addWidget(sw)
            wrap.addWidget(lab)
            wrap.addStretch(1)
            th.addLayout(wrap)
        sec.add_full(text_style)
        text_bg = QWidget()
        tbh = QHBoxLayout(text_bg)
        tbh.setContentsMargins(0, 0, 0, 0)
        tbh.setSpacing(8)
        bg_lab = QLabel("文字背景")
        bg_lab.setObjectName("FieldLabel")
        bg_lab.setFixedWidth(88)
        self.shape_label_bg_enabled = ToggleSwitch()
        self.shape_label_bg = ColorButton("#FFFFFF")
        tbh.addWidget(bg_lab)
        tbh.addWidget(self.shape_label_bg_enabled)
        tbh.addWidget(self.shape_label_bg, 1)
        sec.add_full(text_bg)
        self.shape_label_border_style = QComboBox()
        for text, value in (
            ("无边框", "none"), ("实线", "solid"),
            ("虚线", "dashed"), ("点线", "dotted"),
        ):
            self.shape_label_border_style.addItem(text, value)
        sec.add_field("文字边框", self.shape_label_border_style)
        self.shape_label_border_color = ColorButton("#000000")
        sec.add_field("文字边框色", self.shape_label_border_color)
        self.shape_label_border_width = QDoubleSpinBox()
        self.shape_label_border_width.setRange(0.0, 4.0)
        self.shape_label_border_width.setSingleStep(0.1)
        self.shape_label_border_width.setDecimals(2)
        self.shape_label_border_width.setSuffix(" pt")
        self.shape_label_border_width.setKeyboardTracking(False)
        sec.add_field("文字边框粗细", self.shape_label_border_width)
        rotate_text = QWidget()
        rth = QHBoxLayout(rotate_text)
        rth.setContentsMargins(0, 0, 0, 0)
        rth.setSpacing(8)
        rt_lab = QLabel("随形状旋转")
        rt_lab.setObjectName("FieldLabel")
        rt_lab.setFixedWidth(88)
        self.shape_label_rotate = ToggleSwitch()
        rth.addWidget(rt_lab)
        rth.addWidget(self.shape_label_rotate)
        rth.addStretch(1)
        sec.add_full(rotate_text)

        self.shape_delete_btn = make_button("删除图形形状", "trash", danger=True)
        self.shape_delete_btn.clicked.connect(self._on_shape_delete)
        sec.add_full(self.shape_delete_btn)

        self.shape_detail_rows = [
            sec.grid.itemAtPosition(r, 0).widget()
            for r in range(self._shape_detail_start_row, sec._grid_rows)
            if sec.grid.itemAtPosition(r, 0) is not None
            and sec.grid.itemAtPosition(r, 0).widget() is not None
            and sec.grid.itemAtPosition(r, 0).widget() is not self.shape_ticks_row
        ]

        self.shape_widgets = [
            self.shape_kind, self.shape_w, self.shape_h,
            self.shape_rotation, self.shape_opacity, self.shape_flip,
            self.shape_scalebar_ticks,
            self.shape_fill_enabled, self.shape_fill, self.shape_border,
            self.shape_border_style, self.shape_border_width, self.shape_on_top,
            self.shape_label, self.shape_label_align, self.shape_label_wrap,
            self.shape_label_font, self.shape_label_place,
            self.shape_label_dx,
            self.shape_label_dy, self.shape_label_size, self.shape_label_auto,
            self.shape_label_color, self.shape_label_bold, self.shape_label_italic,
            self.shape_label_bg_enabled, self.shape_label_bg,
            self.shape_label_border_style, self.shape_label_border_color,
            self.shape_label_border_width, self.shape_label_rotate,
            self.shape_delete_btn,
        ]
        self._set_shape_enabled(False)
        return sec

    def _build_caption_section(self) -> Section:
        sec = Section("图注")

        self.caption_lang = SegmentedControl(["英文期刊 (Fig.)", "中文论文 (图)"])
        sec.add_full(self.caption_lang)

        self.caption_prefix = QLineEdit("Fig. 1.")
        sec.add_field("前缀", self.caption_prefix)

        self.caption_title = QLineEdit()
        self.caption_title.setPlaceholderText("可选：整图标题句，英文")
        sec.add_field("标题句", self.caption_title)

        self.caption_separator = QLineEdit("; ")
        sec.add_field("分图分隔符", self.caption_separator)

        self.caption_period = ToggleSwitch()
        self.caption_period.setChecked(True)
        row = QWidget()
        rh = QHBoxLayout(row)
        rh.setContentsMargins(0, 0, 0, 0)
        rh.setSpacing(8)
        lab = QLabel("结尾加句号")
        lab.setObjectName("FieldLabel")
        lab.setFixedWidth(88)
        rh.addWidget(lab)
        rh.addWidget(self.caption_period)
        rh.addStretch(1)
        sec.add_full(row)

        self.caption_preview = QPlainTextEdit()
        self.caption_preview.setObjectName("CaptionPreview")
        self.caption_preview.setReadOnly(True)
        self.caption_preview.setPlaceholderText(
            "当前没有图注：分图图注为空时不会生成"
        )
        self.caption_preview.setMinimumHeight(96)
        self.caption_preview.setMaximumHeight(150)
        font = QFont("Times New Roman")
        font.setPointSizeF(10.5)
        self.caption_preview.setFont(font)
        sec.add_full(self.caption_preview)

        self.caption_hint = QLabel("未填写的分图会被跳过；全部为空且无标题句时不生成图注")
        self.caption_hint.setObjectName("Hint")
        self.caption_hint.setWordWrap(True)
        sec.add_full(self.caption_hint)

        self.caption_copy_btn = make_button("复制图注", "copy", ghost=True)
        self.caption_copy_btn.clicked.connect(
            lambda: self.exportRequested.emit("caption")
        )
        self.caption_copy_btn.setEnabled(False)
        sec.add_full(self.caption_copy_btn)
        return sec

    def _build_panel_section(self) -> Section:
        sec = Section("当前图片")
        self.panel_hint = QLabel("在画布或左侧列表中选择一张图片")
        self.panel_hint.setObjectName("Hint")
        self.panel_hint.setWordWrap(True)
        sec.add_full(self.panel_hint)

        self.panel_name = QLabel("")
        self.panel_name.setObjectName("FieldLabel")
        self.panel_name.setWordWrap(True)
        self.panel_name.setVisible(False)
        sec.add_full(self.panel_name)

        self.panel_caption = QPlainTextEdit()
        self.panel_caption.setPlaceholderText(
            "可选：该分图的英文图注，填写后会进入整图图注…"
        )
        self.panel_caption.setMinimumHeight(104)
        sec.add_full(self.panel_caption)

        self.panel_break = ToggleSwitch()
        row = QWidget()
        rh = QHBoxLayout(row)
        rh.setContentsMargins(0, 0, 0, 0)
        rh.setSpacing(8)
        lab = QLabel("从此图另起一行")
        lab.setObjectName("FieldLabel")
        rh.addWidget(self.panel_break)
        rh.addWidget(lab)
        rh.addStretch(1)
        sec.add_full(row)

        self.panel_kind = QComboBox()
        for text, value in (
            ("自动识别", "auto"), ("图表", "chart"),
            ("示意图", "schematic"), ("照片", "photo"),
        ):
            self.panel_kind.addItem(text, value)
        sec.add_field("内容类型", self.panel_kind)

        self.panel_kind_hint = QLabel("")
        self.panel_kind_hint.setObjectName("Hint")
        self.panel_kind_hint.setWordWrap(True)
        sec.add_full(self.panel_kind_hint)

        show_row = QWidget()
        sh = QHBoxLayout(show_row)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.setSpacing(8)
        show_lab = QLabel("显示自动序号")
        show_lab.setObjectName("FieldLabel")
        self.panel_show_label = ToggleSwitch()
        self.panel_show_label.setChecked(True)
        sh.addWidget(self.panel_show_label)
        sh.addWidget(show_lab)
        sh.addStretch(1)
        sec.add_full(show_row)

        lock_row = QWidget()
        lh = QHBoxLayout(lock_row)
        lh.setContentsMargins(0, 0, 0, 0)
        lh.setSpacing(8)
        lock_lab = QLabel("锁定纵横比")
        lock_lab.setObjectName("FieldLabel")
        self.panel_aspect_locked = ToggleSwitch()
        self.panel_aspect_locked.setChecked(True)
        lh.addWidget(self.panel_aspect_locked)
        lh.addWidget(lock_lab)
        lh.addStretch(1)
        sec.add_full(lock_row)

        self.panel_fit = QComboBox()
        self.panel_fit.addItem("完整显示（留白）", "contain")
        self.panel_fit.addItem("填满裁切", "cover")
        sec.add_field("解锁适配", self.panel_fit)
        manual_hint = QLabel("仅在手动布局下缩放生效")
        manual_hint.setObjectName("Hint")
        sec.add_full(manual_hint)

        self.panel_label_override = QLineEdit()
        self.panel_label_override.setPlaceholderText("可选：手动序号，如 (b)")
        sec.add_field("覆盖序号", self.panel_label_override)

        self.panel_label_pos = QComboBox()
        self.panel_label_pos.addItem("跟随全局位置", "")
        for text, value in LABEL_POSITION_OPTIONS:
            self.panel_label_pos.addItem(text, value)
        sec.add_field("单图序号位置", self.panel_label_pos)

        self.crop_button = make_button("裁剪…", "image")
        self.crop_button.clicked.connect(self._on_crop)
        sec.add_full(self.crop_button)

        self.remove_button = make_button("移除这张图片", "trash", danger=True)
        sec.add_full(self.remove_button)

        self.panel_widgets = [
            self.panel_caption, self.panel_break, self.panel_kind,
            self.panel_show_label, self.panel_aspect_locked, self.panel_fit,
            self.panel_label_override, self.panel_label_pos,
            self.crop_button, self.remove_button,
        ]
        self._set_panel_enabled(False)
        return sec

    def _build_export_section(self) -> Section:
        sec = Section("导出")

        preset_row = QComboBox()
        preset_row.addItem("自定义 / 保持当前", None)
        preset_row.addItem("单栏 85 mm · 300 dpi", (85.0, 300))
        preset_row.addItem("单栏 85 mm · 600 dpi", (85.0, 600))
        preset_row.addItem("1.5 栏 120 mm · 300 dpi", (120.0, 300))
        preset_row.addItem("双栏 180 mm · 300 dpi", (180.0, 300))
        preset_row.addItem("双栏 180 mm · 600 dpi", (180.0, 600))
        preset_row.currentIndexChanged.connect(self._apply_journal_preset)
        self.journal_preset = preset_row
        sec.add_field("期刊预设", self.journal_preset)

        self.dpi_combo = QComboBox()
        self.dpi_combo.addItem("300 dpi（期刊常用）", 300)
        self.dpi_combo.addItem("600 dpi（线条图）", 600)
        sec.add_field("分辨率", self.dpi_combo)

        self.transparent = ToggleSwitch()
        row = QWidget()
        rh = QHBoxLayout(row)
        rh.setContentsMargins(0, 0, 0, 0)
        rh.setSpacing(8)
        lab = QLabel("透明背景")
        lab.setObjectName("FieldLabel")
        lab.setFixedWidth(88)
        rh.addWidget(lab)
        rh.addWidget(self.transparent)
        rh.addStretch(1)
        sec.add_full(row)

        self.export_info = QLabel("")
        self.export_info.setObjectName("Hint")
        self.export_info.setWordWrap(True)
        sec.add_full(self.export_info)

        self.png_btn = make_button("导出 PNG", "download", primary=True)
        self.tiff_btn = make_button("导出 TIFF", "download")
        self.pdf_btn = make_button("导出 PDF", "download")
        self.svg_btn = make_button("导出 SVG（矢量）", "download")
        self.copy_img_btn = make_button("复制图片到剪贴板", "copy")
        self.png_btn.clicked.connect(lambda: self.exportRequested.emit("png"))
        self.tiff_btn.clicked.connect(lambda: self.exportRequested.emit("tiff"))
        self.pdf_btn.clicked.connect(lambda: self.exportRequested.emit("pdf"))
        self.svg_btn.clicked.connect(lambda: self.exportRequested.emit("svg"))
        self.copy_img_btn.clicked.connect(lambda: self.exportRequested.emit("copy_image"))
        sec.add_full(self.png_btn)
        sec.add_full(self.tiff_btn)
        sec.add_full(self.pdf_btn)
        sec.add_full(self.svg_btn)
        sec.add_full(self.copy_img_btn)
        return sec

    def _apply_journal_preset(self) -> None:
        data = self.journal_preset.currentData()
        if not data or self.project is None:
            return
        width_mm, dpi = data
        self.settingsWillChange.emit("layout")
        self.width_spin.setValue(float(width_mm))
        self.project.layout.canvas_width_mm = float(width_mm)
        idx = self.dpi_combo.findData(int(dpi))
        if idx >= 0:
            self.dpi_combo.setCurrentIndex(idx)
        self.settingsChanged.emit("layout")
        self.exportOptionsChanged.emit()

    # ------------------------------------------------------------------
    # binding / signals
    # ------------------------------------------------------------------
    def bind(self, project: Project) -> None:
        self.project = project
        self._loading = True
        layout = project.layout
        labels = project.labels
        border = project.border
        caption = project.caption

        mode = layout.mode if layout.mode in MODE_ORDER else "auto"
        self.mode_control.setCurrentIndex(MODE_ORDER.index(mode))
        self.width_spin.setValue(layout.canvas_width_mm)
        self.gap_row.setValue(layout.gap_mm)
        self.margin_row.setValue(layout.margin_mm)
        idx = self.max_per_row.findData(layout.max_per_row)
        self.max_per_row.setCurrentIndex(idx if idx >= 0 else 2)
        self.vertical_row.setValue(layout.vertical_max_height_mm)
        self.auto_height_row.setValue(layout.auto_max_height_mm)
        self.grid_rows.setValue(layout.grid_rows)
        self.grid_cols.setValue(layout.grid_cols)
        self.grid_fit.setCurrentIndex(1 if layout.grid_fit == "cover" else 0)
        self.smart_guides.setChecked(bool(getattr(layout, "smart_guides", True)))
        self.allow_overlap.setChecked(bool(getattr(layout, "allow_overlap", False)))
        self._update_layout_visibility(mode)

        self.label_enabled.setChecked(labels.enabled)
        idx = self.label_format.findData(labels.fmt)
        self.label_format.setCurrentIndex(idx if idx >= 0 else 0)
        self.label_size.setValue(labels.size_pt)
        self.label_bold.setChecked(labels.bold)
        self.label_italic.setChecked(labels.italic)
        self._set_combo(self.label_position, labels.position)
        self.label_color.setColor(labels.color)
        self.offset_x.setValue(labels.offset_x_mm)
        self.offset_y.setValue(labels.offset_y_mm)
        self.label_halo.setChecked(labels.halo)
        self.halo_width.setValue(labels.halo_width_mm)
        self.label_bg_enabled.setChecked(bool(getattr(labels, "bg_enabled", False)))
        self.label_bg_color.setColor(getattr(labels, "bg_color", "#FFFFFF"))
        self.label_bg_color.setEnabled(bool(getattr(labels, "bg_enabled", False)))

        self.border_enabled.setChecked(border.enabled)
        self.border_width.setValue(border.width_pt)
        self.border_color.setColor(border.color)
        self.border_dashed.setChecked(border.dashed)
        self.dash_len.setValue(border.dash_mm)
        self.dash_gap.setValue(border.gap_mm)
        self.border_radius.setValue(border.radius_mm)
        self.border_padding.setValue(border.padding_mm)

        is_zh = getattr(caption, "language", "en") == "zh"
        self.caption_lang.setCurrentIndex(1 if is_zh else 0)
        self._apply_caption_lang_placeholders(is_zh)
        self.caption_prefix.setText(caption.prefix)
        self.caption_title.setText(caption.title)
        self.caption_separator.setText(caption.separator)
        self.caption_period.setChecked(caption.trailing_period)
        self._loading = False
        if not self._wired:
            self._wire()
            self._wired = True
        self.refresh_arrows(project)

    def _wire(self) -> None:
        self.mode_control.currentChanged.connect(self._on_layout)
        self.width_spin.valueChanged.connect(self._on_layout)
        self.gap_row.valueChanged.connect(self._on_layout)
        self.margin_row.valueChanged.connect(self._on_layout)
        self.max_per_row.currentIndexChanged.connect(self._on_layout)
        self.vertical_row.valueChanged.connect(self._on_layout)
        self.auto_height_row.valueChanged.connect(self._on_layout)
        self.grid_rows.valueChanged.connect(self._on_layout)
        self.grid_cols.valueChanged.connect(self._on_layout)
        self.grid_fit.currentIndexChanged.connect(self._on_layout)
        self.smart_guides.toggled.connect(self._on_layout)
        self.allow_overlap.toggled.connect(self._on_layout)

        self.label_enabled.toggled.connect(self._on_labels)
        self.label_format.currentIndexChanged.connect(self._on_labels)
        self.label_size.valueChanged.connect(self._on_labels)
        self.label_bold.toggled.connect(self._on_labels)
        self.label_italic.toggled.connect(self._on_labels)
        self.label_position.currentIndexChanged.connect(self._on_labels)
        self.label_color.colorChanged.connect(self._on_labels)
        self.offset_x.valueChanged.connect(self._on_labels)
        self.offset_y.valueChanged.connect(self._on_labels)
        self.label_halo.toggled.connect(self._on_labels)
        self.halo_width.valueChanged.connect(self._on_labels)
        self.label_bg_enabled.toggled.connect(self._on_labels)
        self.label_bg_color.colorChanged.connect(self._on_labels)

        self.border_enabled.toggled.connect(self._on_border)
        self.border_width.valueChanged.connect(self._on_border)
        self.border_color.colorChanged.connect(self._on_border)
        self.border_dashed.toggled.connect(self._on_border)
        self.dash_len.valueChanged.connect(self._on_border)
        self.dash_gap.valueChanged.connect(self._on_border)
        self.border_radius.valueChanged.connect(self._on_border)
        self.border_padding.valueChanged.connect(self._on_border)

        self.caption_lang.currentChanged.connect(self._on_caption_lang)
        self.caption_prefix.textChanged.connect(self._on_caption)
        self.caption_title.textChanged.connect(self._on_caption)
        self.caption_separator.textChanged.connect(self._on_caption)
        self.caption_period.toggled.connect(self._on_caption)

        self.dpi_combo.currentIndexChanged.connect(self.exportOptionsChanged.emit)
        self.transparent.toggled.connect(self.exportOptionsChanged.emit)

        self.panel_caption.textChanged.connect(self._on_panel)
        self.panel_break.toggled.connect(self._on_panel_layout)
        self.panel_kind.currentIndexChanged.connect(self._on_panel_content)
        self.panel_show_label.toggled.connect(self._on_panel_show_label)
        self.panel_aspect_locked.toggled.connect(self._on_panel_manual)
        self.panel_fit.currentIndexChanged.connect(self._on_panel_manual)
        self.panel_label_override.textChanged.connect(self._on_panel)
        self.panel_label_pos.currentIndexChanged.connect(self._on_panel_label_pos)
        self.remove_button.clicked.connect(self._on_remove)

        self.arrow_select.currentIndexChanged.connect(self._on_arrow_select)
        for combo in (
            self.arrow_from_side, self.arrow_to_side, self.arrow_style,
            self.arrow_head,
        ):
            combo.currentIndexChanged.connect(self._on_arrow)
        self.arrow_from_t.valueChanged.connect(self._on_arrow)
        self.arrow_to_t.valueChanged.connect(self._on_arrow)
        self.arrow_avoid.toggled.connect(self._on_arrow)
        self.arrow_hop.toggled.connect(self._on_arrow)
        self.arrow_hop_radius.valueChanged.connect(self._on_arrow)
        self.arrow_curvature.valueChanged.connect(self._on_arrow)
        self.arrow_color.colorChanged.connect(self._on_arrow)
        self.arrow_width.valueChanged.connect(self._on_arrow)
        self.arrow_dashed.toggled.connect(self._on_arrow)
        self.arrow_head_size.valueChanged.connect(self._on_arrow)
        self.arrow_start_head.toggled.connect(self._on_arrow)

        self.arrow_label.textChanged.connect(self._on_arrow)
        self.arrow_label_font.currentIndexChanged.connect(self._on_arrow)
        self.arrow_label_place.currentIndexChanged.connect(self._on_arrow)
        self.arrow_label_dx.valueChanged.connect(self._on_arrow)
        self.arrow_label_dy.valueChanged.connect(self._on_arrow)
        self.arrow_label_2.textChanged.connect(self._on_arrow)
        self.arrow_label_2_place.currentIndexChanged.connect(self._on_arrow)
        self.arrow_label_2_dx.valueChanged.connect(self._on_arrow)
        self.arrow_label_2_dy.valueChanged.connect(self._on_arrow)
        self.arrow_label_size.valueChanged.connect(self._on_arrow)
        self.arrow_label_bold.toggled.connect(self._on_arrow)
        self.arrow_label_italic.toggled.connect(self._on_arrow)
        self.arrow_label_color.colorChanged.connect(self._on_arrow)
        self.arrow_label_bg.colorChanged.connect(self._on_arrow)
        self.arrow_label_border_style.currentIndexChanged.connect(self._on_arrow)
        self.arrow_label_border_width.valueChanged.connect(self._on_arrow)
        self.arrow_label_border_color.colorChanged.connect(self._on_arrow)

        self.shape_kind.currentIndexChanged.connect(self._on_shape)
        self.shape_w.valueChanged.connect(self._on_shape)
        self.shape_h.valueChanged.connect(self._on_shape)
        self.shape_rotation.valueChanged.connect(self._on_shape)
        self.shape_opacity.valueChanged.connect(self._on_shape)
        self.shape_flip.toggled.connect(self._on_shape)
        self.shape_scalebar_ticks.toggled.connect(self._on_shape)
        self.shape_fill_enabled.toggled.connect(self._on_shape)
        self.shape_fill.colorChanged.connect(self._on_shape)
        self.shape_border.colorChanged.connect(self._on_shape)
        self.shape_border_style.currentIndexChanged.connect(self._on_shape)
        self.shape_border_width.valueChanged.connect(self._on_shape)
        self.shape_on_top.toggled.connect(self._on_shape)
        self.shape_label.textChanged.connect(self._on_shape)
        self.shape_label_align.currentIndexChanged.connect(self._on_shape)
        self.shape_label_wrap.toggled.connect(self._on_shape)
        self.shape_label_font.currentIndexChanged.connect(self._on_shape)
        self.shape_label_place.currentIndexChanged.connect(self._on_shape)
        self.shape_label_dx.valueChanged.connect(self._on_shape)
        self.shape_label_dy.valueChanged.connect(self._on_shape)
        self.shape_label_size.valueChanged.connect(self._on_shape)
        self.shape_label_auto.toggled.connect(self._on_shape)
        self.shape_label_color.colorChanged.connect(self._on_shape)
        self.shape_label_bold.toggled.connect(self._on_shape)
        self.shape_label_italic.toggled.connect(self._on_shape)
        self.shape_label_bg_enabled.toggled.connect(self._on_shape)
        self.shape_label_bg.colorChanged.connect(self._on_shape)
        self.shape_label_border_style.currentIndexChanged.connect(self._on_shape)
        self.shape_label_border_color.colorChanged.connect(self._on_shape)
        self.shape_label_border_width.valueChanged.connect(self._on_shape)
        self.shape_label_rotate.toggled.connect(self._on_shape)

    def _on_layout(self, *_args) -> None:
        if self._loading or self.project is None:
            return
        self.settingsWillChange.emit("layout")
        layout = self.project.layout
        layout.canvas_width_mm = float(self.width_spin.value())
        layout.gap_mm = float(self.gap_row.value())
        layout.margin_mm = float(self.margin_row.value())
        layout.mode = MODE_ORDER[max(0, min(4, self.mode_control.currentIndex()))]
        layout.max_per_row = int(self.max_per_row.currentData() or 4)
        layout.vertical_max_height_mm = float(self.vertical_row.value())
        layout.auto_max_height_mm = float(self.auto_height_row.value())
        layout.grid_rows = int(self.grid_rows.value())
        layout.grid_cols = int(self.grid_cols.value())
        layout.grid_fit = self.grid_fit.currentData() or "contain"
        layout.smart_guides = self.smart_guides.isChecked()
        layout.allow_overlap = self.allow_overlap.isChecked()
        self._update_layout_visibility(layout.mode)
        self.settingsChanged.emit("layout")

    def _update_layout_visibility(self, mode: str) -> None:
        self.grid_box.setVisible(mode == "grid")
        self.max_row_box.setVisible(mode in ("auto", "smart"))
        self.vertical_row.setVisible(mode in ("auto", "vertical"))
        self.auto_height_row.setVisible(mode == "auto")
        self.overlap_row.setVisible(mode == "manual")
        self.to_manual_btn.setVisible(mode != "manual")

    def _on_labels(self, *_args) -> None:
        if self._loading or self.project is None:
            return
        self.settingsWillChange.emit("labels")
        labels = self.project.labels
        labels.enabled = self.label_enabled.isChecked()
        labels.fmt = self.label_format.currentData() or "paren_lower"
        labels.size_pt = float(self.label_size.value())
        labels.bold = self.label_bold.isChecked()
        labels.italic = self.label_italic.isChecked()
        labels.position = self.label_position.currentData() or "inside"
        labels.color = self.label_color.color()
        labels.offset_x_mm = float(self.offset_x.value())
        labels.offset_y_mm = float(self.offset_y.value())
        labels.halo = self.label_halo.isChecked()
        labels.halo_width_mm = float(self.halo_width.value())
        labels.bg_enabled = self.label_bg_enabled.isChecked()
        labels.bg_color = self.label_bg_color.color()
        self.label_bg_color.setEnabled(labels.bg_enabled)
        self.settingsChanged.emit("labels")

    def _on_border(self, *_args) -> None:
        if self._loading or self.project is None:
            return
        self.settingsWillChange.emit("border")
        border = self.project.border
        border.enabled = self.border_enabled.isChecked()
        border.width_pt = float(self.border_width.value())
        border.color = self.border_color.color()
        border.dashed = self.border_dashed.isChecked()
        border.dash_mm = float(self.dash_len.value())
        border.gap_mm = float(self.dash_gap.value())
        border.radius_mm = float(self.border_radius.value())
        border.padding_mm = float(self.border_padding.value())
        self.settingsChanged.emit("border")

    def _apply_caption_lang_placeholders(self, is_zh: bool) -> None:
        if is_zh:
            self.caption_title.setPlaceholderText("可选：整图总标题，中文")
            self.panel_caption.setPlaceholderText("可选：该分图的中文或英文图注，填写后会进入整图图注…")
        else:
            self.caption_title.setPlaceholderText("可选：整图标题句，英文")
            self.panel_caption.setPlaceholderText("可选：该分图的英文图注，填写后会进入整图图注…")

    def _on_caption_lang(self, index: int) -> None:
        if self._loading or self.project is None:
            return
        is_zh = index == 1
        self.settingsWillChange.emit("caption")
        cap = self.project.caption
        cap.language = "zh" if is_zh else "en"
        self._loading = True
        if is_zh:
            if cap.prefix.strip() in ("Fig. 1.", "Figure 1."):
                cap.prefix = "图 1"
                self.caption_prefix.setText(cap.prefix)
            if cap.separator in ("; ", ";"):
                cap.separator = "；"
                self.caption_separator.setText(cap.separator)
        else:
            if cap.prefix.strip() in ("图 1", "图1", "图 1."):
                cap.prefix = "Fig. 1."
                self.caption_prefix.setText(cap.prefix)
            if cap.separator in ("；", "； "):
                cap.separator = "; "
                self.caption_separator.setText(cap.separator)
        self._apply_caption_lang_placeholders(is_zh)
        self._loading = False
        self.settingsChanged.emit("caption")

    def _on_caption(self, *_args) -> None:
        if self._loading or self.project is None:
            return
        self.settingsWillChange.emit("caption")
        cap = self.project.caption
        cap.language = "zh" if self.caption_lang.currentIndex() == 1 else "en"
        cap.prefix = self.caption_prefix.text()
        cap.title = self.caption_title.text()
        cap.separator = self.caption_separator.text()
        cap.trailing_period = self.caption_period.isChecked()
        self.settingsChanged.emit("caption")

    def _on_panel(self, *_args) -> None:
        if self._loading or self.panel is None:
            return
        self.settingsWillChange.emit("panel")
        self.panel.caption = self.panel_caption.toPlainText()
        self.panel.label_override = self.panel_label_override.text().strip()
        self.settingsChanged.emit("panel")

    def _on_panel_layout(self, *_args) -> None:
        if self._loading or self.panel is None:
            return
        self.settingsWillChange.emit("panel_layout")
        self.panel.break_before = self.panel_break.isChecked()
        self.settingsChanged.emit("panel_layout")

    def _on_panel_content(self, *_args) -> None:
        if self._loading or self.panel is None:
            return
        self.settingsWillChange.emit("panel_content")
        self.panel.content_kind = self.panel_kind.currentData() or "auto"
        self._update_kind_hint()
        self.settingsChanged.emit("panel_content")

    def _on_panel_show_label(self, checked: bool) -> None:
        if self._loading or self.panel is None:
            return
        self.settingsWillChange.emit("panel_labels")
        self.panel.show_label = bool(checked)
        self.settingsChanged.emit("panel_labels")

    def _on_panel_label_pos(self, *_args) -> None:
        if self._loading or self.panel is None:
            return
        self.settingsWillChange.emit("panel_labels")
        self.panel.label_position_override = self.panel_label_pos.currentData() or ""
        self.settingsChanged.emit("panel_labels")

    def _on_panel_manual(self, *_args) -> None:
        if self._loading or self.panel is None:
            return
        self.settingsWillChange.emit("panel_manual")
        self.panel.aspect_locked = self.panel_aspect_locked.isChecked()
        self.panel.fit_mode = self.panel_fit.currentData() or "contain"
        self._update_manual_controls()
        self.settingsChanged.emit("panel_manual")

    def _update_manual_controls(self) -> None:
        self.panel_fit.setEnabled(
            self.panel is not None and not self.panel_aspect_locked.isChecked()
        )

    def _update_kind_hint(self) -> None:
        if self.panel is None:
            self.panel_kind_hint.setText("")
            return
        kind = resolve_kind(self.panel)
        if self.panel.content_kind == "auto":
            self.panel_kind_hint.setText(f"自动识别：{KIND_LABELS.get(kind, kind)}")
        else:
            self.panel_kind_hint.setText(f"手动指定：{KIND_LABELS.get(kind, kind)}")

    def _on_remove(self) -> None:
        if self.panel is not None:
            self.removePanelRequested.emit(self.panel.id)

    def _on_crop(self) -> None:
        if self.panel is not None:
            self.cropRequested.emit(self.panel.id)

    # -- arrows ------------------------------------------------------------
    def refresh_arrows(self, project: Project, select_arrow_id: str | None = None) -> None:
        self.project = project
        self._loading = True
        prev_from = self.arrow_from.currentData()
        prev_to = self.arrow_to.currentData()
        prev_arrow = select_arrow_id or self.arrow_select.currentData()

        self.arrow_from.clear()
        self.arrow_to.clear()
        markers = project.markers()
        for panel, marker in zip(project.panels, markers):
            text = f"{marker}  {Path(panel.path).name}"
            self.arrow_from.addItem(text, panel.id)
            self.arrow_to.addItem(text, panel.id)
        self._restore_combo(self.arrow_from, prev_from, 0)
        self._restore_combo(self.arrow_to, prev_to, 1 if self.arrow_to.count() > 1 else 0)

        self.arrow_select.clear()
        marker_by_id = {p.id: m for p, m in zip(project.panels, markers)}
        for i, arrow in enumerate(project.arrows):
            text = (
                f"箭头 {i + 1}：{marker_by_id.get(arrow.from_panel, '?')}"
                f" → {marker_by_id.get(arrow.to_panel, '?')}"
            )
            self.arrow_select.addItem(text, arrow.id)
        if prev_arrow is not None:
            index = self.arrow_select.findData(prev_arrow)
            self.arrow_select.setCurrentIndex(index if index >= 0 else 0)
        elif self.arrow_select.count():
            self.arrow_select.setCurrentIndex(0)

        self.arrow = self._current_arrow()
        self._load_arrow(self.arrow)
        self.arrow_add_btn.setEnabled(len(project.panels) >= 2)
        self._loading = False

    def _restore_combo(self, combo: QComboBox, value, fallback: int) -> None:
        index = combo.findData(value) if value is not None else -1
        combo.setCurrentIndex(index if index >= 0 else min(fallback, combo.count() - 1))

    def _current_arrow(self) -> ArrowSettings | None:
        if self.project is None:
            return None
        arrow_id = self.arrow_select.currentData()
        for arrow in self.project.arrows:
            if arrow.id == arrow_id:
                return arrow
        return None

    def _load_arrow(self, arrow: ArrowSettings | None) -> None:
        self._set_arrow_enabled(arrow is not None)
        if arrow is None:
            return
        self._set_combo(self.arrow_from_side, arrow.from_side)
        self._set_combo(self.arrow_to_side, arrow.to_side)
        self.arrow_from_t.setValue(arrow.from_t * 100.0)
        self.arrow_to_t.setValue(arrow.to_t * 100.0)
        self.arrow_from_t.setEnabled(arrow.from_side != "auto")
        self.arrow_to_t.setEnabled(arrow.to_side != "auto")
        self.arrow_avoid.setChecked(arrow.avoid_obstacles)
        self.arrow_hop.setChecked(arrow.line_hop)
        self.arrow_hop_radius.setValue(arrow.hop_radius_mm)
        self._set_combo(self.arrow_style, arrow.style)
        self._set_combo(self.arrow_head, arrow.head_style)
        self.arrow_curvature.setValue(arrow.curvature)
        self.arrow_color.setColor(arrow.color)
        self.arrow_width.setValue(arrow.width_pt)
        self.arrow_dashed.setChecked(arrow.dashed)
        self.arrow_head_size.setValue(arrow.head_size_mm)
        self.arrow_start_head.setChecked(arrow.start_head)
        self.arrow_reset_wp_btn.setEnabled(
            arrow.style != "callout" and bool(getattr(arrow, "waypoints", None))
        )

        self.arrow_label.setText(arrow.label)
        self._set_combo(
            self.arrow_label_font,
            getattr(arrow, "label_font_family", DEFAULT_ANNOTATION_FONT),
        )
        self._set_combo(self.arrow_label_place, arrow.label_placement)
        self.arrow_label_dx.setValue(arrow.label_offset_x_mm)
        self.arrow_label_dy.setValue(arrow.label_offset_y_mm)
        self.arrow_label_2.setText(getattr(arrow, "label_secondary", ""))
        self._set_combo(
            self.arrow_label_2_place,
            getattr(arrow, "label_secondary_placement", "below"),
        )
        self.arrow_label_2_dx.setValue(getattr(arrow, "label_secondary_offset_x_mm", 0.0))
        self.arrow_label_2_dy.setValue(getattr(arrow, "label_secondary_offset_y_mm", 0.0))
        self.arrow_label_size.setValue(arrow.label_font_size_pt)
        self.arrow_label_bold.setChecked(arrow.label_bold)
        self.arrow_label_italic.setChecked(arrow.label_italic)
        self.arrow_label_color.setColor(arrow.label_color)
        self.arrow_label_bg.setColor(arrow.label_background)
        self._set_combo(self.arrow_label_border_style, arrow.label_border_style)
        self.arrow_label_border_width.setValue(arrow.label_border_width_pt)
        self.arrow_label_border_color.setColor(arrow.label_border_color)

    def _set_combo(self, combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        combo.setCurrentIndex(index if index >= 0 else 0)

    def _set_arrow_enabled(self, enabled: bool) -> None:
        if hasattr(self, "arrow_empty_hint"):
            self.arrow_empty_hint.setVisible(not enabled)
        for row in getattr(self, "arrow_detail_rows", ()):
            row.setVisible(enabled)
        for widget in self.arrow_fields:
            widget.setEnabled(enabled)
        for widget in self.arrow_text_fields:
            widget.setEnabled(enabled)
        if hasattr(self, "arrow_text_section"):
            show_tab = getattr(self, "_current_tab", 0) == 1
            self.arrow_text_section.setVisible(enabled and show_tab)

    def _on_arrow_select(self, *_args) -> None:
        if self._loading:
            return
        self._loading = True
        self.arrow = self._current_arrow()
        self._load_arrow(self.arrow)
        self._loading = False

    def select_arrow(self, arrow_id: str, reveal: bool = False) -> None:
        index = self.arrow_select.findData(arrow_id)
        if index < 0:
            return
        self._loading = True
        self.arrow_select.setCurrentIndex(index)
        self.arrow = self._current_arrow()
        self._load_arrow(self.arrow)
        self._loading = False
        if reveal and self.arrow is not None:
            self._reveal_section(self.arrow_section)

    def clear_arrow_selection(self) -> None:
        self._loading = True
        self.arrow_select.setCurrentIndex(-1)
        self.arrow = None
        self._set_arrow_enabled(False)
        self._loading = False

    def _on_arrow(self, *_args) -> None:
        if self._loading or self.arrow is None:
            return
        self.settingsWillChange.emit("arrows")
        arrow = self.arrow
        arrow.from_side = self.arrow_from_side.currentData() or "auto"
        arrow.to_side = self.arrow_to_side.currentData() or "auto"
        arrow.from_t = max(0.0, min(1.0, float(self.arrow_from_t.value()) / 100.0))
        arrow.to_t = max(0.0, min(1.0, float(self.arrow_to_t.value()) / 100.0))
        arrow.avoid_obstacles = self.arrow_avoid.isChecked()
        arrow.line_hop = self.arrow_hop.isChecked()
        arrow.hop_radius_mm = float(self.arrow_hop_radius.value())
        self.arrow_from_t.setEnabled(arrow.from_side != "auto")
        self.arrow_to_t.setEnabled(arrow.to_side != "auto")
        arrow.style = self.arrow_style.currentData() or "straight"
        arrow.curvature = float(self.arrow_curvature.value())
        arrow.color = self.arrow_color.color()
        arrow.width_pt = float(self.arrow_width.value())
        arrow.dashed = self.arrow_dashed.isChecked()
        arrow.head_style = self.arrow_head.currentData() or "triangle"
        arrow.head_size_mm = float(self.arrow_head_size.value())
        arrow.start_head = self.arrow_start_head.isChecked()
        arrow.label = self.arrow_label.text()
        arrow.label_font_family = (
            self.arrow_label_font.currentData() or DEFAULT_ANNOTATION_FONT
        )
        arrow.label_placement = self.arrow_label_place.currentData() or "free"
        arrow.label_offset_x_mm = float(self.arrow_label_dx.value())
        arrow.label_offset_y_mm = float(self.arrow_label_dy.value())
        arrow.label_secondary = self.arrow_label_2.text()
        arrow.label_secondary_placement = self.arrow_label_2_place.currentData() or "below"
        arrow.label_secondary_offset_x_mm = float(self.arrow_label_2_dx.value())
        arrow.label_secondary_offset_y_mm = float(self.arrow_label_2_dy.value())
        arrow.label_font_size_pt = float(self.arrow_label_size.value())
        arrow.label_bold = self.arrow_label_bold.isChecked()
        arrow.label_italic = self.arrow_label_italic.isChecked()
        arrow.label_color = self.arrow_label_color.color()
        arrow.label_background = self.arrow_label_bg.color()
        arrow.label_border_style = self.arrow_label_border_style.currentData() or "none"
        arrow.label_border_width_pt = float(self.arrow_label_border_width.value())
        arrow.label_border_color = self.arrow_label_border_color.color()
        self.settingsChanged.emit("arrows")

    def _on_arrow_reset_waypoints(self) -> None:
        if self.arrow is not None:
            self.arrowResetWaypointsRequested.emit(self.arrow.id)

    def _on_shape(self, *_args) -> None:
        if self._loading or self.shape is None:
            return
        self.settingsWillChange.emit("shape")
        shape = self.shape
        shape.kind = self.shape_kind.currentData() or "block"
        shape.w = float(self.shape_w.value())
        shape.h = float(self.shape_h.value())
        shape.rotation = float(self.shape_rotation.value())
        shape.opacity = max(0.05, min(1.0, float(self.shape_opacity.value()) / 100.0))
        shape.flip_h = self.shape_flip.isChecked()
        shape.scalebar_ticks = self.shape_scalebar_ticks.isChecked()
        self.shape_ticks_row.setVisible(shape.kind == "scalebar")
        shape.fill_enabled = self.shape_fill_enabled.isChecked()
        shape.fill_color = self.shape_fill.color()
        shape.border_color = self.shape_border.color()
        shape.border_style = self.shape_border_style.currentData() or "solid"
        shape.border_width_pt = float(self.shape_border_width.value())
        shape.on_top = self.shape_on_top.isChecked()
        shape.label = self.shape_label.text()
        shape.label_align = self.shape_label_align.currentData() or "center"
        shape.label_wrap = self.shape_label_wrap.isChecked()
        shape.label_font_family = (
            self.shape_label_font.currentData() or DEFAULT_ANNOTATION_FONT
        )
        shape.label_placement = self.shape_label_place.currentData() or "inside"
        shape.label_offset_x_mm = float(self.shape_label_dx.value())
        shape.label_offset_y_mm = float(self.shape_label_dy.value())
        shape.label_font_size_pt = float(self.shape_label_size.value())
        shape.label_color = self.shape_label_color.color()
        shape.label_auto_color = self.shape_label_auto.isChecked()
        shape.label_bold = self.shape_label_bold.isChecked()
        shape.label_italic = self.shape_label_italic.isChecked()
        shape.label_background_enabled = self.shape_label_bg_enabled.isChecked()
        shape.label_background = self.shape_label_bg.color()
        shape.label_border_style = self.shape_label_border_style.currentData() or "none"
        shape.label_border_color = self.shape_label_border_color.color()
        shape.label_border_width_pt = float(self.shape_label_border_width.value())
        shape.label_rotate_with_shape = self.shape_label_rotate.isChecked()
        self.shape_fill.setEnabled(shape.fill_enabled)
        self.shape_label_color.setEnabled(not shape.label_auto_color)
        self.shape_label_bg.setEnabled(shape.label_background_enabled)
        self.settingsChanged.emit("shape")

    def _on_shape_delete(self) -> None:
        if self.shape is not None:
            self.shapeDeleteRequested.emit(self.shape.id)

    def _load_shape(self, shape: GraphicShape) -> None:
        index = self.shape_kind.findData(shape.kind)
        self.shape_kind.setCurrentIndex(index if index >= 0 else 0)
        self.shape_w.setValue(shape.w)
        self.shape_h.setValue(shape.h)
        self.shape_rotation.setValue(shape.rotation)
        self.shape_opacity.setValue(shape.opacity * 100.0)
        self.shape_flip.setChecked(shape.flip_h)
        self.shape_scalebar_ticks.setChecked(bool(getattr(shape, "scalebar_ticks", True)))
        self.shape_ticks_row.setVisible(shape.kind == "scalebar")
        self.shape_fill_enabled.setChecked(shape.fill_enabled)
        self.shape_fill.setColor(shape.fill_color)
        self.shape_fill.setEnabled(shape.fill_enabled)
        self.shape_border.setColor(shape.border_color)
        self._set_combo(self.shape_border_style, shape.border_style)
        self.shape_border_width.setValue(shape.border_width_pt)
        self.shape_on_top.setChecked(shape.on_top)
        self.shape_label.setText(shape.label)
        self._set_combo(
            self.shape_label_align, getattr(shape, "label_align", "center")
        )
        self.shape_label_wrap.setChecked(getattr(shape, "label_wrap", True))
        self._set_combo(
            self.shape_label_font,
            getattr(shape, "label_font_family", DEFAULT_ANNOTATION_FONT),
        )
        self._set_combo(self.shape_label_place, shape.label_placement)
        self.shape_label_dx.setValue(shape.label_offset_x_mm)
        self.shape_label_dy.setValue(shape.label_offset_y_mm)
        self.shape_label_size.setValue(shape.label_font_size_pt)
        self.shape_label_auto.setChecked(shape.label_auto_color)
        self.shape_label_color.setColor(shape.label_color)
        self.shape_label_color.setEnabled(not shape.label_auto_color)
        self.shape_label_bold.setChecked(shape.label_bold)
        self.shape_label_italic.setChecked(shape.label_italic)
        self.shape_label_bg_enabled.setChecked(shape.label_background_enabled)
        self.shape_label_bg.setColor(shape.label_background)
        self.shape_label_bg.setEnabled(shape.label_background_enabled)
        self._set_combo(self.shape_label_border_style, shape.label_border_style)
        self.shape_label_border_color.setColor(shape.label_border_color)
        self.shape_label_border_width.setValue(shape.label_border_width_pt)
        self.shape_label_rotate.setChecked(shape.label_rotate_with_shape)

    def select_shape(self, shape: GraphicShape, reveal: bool = False) -> None:
        self.shape = shape
        self._loading = True
        self._set_shape_enabled(True)
        self._load_shape(shape)
        self._loading = False
        if reveal:
            self._reveal_section(self.shape_kind)

    def clear_shape_selection(self) -> None:
        self.shape = None
        self._set_shape_enabled(False)

    def _set_shape_enabled(self, enabled: bool) -> None:
        self.shape_hint.setVisible(not enabled)
        for row in getattr(self, "shape_detail_rows", ()):
            row.setVisible(enabled)
        if hasattr(self, "shape_ticks_row"):
            self.shape_ticks_row.setVisible(
                bool(enabled and self.shape is not None and self.shape.kind == "scalebar")
            )
        for widget in self.shape_widgets:
            widget.setEnabled(enabled)

    def _on_arrow_add(self) -> None:
        from_id = self.arrow_from.currentData()
        to_id = self.arrow_to.currentData()
        if from_id and to_id and from_id != to_id:
            self.arrowAddRequested.emit(from_id, to_id)

    def _on_arrow_remove(self) -> None:
        if self.arrow is not None:
            self.arrowRemoveRequested.emit(self.arrow.id)

    # ------------------------------------------------------------------
    # external updates
    # ------------------------------------------------------------------
    def set_selected_panel(
        self, panel: Panel | None, reveal: bool = False
    ) -> None:
        self.panel = panel
        self._loading = True
        if panel is None:
            self.panel_name.setVisible(False)
            self.panel_caption.setPlainText("")
            self.panel_break.setChecked(False)
            self.panel_kind.setCurrentIndex(0)
            self.panel_kind_hint.setText("")
            self.panel_show_label.setChecked(True)
            self.panel_aspect_locked.setChecked(True)
            self.panel_fit.setCurrentIndex(0)
            self._update_manual_controls()
            self.panel_label_override.setText("")
            self.panel_label_pos.setCurrentIndex(0)
            self._set_panel_enabled(False)
        else:
            self.panel_name.setVisible(True)
            self.refresh_panel_header()
            self.panel_caption.setPlainText(panel.caption)
            self.panel_break.setChecked(panel.break_before)
            index = self.panel_kind.findData(panel.content_kind)
            self.panel_kind.setCurrentIndex(index if index >= 0 else 0)
            self._update_kind_hint()
            self.panel_show_label.setChecked(panel.show_label)
            self.panel_aspect_locked.setChecked(panel.aspect_locked)
            index = self.panel_fit.findData(panel.fit_mode)
            self.panel_fit.setCurrentIndex(index if index >= 0 else 0)
            self._update_manual_controls()
            self.panel_label_override.setText(panel.label_override)
            self._set_combo(
                self.panel_label_pos,
                getattr(panel, "label_position_override", ""),
            )
            self._set_panel_enabled(True)
        self._loading = False
        if panel is not None and reveal:
            self._reveal_section(self.panel_section)

    def _reveal_section(self, section: QWidget | None) -> None:
        if section is None:
            return
        # Walk up to find the owning Section card so we can switch tabs & expand.
        owner = section
        while owner is not None and owner not in self._section_tab:
            owner = owner.parentWidget()
        if owner is not None:
            tab_idx = self._section_tab[owner]
            self.set_tab(tab_idx)
            if isinstance(owner, Section) and owner.is_collapsed():
                owner.set_collapsed(False)

        def scroll() -> None:
            if section.isHidden():
                return
            y = section.mapTo(self.widget(), QPoint(0, 0)).y()
            bar = self.verticalScrollBar()
            bar.setValue(max(0, min(bar.maximum(), y - 28)))

        QTimer.singleShot(0, scroll)

    def refresh_panel_header(self) -> None:
        if self.panel is None:
            return
        filename = self.panel.path.rsplit("\\", 1)[-1].rsplit("/", 1)[-1]
        marker = ""
        if self.project is not None and self.panel in self.project.panels:
            marker = f"{self.project.marker(self.project.panels.index(self.panel))}  "
        self.panel_name.setText(f"{marker}{filename}")

    def _set_panel_enabled(self, enabled: bool) -> None:
        self.panel_hint.setVisible(not enabled)
        for widget in self.panel_widgets:
            widget.setEnabled(enabled)
        if enabled:
            self._update_manual_controls()

    def set_caption_preview(self, text: str) -> None:
        if self.caption_preview.toPlainText() != text:
            self.caption_preview.setPlainText(text)
        has_caption = bool(text.strip())
        self.caption_copy_btn.setEnabled(has_caption)
        self.caption_copy_btn.setToolTip(
            "" if has_caption else "没有可复制的图注"
        )

    def set_export_info(self, text: str) -> None:
        self.export_info.setText(text)

    def set_layout_hint(self, text: str) -> None:
        self.layout_hint.setText(text)

    def export_dpi(self) -> int:
        return int(self.dpi_combo.currentData() or 300)

    def export_transparent(self) -> bool:
        return self.transparent.isChecked()

    def set_export_enabled(self, enabled: bool) -> None:
        self.png_btn.setEnabled(enabled)
        self.tiff_btn.setEnabled(enabled)
        self.pdf_btn.setEnabled(enabled)
        self.svg_btn.setEnabled(enabled)
        self.copy_img_btn.setEnabled(enabled)
        self.png_btn.setToolTip("" if enabled else "请先自动组图")
        self.pdf_btn.setToolTip("" if enabled else "请先自动组图")
