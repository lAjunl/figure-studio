"""Filled graphic arrows used as free-standing figure annotations."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPainterPathStroker,
    QPen, QPixmap, QPolygonF, QTransform,
)
from PySide6.QtWidgets import QGraphicsItem

from . import theme

SHAPE_LABELS = {
    "block": "单向块箭头",
    "double": "双向块箭头",
    "bent": "直角弯折箭头",
    "curved": "弧形块箭头",
    "cycle": "循环箭头",
    "chevron": "V 形箭头",
    "taper": "楔形箭头",
    "rect": "矩形",
    "round_rect": "圆角矩形",
    "ellipse": "圆 / 椭圆",
    "triangle": "三角形",
    "diamond": "菱形",
    "hexagon": "六边形",
    "parallelogram": "平行四边形",
    "cylinder": "圆柱体",
    "document": "文档",
    "bracket": "方括号",
    "brace": "花括号",
    "textbox": "文本框",
    "scalebar": "显微标尺",
}
SHAPE_GROUPS = (
    ("文字与箭头", ("textbox", "scalebar", "block", "double", "bent", "curved", "cycle", "chevron", "taper")),
    ("基础形状", ("rect", "round_rect", "ellipse", "triangle", "diamond", "hexagon", "parallelogram")),
    ("科研符号", ("cylinder", "document", "bracket", "brace")),
)
SHAPE_KINDS = tuple(SHAPE_LABELS)
MM_PER_INCH = 25.4

DEFAULT_ANNOTATION_FONT = "Times New Roman"
FONT_CHOICES = (
    ("Times New Roman", "Times New Roman"),
    ("Arial", "Arial"),
    ("微软雅黑", "Microsoft YaHei"),
    ("黑体", "SimHei"),
    ("宋体", "SimSun"),
)
_CJK_FALLBACKS = ("Microsoft YaHei", "SimSun", "Noto Sans CJK SC")


def annotation_font(family: str | None = None) -> QFont:
    """Build a font with CJK fallbacks for outlined annotation text."""
    family = family or DEFAULT_ANNOTATION_FONT
    font = QFont(family)
    families = [family]
    for fallback in _CJK_FALLBACKS:
        if fallback not in families:
            families.append(fallback)
    font.setFamilies(families)
    return font


def _polygon(w: float, h: float, points: list[tuple[float, float]]) -> QPainterPath:
    path = QPainterPath()
    path.setFillRule(Qt.WindingFill)
    path.addPolygon(QPolygonF([QPointF(x * w, y * h) for x, y in points]))
    path.closeSubpath()
    return path


def _block(w: float, h: float) -> QPainterPath:
    head = min(0.42 * w, 0.9 * h)
    return _polygon(w, h, [
        (0.0, 0.28), ((w - head) / w, 0.28), ((w - head) / w, 0.0),
        (1.0, 0.5), ((w - head) / w, 1.0), ((w - head) / w, 0.72),
        (0.0, 0.72),
    ])


def _double(w: float, h: float) -> QPainterPath:
    head = min(0.3 * w, 0.8 * h)
    return _polygon(w, h, [
        (0.0, 0.5), (head / w, 0.0), (head / w, 0.28),
        (1.0 - head / w, 0.28), (1.0 - head / w, 0.0),
        (1.0, 0.5), (1.0 - head / w, 1.0), (1.0 - head / w, 0.72),
        (head / w, 0.72), (head / w, 1.0),
    ])


def _bent(w: float, h: float) -> QPainterPath:
    horizontal = QPainterPath()
    horizontal.addRect(0.0, 0.56 * h, 0.72 * w, 0.22 * h)
    vertical = QPainterPath()
    vertical.addRect(0.46 * w, 0.17 * h, 0.24 * w, 0.61 * h)
    head = _polygon(w, h, [
        (0.38, 0.17), (0.82, 0.17), (0.60, 0.0),
    ])
    path = horizontal.united(vertical).united(head)
    path.setFillRule(Qt.WindingFill)
    return path


def _arc_arrow(
    w: float, h: float, start_angle: float, sweep: float, stroke_ratio: float
) -> QPainterPath:
    rect = QRectF(0.13 * w, 0.13 * h, 0.74 * w, 0.74 * h)
    center = QPainterPath()
    center.arcMoveTo(rect, start_angle)
    center.arcTo(rect, start_angle, sweep)
    width = max(0.8, min(w, h) * stroke_ratio)
    stroker = QPainterPathStroker()
    stroker.setWidth(width)
    stroker.setCapStyle(Qt.FlatCap)
    stroker.setJoinStyle(Qt.RoundJoin)
    band = stroker.createStroke(center)
    if center.isEmpty():
        return band
    end = center.pointAtPercent(1.0)
    before = center.pointAtPercent(0.97)
    dx, dy = end.x() - before.x(), end.y() - before.y()
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return band
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux
    head_len = max(1.2, min(w, h) * 0.19)
    half = max(0.9, min(w, h) * 0.12)
    head = QPainterPath()
    head.setFillRule(Qt.WindingFill)
    head.addPolygon(QPolygonF([
        QPointF(end.x() + ux * head_len, end.y() + uy * head_len),
        QPointF(end.x() + nx * half, end.y() + ny * half),
        QPointF(end.x() - nx * half, end.y() - ny * half),
    ]))
    head.closeSubpath()
    path = band.united(head)
    path.setFillRule(Qt.WindingFill)
    return path


def _curved(w: float, h: float) -> QPainterPath:
    return _arc_arrow(w, h, 205.0, -145.0, 0.16)


def _cycle(w: float, h: float) -> QPainterPath:
    return _arc_arrow(w, h, 42.0, -300.0, 0.14)


def _chevron(w: float, h: float) -> QPainterPath:
    return _polygon(w, h, [
        (0.0, 0.2), (0.62, 0.2), (0.96, 0.5),
        (0.62, 0.8), (0.0, 0.8), (0.24, 0.5),
    ])


def _taper(w: float, h: float) -> QPainterPath:
    return _polygon(w, h, [
        (0.0, 0.06), (0.54, 0.16), (1.0, 0.5),
        (0.54, 0.84), (0.0, 0.94), (0.18, 0.5),
    ])


def _rect(w: float, h: float) -> QPainterPath:
    path = QPainterPath()
    path.addRect(0, 0, w, h)
    return path


def _round_rect(w: float, h: float) -> QPainterPath:
    path = QPainterPath()
    radius = min(w, h) * 0.16
    path.addRoundedRect(QRectF(0, 0, w, h), radius, radius)
    return path


def _ellipse(w: float, h: float) -> QPainterPath:
    path = QPainterPath()
    path.addEllipse(QRectF(0, 0, w, h))
    return path


def _triangle(w: float, h: float) -> QPainterPath:
    return _polygon(w, h, [(0.5, 0.0), (1.0, 1.0), (0.0, 1.0)])


def _diamond(w: float, h: float) -> QPainterPath:
    return _polygon(w, h, [(0.5, 0.0), (1.0, 0.5), (0.5, 1.0), (0.0, 0.5)])


def _hexagon(w: float, h: float) -> QPainterPath:
    return _polygon(w, h, [
        (0.25, 0.0), (0.75, 0.0), (1.0, 0.5),
        (0.75, 1.0), (0.25, 1.0), (0.0, 0.5),
    ])


def _parallelogram(w: float, h: float) -> QPainterPath:
    return _polygon(w, h, [(0.22, 0.0), (1.0, 0.0), (0.78, 1.0), (0.0, 1.0)])


def _cylinder(w: float, h: float) -> QPainterPath:
    path = QPainterPath()
    top = QRectF(0, 0, w, 0.28 * h)
    bottom = QRectF(0, 0.72 * h, w, 0.28 * h)
    path.moveTo(0, 0.14 * h)
    path.arcTo(top, 180, -180)
    path.lineTo(w, 0.86 * h)
    path.arcTo(bottom, 0, -180)
    path.closeSubpath()
    return path


def _document(w: float, h: float) -> QPainterPath:
    path = QPainterPath()
    path.moveTo(0, 0)
    path.lineTo(w, 0)
    path.lineTo(w, 0.82 * h)
    path.cubicTo(0.72 * w, 0.96 * h, 0.54 * w, 0.74 * h, 0.3 * w, 0.86 * h)
    path.cubicTo(0.2 * w, 0.91 * h, 0.08 * w, 0.89 * h, 0, 0.92 * h)
    path.closeSubpath()
    return path


def _bracket(w: float, h: float) -> QPainterPath:
    thick = max(1.5, min(w * 0.28, h * 0.075))
    return _polygon(w, h, [
        (0.0, 0.0), (1.0, 0.0), (1.0, thick / h),
        (thick / w, thick / h), (thick / w, 1.0 - thick / h),
        (1.0, 1.0 - thick / h), (1.0, 1.0), (0.0, 1.0),
    ])


def _brace(w: float, h: float) -> QPainterPath:
    center = QPainterPath()
    center.moveTo(0.82 * w, 0.0)
    center.cubicTo(0.58 * w, 0.02 * h, 0.60 * w, 0.16 * h, 0.60 * w, 0.33 * h)
    center.cubicTo(0.60 * w, 0.44 * h, 0.50 * w, 0.50 * h, 0.28 * w, 0.50 * h)
    center.cubicTo(0.50 * w, 0.50 * h, 0.60 * w, 0.56 * h, 0.60 * w, 0.67 * h)
    center.cubicTo(0.60 * w, 0.84 * h, 0.58 * w, 0.98 * h, 0.82 * w, h)
    width = max(1.0, min(w, h) * 0.10)
    stroker = QPainterPathStroker()
    stroker.setWidth(width)
    stroker.setCapStyle(Qt.FlatCap)
    stroker.setJoinStyle(Qt.RoundJoin)
    path = stroker.createStroke(center)
    path.setFillRule(Qt.WindingFill)
    return path


def _textbox(w: float, h: float) -> QPainterPath:
    path = QPainterPath()
    path.addRect(0, 0, w, h)
    return path


def _scalebar(w: float, h: float, ticks: bool = True) -> QPainterPath:
    bar_h = max(0.75, min(h * (0.26 if ticks else 0.48), 3.2))
    bar = QPainterPath()
    bar.addRect(0.0, (h - bar_h) / 2.0, w, bar_h)
    if not ticks:
        bar.setFillRule(Qt.WindingFill)
        return bar
    tick_w = max(0.65, min(w * 0.08, bar_h * 0.95))
    tick_top = h * 0.08
    tick_h = max(bar_h, h * 0.84)
    left_tick = QPainterPath()
    left_tick.addRect(0.0, tick_top, tick_w, tick_h)
    right_tick = QPainterPath()
    right_tick.addRect(max(0.0, w - tick_w), tick_top, tick_w, tick_h)
    out = bar.united(left_tick).united(right_tick)
    out.setFillRule(Qt.WindingFill)
    return out


def build_shape_path(kind: str, w: float, h: float, ticks: bool = True) -> QPainterPath:
    w, h = max(1.0, float(w)), max(1.0, float(h))
    if kind == "scalebar":
        return _scalebar(w, h, ticks=ticks)
    builder = {
        "block": _block, "double": _double, "bent": _bent,
        "curved": _curved, "cycle": _cycle, "chevron": _chevron,
        "taper": _taper, "rect": _rect, "round_rect": _round_rect,
        "ellipse": _ellipse, "triangle": _triangle, "diamond": _diamond,
        "hexagon": _hexagon, "parallelogram": _parallelogram,
        "cylinder": _cylinder, "document": _document,
        "bracket": _bracket, "brace": _brace,
        "textbox": _textbox,
    }.get(kind, _block)
    path = builder(w, h)
    path.setFillRule(Qt.WindingFill)
    return path


def _wrap_line(paragraph: str, metrics: QFontMetricsF, max_px: float) -> list[str]:
    """Wrap one paragraph to fit within ``max_px`` using word then char breaks."""
    if not paragraph:
        return [""]
    if max_px <= 0 or metrics.horizontalAdvance(paragraph) <= max_px:
        return [paragraph]

    lines: list[str] = []
    current = ""
    i = 0
    n = len(paragraph)
    while i < n:
        ch = paragraph[i]
        # Keep whitespace runs attached nicely when starting a new line
        if ch.isspace():
            if not current:
                i += 1
                continue
            cand = current + ch
            if metrics.horizontalAdvance(cand) <= max_px:
                current = cand
                i += 1
            else:
                lines.append(current.rstrip())
                current = ""
                i += 1
            continue

        # Collect a word-like ASCII run so English words don't split mid-word
        if ord(ch) < 128 and not ch.isspace():
            j = i
            while j < n and ord(paragraph[j]) < 128 and not paragraph[j].isspace():
                j += 1
            token = paragraph[i:j]
            i = j
        else:
            token = ch
            i += 1

        cand = current + token
        if metrics.horizontalAdvance(cand) <= max_px:
            current = cand
            continue

        if current:
            lines.append(current.rstrip())
            current = ""

        # If a single token is wider than max_px, split it character by character
        if metrics.horizontalAdvance(token) <= max_px:
            current = token
        else:
            chunk = ""
            for tc in token:
                if chunk and metrics.horizontalAdvance(chunk + tc) > max_px:
                    lines.append(chunk)
                    chunk = tc
                else:
                    chunk += tc
            current = chunk

    if current or not lines:
        lines.append(current.rstrip())
    return lines


def text_path(
    text: str,
    size_pt: float,
    bold: bool,
    italic: bool,
    family: str = DEFAULT_ANNOTATION_FONT,
    max_width_mm: float | None = None,
    align: str = "center",
    line_spacing: float = 1.25,
) -> QPainterPath:
    """Build outlined vector text path supporting newlines and optional wrapping."""
    font = annotation_font(family)
    font.setPixelSize(100)
    font.setBold(bold)
    font.setItalic(italic)
    metrics = QFontMetricsF(font)
    em_mm = max(0.5, size_pt * MM_PER_INCH / 72.0)
    scale = em_mm / 100.0
    max_px = (max_width_mm / scale) if (max_width_mm and max_width_mm > 0) else 0.0

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    wrapped_lines: list[str] = []
    for paragraph in normalized.split("\n"):
        wrapped_lines.extend(_wrap_line(paragraph, metrics, max_px))

    if not wrapped_lines:
        return QPainterPath()

    widths = [metrics.horizontalAdvance(line) for line in wrapped_lines]
    max_line_w = max(widths) if widths else 0.0
    line_step_px = 100.0 * max(1.0, float(line_spacing))

    path = QPainterPath()
    for idx, (line, line_w) in enumerate(zip(wrapped_lines, widths)):
        if not line:
            continue
        if align == "left":
            x = 0.0
        elif align == "right":
            x = max_line_w - line_w
        else:
            x = (max_line_w - line_w) / 2.0
        y = idx * line_step_px
        path.addText(x, y, font, line)

    transform = QTransform()
    transform.scale(scale, scale)
    path = transform.map(path)
    bounds = path.boundingRect()
    if not bounds.isEmpty():
        path.translate(-bounds.left(), -bounds.top())
    return path


def shape_icon(kind: str, size: int = 38) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    if kind == "textbox":
        pen = QPen(QColor(theme.TEXT_2), 1.4, Qt.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(QRectF(4, 7, size - 8, size - 14), 4, 4)
        font = annotation_font("Times New Roman")
        font.setBold(True)
        font.setPixelSize(int(size * 0.56))
        painter.setFont(font)
        painter.setPen(QColor(theme.TEXT))
        painter.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, "T")
        painter.end()
        return pixmap
    if kind == "scalebar":
        font = annotation_font("Times New Roman")
        font.setBold(True)
        font.setPixelSize(max(9, int(size * 0.29)))
        painter.setFont(font)
        painter.setPen(QColor(theme.TEXT))
        painter.drawText(QRectF(0, 3, size, size * 0.45), Qt.AlignCenter, "μm")
        pen = QPen(QColor(theme.TEXT), 2.2, Qt.SolidLine, Qt.FlatCap)
        painter.setPen(pen)
        y = size * 0.68
        x0, x1 = 6.0, size - 6.0
        painter.drawLine(QPointF(x0, y), QPointF(x1, y))
        painter.drawLine(QPointF(x0, y - 4.5), QPointF(x0, y + 4.5))
        painter.drawLine(QPointF(x1, y - 4.5), QPointF(x1, y + 4.5))
        painter.end()
        return pixmap
    path = build_shape_path(kind, 32.0, 20.0)
    bounds = path.boundingRect()
    if bounds.width() > 0 and bounds.height() > 0:
        scale = min((size - 8) / bounds.width(), (size - 8) / bounds.height())
        painter.translate(
            (size - bounds.width() * scale) / 2,
            (size - bounds.height() * scale) / 2,
        )
        painter.scale(scale, scale)
        painter.translate(-bounds.left(), -bounds.top())
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(theme.TEXT))
        painter.drawPath(path)
    painter.end()
    return pixmap


class GraphicShapeItem(QGraphicsItem):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self._w = max(1.0, settings.w)
        self._h = max(1.0, settings.h)
        self._path = QPainterPath()
        self._label_path = QPainterPath()
        self._label_box = QRectF()
        self._has_label = False
        self._label_offset_override: tuple[float, float] | None = None
        self._margin = 0.0
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self._build()

    def _build(self) -> None:
        self.prepareGeometryChange()
        path = build_shape_path(
            self.settings.kind,
            self._w,
            self._h,
            ticks=bool(getattr(self.settings, "scalebar_ticks", True)),
        )
        if self.settings.flip_h:
            flip = QTransform()
            flip.translate(self._w, 0)
            flip.scale(-1, 1)
            path = flip.map(path)
        self._path = path
        self.setTransformOriginPoint(self._w / 2, self._h / 2)
        self.setRotation(self.settings.rotation)
        self.setZValue(25 if self.settings.on_top else 5)
        self._build_label()

    def sync_from_model(self, settings, margin: float) -> None:
        self.settings = settings
        self._margin = margin
        self._w = max(1.0, settings.w)
        self._h = max(1.0, settings.h)
        self.setPos(margin + settings.x, margin + settings.y)
        self._build()

    def set_preview_geometry(
        self, x: float, y: float, w: float, h: float, rotation: float
    ) -> None:
        self._w = max(1.0, w)
        self._h = max(1.0, h)
        self.setPos(self._margin + x, self._margin + y)
        self._build()
        self.setRotation(rotation)

    def scene_geometry(self) -> tuple[float, float, float, float, float]:
        return (
            self.pos().x() - self._margin,
            self.pos().y() - self._margin,
            self._w,
            self._h,
            self.rotation(),
        )

    def _inner_text_width(self, pad: float) -> float | None:
        if not getattr(self.settings, "label_wrap", True):
            return None
        if (self.settings.label_placement or "inside") != "inside":
            return None
        kind = self.settings.kind
        if kind in ("ellipse", "diamond", "hexagon"):
            ratio = 0.72
        elif kind in ("triangle",):
            ratio = 0.62
        elif kind in ("block", "double", "chevron", "taper"):
            ratio = 0.78
        elif kind in ("textbox",):
            ratio = 0.96
        else:
            ratio = 0.88
        return max(3.0, (self._w - pad * 2.0) * ratio)

    def _build_label(self) -> None:
        self._has_label = False
        self._label_path = QPainterPath()
        self._label_box = QRectF()
        text = self.settings.label.strip()
        if not text:
            return
        pad = max(0.0, self.settings.label_padding_mm)
        max_w = self._inner_text_width(pad)
        align = getattr(self.settings, "label_align", "center") or "center"
        path = text_path(
            text, self.settings.label_font_size_pt,
            self.settings.label_bold, self.settings.label_italic,
            getattr(self.settings, "label_font_family", DEFAULT_ANNOTATION_FONT),
            max_width_mm=max_w,
            align=align,
        )
        bounds = path.boundingRect()
        box_w = bounds.width() + pad * 2
        box_h = bounds.height() + pad * 2
        gap = max(1.2, pad + 0.8)
        placement = self.settings.label_placement or "inside"
        if placement == "above":
            center = QPointF(self._w / 2, -gap - box_h / 2)
        elif placement == "below":
            center = QPointF(self._w / 2, self._h + gap + box_h / 2)
        elif placement == "left":
            center = QPointF(-gap - box_w / 2, self._h / 2)
        elif placement == "right":
            center = QPointF(self._w + gap + box_w / 2, self._h / 2)
        else:
            center = QPointF(self._w / 2, self._h / 2)
        ox, oy = (
            self._label_offset_override
            if self._label_offset_override is not None
            else (self.settings.label_offset_x_mm, self.settings.label_offset_y_mm)
        )
        center += QPointF(ox, oy)
        box = QRectF(
            center.x() - box_w / 2, center.y() - box_h / 2, box_w, box_h
        )
        path.translate(box.left() + pad, box.top() + pad)
        self._label_path = path
        self._label_box = box
        self._has_label = True

    def set_label_offset_override(self, offset: tuple[float, float] | None) -> None:
        self.prepareGeometryChange()
        self._label_offset_override = offset
        self._build_label()
        self.update()

    def _label_pen(self, style: str) -> Qt.PenStyle:
        return {
            "solid": Qt.SolidLine, "dashed": Qt.DashLine,
            "dotted": Qt.DotLine,
        }.get(style, Qt.SolidLine)

    def _draw_label(self, painter: QPainter) -> None:
        if not self._has_label:
            return
        painter.save()
        if not self.settings.label_rotate_with_shape and abs(self.rotation()) > 1e-6:
            center = self._label_box.center()
            painter.translate(center)
            painter.rotate(-self.rotation())
            painter.translate(-center)
        if self.settings.label_background_enabled:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(self.settings.label_background))
            painter.drawRoundedRect(self._label_box, 0.8, 0.8)
        if (
            self.settings.label_border_style
            and self.settings.label_border_style != "none"
        ):
            width = max(
                0.03,
                self.settings.label_border_width_pt * MM_PER_INCH / 72.0,
            )
            pen = QPen(QColor(self.settings.label_border_color))
            pen.setWidthF(width)
            pen.setStyle(self._label_pen(self.settings.label_border_style))
            pen.setJoinStyle(Qt.MiterJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(self._label_box, 0.8, 0.8)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(self._label_color()))
        painter.drawPath(self._label_path)
        painter.restore()

    def _label_color(self) -> str:
        if not getattr(self.settings, "label_auto_color", True):
            return self.settings.label_color
        if self.settings.label_background_enabled:
            color = QColor(self.settings.label_background)
        elif (
            self.settings.label_placement == "inside"
            and self.settings.fill_enabled
        ):
            color = QColor(self.settings.fill_color)
        else:
            color = QColor("#FFFFFF")
        luminance = (
            0.2126 * color.redF() + 0.7152 * color.greenF() + 0.0722 * color.blueF()
        )
        return "#FFFFFF" if luminance < 0.55 else "#1D1D1F"

    def _effective_label_rect(self, tight_ink: bool = False) -> QRectF:
        if not self._has_label:
            return QRectF()
        has_box = bool(
            self.settings.label_background_enabled
            or (self.settings.label_border_style and self.settings.label_border_style != "none")
        )
        base = QRectF(self._label_box) if (has_box or not tight_ink) else self._label_path.boundingRect()
        if self.settings.label_border_style and self.settings.label_border_style != "none":
            half = max(0.03, self.settings.label_border_width_pt * MM_PER_INCH / 72.0) / 2.0
            base = base.adjusted(-half, -half, half, half)
        if not self.settings.label_rotate_with_shape and abs(self.rotation()) > 1e-6:
            center = self._label_box.center()
            tr = QTransform()
            tr.translate(center.x(), center.y())
            tr.rotate(-self.rotation())
            tr.translate(-center.x(), -center.y())
            base = tr.mapRect(base)
        return base

    def _export_extent(self) -> QRectF:
        """Exact painted extent without editor selection or hit-test slack."""
        has_body = bool(self.settings.fill_enabled or self.settings.border_width_pt > 0)
        rect = QRectF()
        if has_body:
            half = max(0.0, self.settings.border_width_pt * MM_PER_INCH / 72.0) / 2.0
            rect = self._path.boundingRect().adjusted(-half, -half, half, half)
        if self._has_label:
            lrect = self._effective_label_rect(tight_ink=True)
            rect = lrect if rect.isNull() else rect.united(lrect)
        return rect

    def external_label_contains(self, scene_pos: QPointF) -> bool:
        """True if ``scene_pos`` hits an external (non-inside) shape label."""
        if not self._has_label:
            return False
        if (self.settings.label_placement or "inside") == "inside":
            return False
        local = self.mapFromScene(scene_pos)
        return self._effective_label_rect(tight_ink=False).adjusted(-0.5, -0.5, 0.5, 0.5).contains(local)

    def boundingRect(self) -> QRectF:
        pen = max(0.0, self.settings.border_width_pt * MM_PER_INCH / 72.0)
        rect = self._path.boundingRect().adjusted(
            -pen - 1.0, -pen - 1.0, pen + 1.0, pen + 1.0
        )
        if self._has_label:
            lrect = self._effective_label_rect(tight_ink=False)
            rect = rect.united(lrect.adjusted(-0.6, -0.6, 0.6, 0.6))
        return rect

    def shape(self) -> QPainterPath:
        path = QPainterPath(self._path)
        if self.settings.kind in ("textbox", "scalebar"):
            path.addRect(QRectF(0, 0, self._w, self._h))
        if self._has_label:
            path.addRect(self._effective_label_rect(tight_ink=False).adjusted(-0.4, -0.4, 0.4, 0.4))
        return path

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setOpacity(max(0.05, min(1.0, self.settings.opacity)))
        if self.settings.fill_enabled:
            painter.setBrush(QColor(self.settings.fill_color))
        else:
            painter.setBrush(Qt.NoBrush)
        border = max(0.0, self.settings.border_width_pt * MM_PER_INCH / 72.0)
        if border > 0:
            pen = QPen(QColor(self.settings.border_color))
            pen.setWidthF(border)
            pen.setJoinStyle(Qt.RoundJoin)
            pen.setCapStyle(Qt.RoundCap)
            pen.setStyle(self._label_pen(self.settings.border_style))
            painter.setPen(pen)
        else:
            painter.setPen(Qt.NoPen)
        painter.drawPath(self._path)
        self._draw_label(painter)

        if self.isSelected():
            painter.setOpacity(1.0)
            pen = QPen(QColor(theme.ACCENT), 0)
            pen.setCosmetic(True)
            pen.setWidthF(1.4)
            pen.setStyle(Qt.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(QRectF(0, 0, self._w, self._h).adjusted(-0.7, -0.7, 0.7, 0.7))
