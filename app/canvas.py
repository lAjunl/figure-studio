"""Millimetre-accurate canvas widgets and panel rendering."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from PySide6.QtCore import (
    QEasingCurve, QEvent, QPointF, QRectF, Qt, QVariantAnimation, Signal,
)
from PySide6.QtGui import (
    QColor, QFont, QGuiApplication, QImage, QKeySequence, QPainter,
    QPainterPath, QPainterPathStroker, QPen, QPolygonF, QTransform,
)
from PySide6.QtWidgets import (
    QGraphicsItem, QGraphicsPathItem, QGraphicsScene, QGraphicsView, QMenu,
)

from . import theme
from .arrow_router import _round_corners, inflate, nearest_anchor, route_arrow, side_point
from .graphic_arrows import GraphicShapeItem, annotation_font, text_path
from .layout import Rect
from .models import BorderSettings, LabelSettings, Panel, Project

MM_PER_INCH = 25.4
PX_PER_MM_96 = 96.0 / MM_PER_INCH


@dataclass
class _AlignGuide:
    """A single alignment line, in content millimetres."""
    axis: str                      # "x": vertical line at x, "y": horizontal at y
    pos: float
    lo: float | None = None        # None means span the whole canvas
    hi: float | None = None
    kind: str = "edge"             # edge | center | canvas


@dataclass
class _SpacingGuide:
    """An equal-spacing dimension marker, in content millimetres."""
    axis: str                      # "x": horizontal gap, "y": vertical gap
    start: float
    end: float
    pos: float                     # perpendicular position of the marker
    text: str


@dataclass
class _SnapChoice:
    value: float
    distance: float
    priority: int                  # 0 spacing, 1 object, 2 canvas
    target_rect: tuple[float, float, float, float] | None = None
    guide_axis: str | None = None
    guide_pos: float = 0.0
    guide_kind: str = "edge"
    spacings: list[_SpacingGuide] = field(default_factory=list)


class PanelItem(QGraphicsItem):
    """Draws one panel: image, dashed frame and the (a) marker."""

    def __init__(self, panel: Panel, image: QImage, labels: LabelSettings, border: BorderSettings):
        super().__init__()
        self.panel = panel
        self.image = image
        self.labels = labels
        self.border_settings = border
        self.rect = QRectF(0, 0, 10, 10)
        self.fit = "fill"
        self.crop = (0.0, 0.0, 1.0, 1.0)
        self.label_text = ""
        self.drag_hover = False
        self._path_cache_key = None
        self._path = QPainterPath()
        self._preview_src_key = None
        self._preview_image: QImage | None = None
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setZValue(20)

    # -- geometry ---------------------------------------------------------
    def set_panel_rect(self, rect: Rect, offset_x: float, offset_y: float) -> None:
        self.prepareGeometryChange()
        self.rect = QRectF(0, 0, rect.w, rect.h)
        self.fit = rect.fit
        self.setPos(offset_x + rect.x, offset_y + rect.y)

    def set_manual_geometry(
        self, x: float, y: float, w: float, h: float, fit: str
    ) -> None:
        self.prepareGeometryChange()
        self.rect = QRectF(0, 0, max(5.0, w), max(5.0, h))
        self.fit = fit
        self.setPos(x, y)

    def visual_rect(self) -> QRectF:
        """The rectangle actually occupied by the picture (letterbox excluded)."""
        if self.fit != "contain" or self.image.isNull():
            return self.rect
        target_aspect = self.rect.width() / max(1e-6, self.rect.height())
        src_aspect = self.panel.aspect
        if src_aspect > target_aspect:
            w = self.rect.width()
            h = w / src_aspect
        else:
            h = self.rect.height()
            w = h * src_aspect
        return QRectF(
            self.rect.center().x() - w / 2,
            self.rect.center().y() - h / 2,
            w, h,
        )

    def _border_rect(self) -> QRectF:
        pad = max(0.0, self.border_settings.padding_mm)
        base = self.visual_rect()
        return base.adjusted(-pad, -pad, pad, pad)

    def _effective_label_position(self) -> str:
        override = getattr(self.panel, "label_position_override", "") or ""
        return override if override else (self.labels.position or "inside")

    def _export_extent(self) -> QRectF:
        """Exact painted extent (no editor selection slack)."""
        rect = self.rect
        b = self.border_settings
        if b.enabled:
            pad = max(0.0, b.padding_mm) + max(0.03, b.width_pt * MM_PER_INCH / 72.0) / 2.0
            rect = rect.adjusted(-pad, -pad, pad, pad)
        if self.labels.enabled and self.label_text:
            path = self._label_path()
            origin = self._label_origin(path)
            label_rect = path.boundingRect().translated(origin)
            if getattr(self.labels, "bg_enabled", False):
                bpad = max(0.2, getattr(self.labels, "bg_padding_mm", 0.7))
                label_rect = label_rect.adjusted(-bpad, -bpad, bpad, bpad)
            elif self.labels.halo:
                halo = max(0.0, self.labels.halo_width_mm)
                label_rect = label_rect.adjusted(-halo, -halo, halo, halo)
            rect = rect.united(label_rect)
        return rect

    def _label_path(self) -> QPainterPath:
        key = (
            self.labels.font_family, self.labels.size_pt, self.labels.bold,
            self.labels.italic, self.label_text,
        )
        if key == self._path_cache_key:
            return self._path
        font = QFont(self.labels.font_family)
        font.setPixelSize(100)
        font.setBold(self.labels.bold)
        font.setItalic(self.labels.italic)
        path = QPainterPath()
        path.addText(0.0, 0.0, font, self.label_text)
        em_mm = self.labels.size_pt * MM_PER_INCH / 72.0
        transform = QTransform()
        transform.scale(em_mm / 100.0, em_mm / 100.0)
        path = transform.map(path)
        bounds = path.boundingRect()
        path.translate(-bounds.left(), -bounds.top())
        self._path = path
        self._path_cache_key = key
        return path

    def _label_origin(self, path: QPainterPath) -> QPointF:
        base = self.visual_rect()
        bounds = path.boundingRect()
        lw, lh = bounds.width(), bounds.height()
        ox, oy = self.labels.offset_x_mm, self.labels.offset_y_mm
        pos = self._effective_label_position()
        if pos == "inside_tr":
            return QPointF(base.right() - ox - lw, base.top() + oy)
        if pos == "inside_bl":
            return QPointF(base.left() + ox, base.bottom() - oy - lh)
        if pos == "inside_br":
            return QPointF(base.right() - ox - lw, base.bottom() - oy - lh)
        if pos == "outside":
            return QPointF(base.left() + ox, base.top() - oy - lh)
        if pos == "outside_left":
            return QPointF(base.left() - ox - lw, base.top() + oy)
        return QPointF(base.left() + ox, base.top() + oy)

    def boundingRect(self) -> QRectF:
        # A little slack for the selection outline, which is painted cosmetically.
        return self._export_extent().adjusted(-0.8, -0.8, 0.8, 0.8)

    # -- painting ---------------------------------------------------------
    def _active_image(self) -> QImage:
        img = self.image
        if img.isNull():
            return img
        scene = self.scene()
        if (scene is not None and getattr(scene, "exporting", False)) or max(
            img.width(), img.height()
        ) <= 1800:
            return img
        key = img.cacheKey()
        if self._preview_src_key != key or self._preview_image is None:
            self._preview_image = img.scaled(
                1600, 1600, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            self._preview_src_key = key
        return self._preview_image

    def _source_rect(self, img: QImage | None = None) -> QRectF:
        img = self.image if img is None else img
        if img.isNull():
            return QRectF()
        x, y, w, h = self.crop
        return QRectF(
            x * img.width(), y * img.height(),
            max(1.0, w * img.width()), max(1.0, h * img.height()),
        )

    def _draw_image(self, painter: QPainter) -> None:
        img = self._active_image()
        if img.isNull():
            painter.setPen(QPen(QColor(theme.BORDER_STRONG), 0.2))
            painter.setBrush(QColor("#FAFAFB"))
            painter.drawRect(self.rect)
            return

        source = self._source_rect(img)
        if self.fit == "fill":
            painter.drawImage(self.rect, img, source)
            return

        target_aspect = self.rect.width() / max(1e-6, self.rect.height())
        src_aspect = self.panel.aspect

        if self.fit == "contain":
            painter.fillRect(self.rect, QColor("#FFFFFF"))
            painter.drawImage(self.visual_rect(), img, source)
            return

        # cover (crop inside the user crop)
        if src_aspect > target_aspect:
            crop_w = source.height() * target_aspect
            cover = QRectF(
                source.x() + (source.width() - crop_w) / 2, source.y(),
                crop_w, source.height(),
            )
        else:
            crop_h = source.width() / target_aspect
            cover = QRectF(
                source.x(), source.y() + (source.height() - crop_h) / 2,
                source.width(), crop_h,
            )
        painter.drawImage(self.rect, img, cover)

    def _draw_border(self, painter: QPainter) -> None:
        b = self.border_settings
        if not b.enabled:
            return
        width_mm = max(0.03, b.width_pt * MM_PER_INCH / 72.0)
        pen = QPen(QColor(b.color))
        pen.setWidthF(width_mm)
        pen.setJoinStyle(Qt.MiterJoin)
        if b.dashed:
            dash = max(0.01, b.dash_mm) / width_mm
            gap = max(0.01, b.gap_mm) / width_mm
            pen.setStyle(Qt.CustomDashLine)
            pen.setDashPattern([dash, gap])
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        rect = self._border_rect()
        radius = max(0.0, b.radius_mm)
        if radius > 0:
            painter.drawRoundedRect(rect, radius, radius)
        else:
            painter.drawRect(rect)

    def _draw_label(self, painter: QPainter) -> None:
        if not (self.labels.enabled and self.label_text):
            return
        path = self._label_path()
        origin = self._label_origin(path)
        painter.save()
        painter.translate(origin)
        painter.setRenderHint(QPainter.Antialiasing, True)
        if getattr(self.labels, "bg_enabled", False):
            bpad = max(0.2, getattr(self.labels, "bg_padding_mm", 0.7))
            radius = max(0.0, getattr(self.labels, "bg_radius_mm", 0.6))
            box = path.boundingRect().adjusted(-bpad, -bpad, bpad, bpad)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(getattr(self.labels, "bg_color", "#FFFFFF")))
            painter.drawRoundedRect(box, radius, radius)
        elif self.labels.halo:
            halo = QPen(QColor(self.labels.halo_color))
            halo.setWidthF(max(0.05, self.labels.halo_width_mm * 2.0))
            halo.setJoinStyle(Qt.RoundJoin)
            halo.setCapStyle(Qt.RoundCap)
            painter.setPen(halo)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(self.labels.color))
        painter.drawPath(path)
        painter.restore()

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        self._draw_image(painter)
        self._draw_border(painter)
        self._draw_label(painter)

        visual = self.visual_rect()
        if self.drag_hover:
            pen = QPen(QColor(theme.ACCENT), 0)
            pen.setCosmetic(True)
            pen.setWidthF(2.0)
            pen.setStyle(Qt.DashLine)
            pen.setDashPattern([3, 2])
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(visual.adjusted(-1.0, -1.0, 1.0, 1.0))

        if self.isSelected():
            pen = QPen(QColor(theme.ACCENT), 0)
            pen.setCosmetic(True)
            pen.setWidthF(1.6)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(visual.adjusted(-0.7, -0.7, 0.7, 0.7))


class ArrowItem(QGraphicsItem):
    """A connector between two panel items, anchored on panel edges."""

    def __init__(self, settings, from_item: PanelItem, to_item: PanelItem, margin: float = 0.0):
        super().__init__()
        self.settings = settings
        self.from_item = from_item
        self.to_item = to_item
        self._margin = float(margin)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setCursor(Qt.PointingHandCursor)
        self.setZValue(10)          # panels stay above arrows
        self._path = QPainterPath()
        self._base_path = QPainterPath()
        self._base_points: list[QPointF] = []
        self._hop_points: list[QPointF] = []
        self._start_dir = QPointF(1, 0)
        self._end_dir = QPointF(1, 0)
        self._p0 = QPointF()
        self._p1 = QPointF()
        self._label_path = QPainterPath()
        self._label_box = QRectF()
        self._has_label = False
        self._label2_path = QPainterPath()
        self._label2_box = QRectF()
        self._has_label2 = False
        self._edit_label_target = "primary"
        self._label_offset_override: tuple[bool, float, float] | None = None
        self._waypoint_override: tuple[int, QPointF] | None = None
        self._roi_override: list[float] | None = None
        self._roi_scene_rect = QRectF()
        self._from_override: tuple[str, float] | None = None
        self._to_override: tuple[str, float] | None = None
        self.from_side_used = "left"
        self.to_side_used = "right"
        self.from_t_used = 0.5
        self.to_t_used = 0.5
        self._build()

    @staticmethod
    def _panel_rect(item: PanelItem) -> QRectF:
        r = item.visual_rect()
        return QRectF(item.pos().x() + r.x(), item.pos().y() + r.y(), r.width(), r.height())

    def _obstacles(self) -> list[QRectF]:
        scene = self.scene()
        if scene is None:
            return []
        skip = {self.from_item.panel.id, self.to_item.panel.id}
        pad = max(1.8, self.settings.width_pt * MM_PER_INCH / 72.0 * 2.0 + 0.6)
        obstacles = []
        for panel_id, item in scene.panel_items.items():
            if panel_id in skip:
                continue
            obstacles.append(inflate(self._panel_rect(item), pad))
        return obstacles

    def refresh(self) -> None:
        self.prepareGeometryChange()
        self._build()
        self.update()

    def set_anchor_override(self, endpoint: str, side: str, t: float) -> None:
        if endpoint == "from":
            self._from_override = (side, max(0.0, min(1.0, float(t))))
        else:
            self._to_override = (side, max(0.0, min(1.0, float(t))))
        self.refresh()
        scene = self.scene()
        if scene is not None:
            scene.resolve_crossings()
            scene.refresh_arrow_labels()

    def clear_anchor_override(self) -> None:
        self._from_override = None
        self._to_override = None
        self.refresh()
        scene = self.scene()
        if scene is not None:
            scene.resolve_crossings()
            scene.refresh_arrow_labels()

    def set_waypoint_override(self, override: tuple[int, QPointF] | None) -> None:
        self._waypoint_override = override
        self.refresh()
        scene = self.scene()
        if scene is not None:
            scene.resolve_crossings()
            scene.refresh_arrow_labels()

    def set_roi_override(self, roi: list[float] | None) -> None:
        self._roi_override = roi
        self.refresh()
        scene = self.scene()
        if scene is not None:
            scene.refresh_arrow_labels()

    def _build_callout(self, r0: QRectF, r1: QRectF) -> None:
        self.setZValue(24)
        raw = self._roi_override or getattr(self.settings, "roi_rect", None) or [0.35, 0.35, 0.3, 0.3]
        if len(raw) != 4:
            raw = [0.35, 0.35, 0.3, 0.3]
        rw = max(0.04, min(1.0, float(raw[2])))
        rh = max(0.04, min(1.0, float(raw[3])))
        rx = max(0.0, min(1.0 - rw, float(raw[0])))
        ry = max(0.0, min(1.0 - rh, float(raw[1])))
        roi = QRectF(
            r0.x() + rx * r0.width(),
            r0.y() + ry * r0.height(),
            max(1.0, rw * r0.width()),
            max(1.0, rh * r0.height()),
        )
        self._roi_scene_rect = roi
        dx = r1.center().x() - roi.center().x()
        dy = r1.center().y() - roi.center().y()
        if dx >= abs(dy):
            a1, b1 = roi.topRight(), r1.topLeft()
            a2, b2 = roi.bottomRight(), r1.bottomLeft()
        elif -dx >= abs(dy):
            a1, b1 = roi.topLeft(), r1.topRight()
            a2, b2 = roi.bottomLeft(), r1.bottomRight()
        elif dy > abs(dx):
            a1, b1 = roi.bottomLeft(), r1.topLeft()
            a2, b2 = roi.bottomRight(), r1.topRight()
        else:
            a1, b1 = roi.topLeft(), r1.bottomLeft()
            a2, b2 = roi.topRight(), r1.bottomRight()

        path = QPainterPath()
        path.addRect(roi)
        path.moveTo(a1)
        path.lineTo(b1)
        path.moveTo(a2)
        path.lineTo(b2)
        self._p0 = QPointF((a1.x() + a2.x()) / 2.0, (a1.y() + a2.y()) / 2.0)
        self._p1 = QPointF((b1.x() + b2.x()) / 2.0, (b1.y() + b2.y()) / 2.0)
        self._base_points = []
        mid_path = QPainterPath(self._p0)
        mid_path.lineTo(self._p1)
        self._base_path = mid_path
        self._path = path
        self._start_dir = self._normalize(self._p1 - self._p0)
        self._end_dir = self._start_dir
        self._build_label()

    def _build(self) -> None:
        s = self.settings
        r0 = self._panel_rect(self.from_item)
        r1 = self._panel_rect(self.to_item)
        if s.style == "callout":
            self._build_callout(r0, r1)
            return
        self.setZValue(10)
        self._roi_scene_rect = QRectF()
        from_side, from_t = self._from_override or (s.from_side, s.from_t)
        to_side, to_t = self._to_override or (s.to_side, s.to_t)

        raw_wps = getattr(s, "waypoints", None) or []
        if raw_wps:
            wps: list[QPointF] = []
            for idx, pair in enumerate(raw_wps):
                if self._waypoint_override is not None and self._waypoint_override[0] == idx:
                    wps.append(QPointF(self._waypoint_override[1]))
                elif isinstance(pair, (list, tuple)) and len(pair) >= 2:
                    wps.append(QPointF(self._margin + float(pair[0]), self._margin + float(pair[1])))
            if wps:
                if from_side == "auto":
                    fs, ft = nearest_anchor(r0, wps[0])
                else:
                    fs, ft = from_side, from_t
                if to_side == "auto":
                    ts, tt = nearest_anchor(r1, wps[-1])
                else:
                    ts, tt = to_side, to_t
                p0 = side_point(r0, fs, ft)
                p1 = side_point(r1, ts, tt)
                pts = [p0] + wps + [p1]
                if s.style == "curve":
                    pts = _round_corners(pts, 3.2)
                self._p0 = pts[0]
                self._p1 = pts[-1]
                self.from_side_used, self.from_t_used = fs, ft
                self.to_side_used, self.to_t_used = ts, tt
                self._base_points = [QPointF(pt) for pt in pts]
                path = QPainterPath(self._base_points[0])
                for pt in self._base_points[1:]:
                    path.lineTo(pt)
                self._base_path = path
                self._path = path
                if len(self._base_points) >= 2:
                    self._start_dir = self._normalize(self._base_points[1] - self._base_points[0])
                    self._end_dir = self._normalize(self._base_points[-1] - self._base_points[-2])
                self._build_label()
                return

        obstacles = self._obstacles() if s.avoid_obstacles else []
        route = route_arrow(
            r0, r1, from_side, from_t, to_side, to_t,
            obstacles, style=s.style, curvature=s.curvature,
        )

        self._p0 = route.points[0]
        self._p1 = route.points[-1]
        self.from_side_used = route.from_side
        self.to_side_used = route.to_side
        self.from_t_used = route.from_t
        self.to_t_used = route.to_t
        self._base_points = [QPointF(point) for point in route.points]
        path = QPainterPath(self._base_points[0])
        for point in self._base_points[1:]:
            path.lineTo(point)
        self._base_path = path
        self._path = path

        if len(self._base_points) >= 2:
            self._start_dir = self._normalize(
                self._base_points[1] - self._base_points[0]
            )
            self._end_dir = self._normalize(
                self._base_points[-1] - self._base_points[-2]
            )
        else:
            self._start_dir = QPointF(1, 0)
            self._end_dir = QPointF(1, 0)
        self._build_label()

    @staticmethod
    def _normalize(v: QPointF) -> QPointF:
        n = math.hypot(v.x(), v.y())
        if n < 1e-9:
            return QPointF(1, 0)
        return QPointF(v.x() / n, v.y() / n)

    def set_hop_points(self, points: list[QPointF]) -> None:
        self._hop_points = [QPointF(point) for point in points]
        self._path = self._path_with_hops()

    def _path_with_hops(self) -> QPainterPath:
        points = self._base_points
        if len(points) < 2 or not self._hop_points:
            path = QPainterPath(points[0]) if points else QPainterPath()
            for point in points[1:]:
                path.lineTo(point)
            return path

        radius = max(0.4, self.settings.hop_radius_mm)
        path = QPainterPath(points[0])
        for i in range(len(points) - 1):
            a, b = points[i], points[i + 1]
            seg = b - a
            seg_len = math.hypot(seg.x(), seg.y())
            if seg_len < 1e-6:
                continue
            direction = QPointF(seg.x() / seg_len, seg.y() / seg_len)
            seg_hops = []
            for hop in self._hop_points:
                along = (hop.x() - a.x()) * direction.x() + (hop.y() - a.y()) * direction.y()
                cross = abs((hop.x() - a.x()) * direction.y() - (hop.y() - a.y()) * direction.x())
                if 0.0 < along < seg_len and cross < radius * 0.9:
                    seg_hops.append((along, hop))
            seg_hops.sort(key=lambda item: item[0])
            cursor = 0.0
            used: list[float] = []
            for along, hop in seg_hops:
                if any(abs(along - other) < radius * 1.8 for other in used):
                    continue
                r = min(radius, (along - cursor) * 0.45, (seg_len - along) * 0.45)
                if r < 0.25:
                    continue
                pre = a + direction * (along - r)
                post = a + direction * (along + r)
                path.lineTo(pre)
                normal = QPointF(-direction.y(), direction.x())
                if abs(normal.y()) >= abs(normal.x()):
                    if normal.y() > 0:
                        normal = QPointF(-normal.x(), -normal.y())
                elif normal.x() < 0:
                    normal = QPointF(-normal.x(), -normal.y())
                c1 = pre + normal * (r * 1.333)
                c2 = post + normal * (r * 1.333)
                path.cubicTo(c1, c2, post)
                cursor = along + r
                used.append(along)
            path.lineTo(b)
        return path

    def _build_one_label(
        self, text: str, placement: str, offset_x: float, offset_y: float
    ) -> tuple[bool, QPainterPath, QRectF]:
        cleaned = (text or "").strip()
        if not cleaned:
            return False, QPainterPath(), QRectF()

        path = text_path(
            cleaned,
            self.settings.label_font_size_pt,
            self.settings.label_bold,
            self.settings.label_italic,
            getattr(self.settings, "label_font_family", "Times New Roman"),
            align="center",
        )
        if path.isEmpty():
            return False, QPainterPath(), QRectF()

        pad = max(0.0, self.settings.label_padding_mm)
        bounds = path.boundingRect()
        box_w = bounds.width() + pad * 2
        box_h = bounds.height() + pad * 2
        if not self._base_path.isEmpty():
            if placement == "start":
                base = self._base_path.pointAtPercent(0.12)
            elif placement == "end":
                base = self._base_path.pointAtPercent(0.88)
            else:
                base = self._base_path.pointAtPercent(0.5)
        else:
            base = self._p0
        if placement == "above":
            center = base + QPointF(offset_x, -box_h / 2 - 1.5 + offset_y)
        elif placement == "below":
            center = base + QPointF(offset_x, box_h / 2 + 1.5 + offset_y)
        elif placement == "center":
            center = base + QPointF(offset_x, 0)
        else:
            center = base + QPointF(offset_x, offset_y)
        box = QRectF(center.x() - box_w / 2, center.y() - box_h / 2, box_w, box_h)
        path.translate(box.left() + pad, box.top() + pad)
        return True, path, box

    def _build_label(self) -> None:
        s = self.settings
        ov = self._label_offset_override
        ox1, oy1 = (ov[1], ov[2]) if (ov is not None and not ov[0]) else (s.label_offset_x_mm, s.label_offset_y_mm)
        ox2, oy2 = (
            (ov[1], ov[2])
            if (ov is not None and ov[0])
            else (
                getattr(s, "label_secondary_offset_x_mm", 0.0),
                getattr(s, "label_secondary_offset_y_mm", 0.0),
            )
        )
        self._has_label, self._label_path, self._label_box = self._build_one_label(
            s.label,
            getattr(s, "label_placement", "free"),
            ox1,
            oy1,
        )
        self._has_label2, self._label2_path, self._label2_box = self._build_one_label(
            getattr(s, "label_secondary", ""),
            getattr(s, "label_secondary_placement", "below"),
            ox2,
            oy2,
        )

    def set_label_offset_override(self, override: tuple[bool, float, float] | None) -> None:
        self.prepareGeometryChange()
        self._label_offset_override = override
        self._build_label()
        self.update()
        scene = self.scene()
        if scene is not None:
            scene.refresh_arrow_labels()

    def _export_extent(self) -> QRectF:
        """Exact painted extent without editor selection/hit slack."""
        half_w = max(0.05, self.settings.width_pt * MM_PER_INCH / 72.0) / 2.0
        rect = self._path.boundingRect().adjusted(-half_w, -half_w, half_w, half_w)
        if self.settings.style != "callout" and self.settings.head_style != "none":
            hs = max(0.5, self.settings.head_size_mm) * 0.72 + half_w
            rect = rect.united(QRectF(self._p1.x() - hs, self._p1.y() - hs, hs * 2, hs * 2))
            if self.settings.start_head:
                rect = rect.united(QRectF(self._p0.x() - hs, self._p0.y() - hs, hs * 2, hs * 2))
        if self._any_label():
            bhalf = (
                max(0.03, self.settings.label_border_width_pt * MM_PER_INCH / 72.0) / 2.0
                if (self.settings.label_border_style and self.settings.label_border_style != "none")
                else 0.0
            )
            if self._has_label:
                rect = rect.united(self._label_box.adjusted(-bhalf, -bhalf, bhalf, bhalf))
            if self._has_label2:
                rect = rect.united(self._label2_box.adjusted(-bhalf, -bhalf, bhalf, bhalf))
        return rect

    def _any_label(self) -> bool:
        return self._has_label or self._has_label2

    def boundingRect(self) -> QRectF:
        rect = self._path.boundingRect()
        size = self.settings.head_size_mm * 1.6
        width = max(0.75, self.settings.width_pt * MM_PER_INCH / 72.0)
        pad = max(size, width + 3.0)
        rect = rect.adjusted(-pad, -pad, pad, pad)
        if self._any_label():
            border = max(0.0, self.settings.label_border_width_pt * MM_PER_INCH / 72.0)
            lpad = border + 0.5
            if self._has_label:
                rect = rect.united(self._label_box.adjusted(-lpad, -lpad, lpad, lpad))
            if self._has_label2:
                rect = rect.united(self._label2_box.adjusted(-lpad, -lpad, lpad, lpad))
        return rect

    def shape(self) -> QPainterPath:
        width = max(0.05, self.settings.width_pt * MM_PER_INCH / 72.0)
        stroker = QPainterPathStroker()
        stroker.setWidth(max(2.4, width * 4.0))
        stroker.setCapStyle(Qt.RoundCap)
        hit = stroker.createStroke(self._path)
        if self._has_label:
            hit.addRect(self._label_box.adjusted(-0.4, -0.4, 0.4, 0.4))
        if self._has_label2:
            hit.addRect(self._label2_box.adjusted(-0.4, -0.4, 0.4, 0.4))
        return hit

    def _draw_one_label(
        self, painter: QPainter, path: QPainterPath, box: QRectF
    ) -> None:
        s = self.settings
        radius = 0.8
        painter.setBrush(QColor(s.label_background))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(box, radius, radius)

        border_width = max(0.03, s.label_border_width_pt * MM_PER_INCH / 72.0)
        style = s.label_border_style
        if style and style != "none":
            pen = QPen(QColor(s.label_border_color))
            pen.setWidthF(border_width)
            pen.setJoinStyle(Qt.MiterJoin)
            pen.setStyle({
                "solid": Qt.SolidLine,
                "dashed": Qt.DashLine,
                "dotted": Qt.DotLine,
            }.get(style, Qt.SolidLine))
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(box, radius, radius)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(s.label_color))
        painter.drawPath(path)

    def _draw_label(self, painter: QPainter) -> None:
        if self._has_label:
            self._draw_one_label(painter, self._label_path, self._label_box)
        if self._has_label2:
            self._draw_one_label(painter, self._label2_path, self._label2_box)

    # -- painting ---------------------------------------------------------
    def _draw_head(self, painter: QPainter, tip: QPointF, direction: QPointF) -> None:
        style = self.settings.head_style
        size = max(0.5, self.settings.head_size_mm)
        width = max(0.05, self.settings.width_pt * MM_PER_INCH / 72.0)
        color = QColor(self.settings.color)
        direction = QPointF(direction.x(), direction.y())
        normal = QPointF(-direction.y(), direction.x())

        if style == "none":
            return
        if style == "dot":
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            r = size * 0.36
            painter.drawEllipse(tip, r, r)
            return
        if style == "bar":
            painter.setPen(QPen(color, width))
            half = size * 0.7
            painter.drawLine(
                tip + normal * half,
                tip - normal * half,
            )
            return
        if style == "open":
            pen = QPen(color, width)
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            half = size * 0.6
            painter.drawLine(tip, tip - direction * size + normal * half)
            painter.drawLine(tip, tip - direction * size - normal * half)
            return

        half = size * 0.55
        if style == "stealth":
            inner = tip - direction * (size * 0.62)
            polygon = QPolygonF([
                tip,
                tip - direction * size + normal * half,
                inner,
                tip - direction * size - normal * half,
            ])
        else:  # triangle
            polygon = QPolygonF([
                tip,
                tip - direction * size + normal * half,
                tip - direction * size - normal * half,
            ])
        painter.setPen(QPen(color, width * 0.5))
        painter.setBrush(color)
        painter.drawPolygon(polygon)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.Antialiasing, True)
        s = self.settings
        width = max(0.05, s.width_pt * MM_PER_INCH / 72.0)

        if self.isSelected():
            glow = QPen(QColor(0, 113, 227, 80))
            glow.setWidthF(width + 3.0)
            glow.setCapStyle(Qt.RoundCap)
            painter.setPen(glow)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(self._path)

        pen = QPen(QColor(s.color))
        pen.setWidthF(width)
        pen.setCapStyle(Qt.FlatCap)
        pen.setJoinStyle(Qt.RoundJoin)
        if s.dashed:
            pen.setStyle(Qt.CustomDashLine)
            pen.setDashPattern([max(0.5, 1.6 / width), max(0.5, 1.0 / width)])
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(self._path)

        if s.style != "callout":
            self._draw_head(painter, self._p1, self._end_dir)
            if s.start_head:
                self._draw_head(painter, self._p0, QPointF(-self._start_dir.x(), -self._start_dir.y()))



class ArrowLabelItem(QGraphicsItem):
    """Paints a line-arrow label above panels without lifting the line."""

    def __init__(self, arrow: ArrowItem):
        super().__init__()
        self.arrow = arrow
        self.setZValue(26)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setFlag(QGraphicsItem.ItemIsSelectable, False)

    def sync(self) -> None:
        self.prepareGeometryChange()
        self.update()

    def boundingRect(self) -> QRectF:
        if not self.arrow._any_label():
            return QRectF()
        rect = QRectF()
        if self.arrow._has_label:
            rect = self.arrow._label_box
        if self.arrow._has_label2:
            rect = self.arrow._label2_box if rect.isEmpty() else rect.united(self.arrow._label2_box)
        pad = 0.8
        return rect.adjusted(-pad, -pad, pad, pad)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        if self.arrow._any_label():
            self.arrow._draw_label(painter)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.scene().clearSelection()
            self.arrow.setSelected(True)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        views = self.scene().views() if self.scene() is not None else []
        if views and hasattr(views[0], "arrowEditRequested"):
            pos = event.pos()
            if (
                self.arrow._has_label2
                and self.arrow._label2_box.adjusted(-0.8, -0.8, 0.8, 0.8).contains(pos)
            ):
                self.arrow._edit_label_target = "secondary"
            else:
                self.arrow._edit_label_target = "primary"
            views[0].arrowEditRequested.emit(self.arrow.settings.id)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class FigureScene(QGraphicsScene):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.panel_items: dict[str, PanelItem] = {}
        self.arrow_items: list[ArrowItem] = []
        self.arrow_labels: list[ArrowLabelItem] = []
        self.shape_items: dict[str, GraphicShapeItem] = {}
        self._content = QRectF(0, 0, 180, 100)
        self.exporting = False

    def sync(
        self,
        project: Project,
        images: dict[str, QImage],
        rects: list[Rect],
        margin: float,
    ) -> QRectF:
        wanted = set()
        for index, (panel, rect) in enumerate(zip(project.panels, rects)):
            image = images.get(panel.id)
            if image is None:
                continue
            wanted.add(panel.id)
            item = self.panel_items.get(panel.id)
            if item is None:
                item = PanelItem(panel, image, project.labels, project.border)
                self.panel_items[panel.id] = item
                self.addItem(item)
            item.prepareGeometryChange()
            item.panel = panel
            item.image = image
            item.labels = project.labels
            item.border_settings = project.border
            item.crop = panel.crop_rect
            item.label_text = project.marker(index) if panel.show_label else ""
            item.set_panel_rect(rect, margin, margin)

        for pid in list(self.panel_items):
            if pid not in wanted:
                item = self.panel_items.pop(pid)
                self.removeItem(item)

        for old in self.arrow_items:
            self.removeItem(old)
        self.arrow_items = []
        for old in self.arrow_labels:
            self.removeItem(old)
        self.arrow_labels = []
        for arrow in project.arrows:
            from_item = self.panel_items.get(arrow.from_panel)
            to_item = self.panel_items.get(arrow.to_panel)
            if from_item is None or to_item is None:
                continue
            arrow_item = ArrowItem(arrow, from_item, to_item, margin=margin)
            self.addItem(arrow_item)
            arrow_item.refresh()
            self.arrow_items.append(arrow_item)
            label_item = ArrowLabelItem(arrow_item)
            self.addItem(label_item)
            self.arrow_labels.append(label_item)
        self.resolve_crossings()

        wanted_shapes = set()
        for shape in project.shapes:
            wanted_shapes.add(shape.id)
            shape_item = self.shape_items.get(shape.id)
            if shape_item is None:
                shape_item = GraphicShapeItem(shape)
                self.shape_items[shape.id] = shape_item
                self.addItem(shape_item)
            shape_item.sync_from_model(shape, margin)
        for shape_id in list(self.shape_items):
            if shape_id not in wanted_shapes:
                self.removeItem(self.shape_items.pop(shape_id))

        union = QRectF()
        for item in self.panel_items.values():
            bounds = item.mapRectToScene(item._export_extent())
            union = bounds if union.isNull() else union.united(bounds)
        for item in self.arrow_items:
            ab = item._export_extent()
            if not ab.isNull():
                union = ab if union.isNull() else union.united(ab)
        for item in self.shape_items.values():
            sb = item._export_extent()
            if not sb.isNull():
                mapped = item.mapRectToScene(sb)
                union = mapped if union.isNull() else union.united(mapped)
        if union.isNull():
            union = QRectF(0, 0, project.layout.canvas_width_mm, 120)
        self._content = union.adjusted(-margin, -margin, margin, margin)
        self.setSceneRect(self._content.adjusted(-9, -9, 9, 9))
        return self._content

    def refresh_arrows_for(self, panel_id: str) -> None:
        for item in self.arrow_items:
            if (
                item.from_item.panel.id == panel_id
                or item.to_item.panel.id == panel_id
            ):
                item.refresh()
        self.resolve_crossings()
        self.refresh_arrow_labels()

    def refresh_arrow_labels(self) -> None:
        for item in self.arrow_labels:
            item.sync()

    @staticmethod
    def _segment_cross(
        a: QPointF, b: QPointF, c: QPointF, d: QPointF
    ) -> QPointF | None:
        dx1, dy1 = b.x() - a.x(), b.y() - a.y()
        dx2, dy2 = d.x() - c.x(), d.y() - c.y()
        denom = dx1 * dy2 - dy1 * dx2
        if abs(denom) < 1e-9:
            return None
        t = ((c.x() - a.x()) * dy2 - (c.y() - a.y()) * dx2) / denom
        u = ((c.x() - a.x()) * dy1 - (c.y() - a.y()) * dx1) / denom
        if 1e-4 < t < 1.0 - 1e-4 and 1e-4 < u < 1.0 - 1e-4:
            return QPointF(a.x() + dx1 * t, a.y() + dy1 * t)
        return None

    def resolve_crossings(self) -> None:
        """Give the upper arrow of each crossing a small bridge."""
        for item in self.arrow_items:
            item.set_hop_points([])
        for i, lower in enumerate(self.arrow_items):
            if len(lower._base_points) < 2:
                continue
            for upper in self.arrow_items[i + 1:]:
                if not upper.settings.line_hop or len(upper._base_points) < 2:
                    continue
                skip = max(3.0, upper.settings.head_size_mm * 1.4)
                hops = []
                for a, b in zip(upper._base_points, upper._base_points[1:]):
                    for c, d in zip(lower._base_points, lower._base_points[1:]):
                        point = self._segment_cross(a, b, c, d)
                        if point is None:
                            continue
                        if (
                            math.hypot(point.x() - upper._p0.x(), point.y() - upper._p0.y()) < skip
                            or math.hypot(point.x() - upper._p1.x(), point.y() - upper._p1.y()) < skip
                            or math.hypot(point.x() - lower._p0.x(), point.y() - lower._p0.y()) < skip
                            or math.hypot(point.x() - lower._p1.x(), point.y() - lower._p1.y()) < skip
                        ):
                            continue
                        hops.append(point)
                if hops:
                    existing = list(upper._hop_points)
                    merged = []
                    for point in existing + hops:
                        if all(
                            math.hypot(point.x() - other.x(), point.y() - other.y()) > 2.0
                            for other in merged
                        ):
                            merged.append(point)
                    upper.set_hop_points(merged)

    def content_rect(self, margin: float = 0.0) -> QRectF:
        if self._content.isNull():
            return QRectF(0, 0, 180, 120)
        return self._content

    def clear_panels(self) -> None:
        for item in list(self.panel_items.values()):
            self.removeItem(item)
        self.panel_items.clear()
        for item in self.arrow_items:
            self.removeItem(item)
        self.arrow_items = []
        for item in self.arrow_labels:
            self.removeItem(item)
        self.arrow_labels = []
        for item in self.shape_items.values():
            self.removeItem(item)
        self.shape_items = {}


class FigureView(QGraphicsView):
    zoomChanged = Signal(float)
    swapRequested = Signal(str, str)
    filesDropped = Signal(list)
    arrowConnectRequested = Signal(str, str, str, str)
    arrowEditRequested = Signal(str)
    arrowDeleteRequested = Signal(str)
    arrowAnchorChanged = Signal(str, str, str, float)
    arrowLabelOffsetChanged = Signal(str, bool, float, float)
    arrowWaypointAdded = Signal(str, int, float, float)
    arrowWaypointMoved = Signal(str, int, float, float)
    arrowWaypointRemoved = Signal(str, int)
    arrowRoiChanged = Signal(str, float, float, float, float)
    shapeGeometryChanged = Signal(str, float, float, float, float, float)
    shapeEditRequested = Signal(str)
    shapeLabelOffsetChanged = Signal(str, float, float)
    shapesBatchMoved = Signal(list)        # [(shape_id, x, y), ...]
    shapeDeleteRequested = Signal(str)
    batchDeleteRequested = Signal(list, list)  # shape_ids, arrow_ids
    contextAlignRequested = Signal(str)    # left|hcenter|right|top|vcenter|bottom|dist_h|dist_v
    nudgeRequested = Signal(float, float)  # dx_mm, dy_mm
    manualEditFinished = Signal(str, float, float, float, float)
    undoRequested = Signal()
    redoRequested = Signal()
    handleHoverChanged = Signal(str)

    def __init__(self, scene: FigureScene, parent=None):
        super().__init__(scene, parent)
        self._zoom = 1.0
        self._press_item: PanelItem | None = None
        self._press_pos = QPointF()
        self._dragging = False
        self._hover_item: PanelItem | None = None
        self.read_only = False
        self.manual_mode = False
        self._connect_source: PanelItem | None = None
        self._connect_side: str | None = None
        self._connect_preview: QGraphicsPathItem | None = None
        self._connect_target: PanelItem | None = None
        self.margin_mm = 0.0
        self.canvas_width_mm = 180.0
        self.smart_guides = True
        self.allow_overlap = False
        self._align_guides: list[_AlignGuide] = []
        self._spacing_guides: list[_SpacingGuide] = []
        self._guide_font = QFont(theme.ui_font_family())
        self._guide_font.setPointSizeF(8.5)
        self._guide_font.setWeight(QFont.DemiBold)
        self._manual_action: dict | None = None
        self._geometry_anim: QVariantAnimation | None = None
        self._animating = False
        self._hover_handle: str | None = None
        self._active_handle: str | None = None
        self._anchor_drag: dict | None = None
        self._shape_action: dict | None = None
        self._marquee_start: QPointF | None = None
        self._marquee_rect: QRectF | None = None
        self._pan_state: dict | None = None
        self._space_down = False
        self._label_drag: dict | None = None
        self._waypoint_drag: dict | None = None
        self._roi_drag: dict | None = None
        self._hover_hint = ""
        scene.selectionChanged.connect(self._clear_handle_states)

        self.setRenderHints(
            QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform
        )
        self.setViewportUpdateMode(QGraphicsView.SmartViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.setFrameShape(QGraphicsView.NoFrame)
        self.setDragMode(QGraphicsView.NoDrag)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setInteractive(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)

    # -- zoom -------------------------------------------------------------
    def zoom(self) -> float:
        return self._zoom

    def set_zoom(self, zoom: float, emit: bool = True) -> None:
        zoom = max(0.10, min(6.0, zoom))
        if abs(zoom - self._zoom) < 1e-6:
            return
        self._zoom = zoom
        self.resetTransform()
        self.scale(PX_PER_MM_96 * zoom, PX_PER_MM_96 * zoom)
        if emit:
            self.zoomChanged.emit(zoom)

    def fit_width(self) -> None:
        rect = self.sceneRect()
        if rect.width() <= 0:
            return
        available = max(120, self.viewport().width() - 64)
        zoom = available / (rect.width() * PX_PER_MM_96)
        self._zoom = max(0.10, min(6.0, zoom))
        self.resetTransform()
        self.scale(PX_PER_MM_96 * self._zoom, PX_PER_MM_96 * self._zoom)
        self.centerOn(rect.center())
        self.zoomChanged.emit(self._zoom)

    def fit_window(self) -> None:
        rect = self.sceneRect()
        if rect.width() <= 0 or rect.height() <= 0:
            return
        avail_w = max(120, self.viewport().width() - 56)
        avail_h = max(120, self.viewport().height() - 56)
        zoom = min(
            avail_w / (rect.width() * PX_PER_MM_96),
            avail_h / (rect.height() * PX_PER_MM_96),
        )
        self._zoom = max(0.10, min(6.0, zoom))
        self.resetTransform()
        self.scale(PX_PER_MM_96 * self._zoom, PX_PER_MM_96 * self._zoom)
        self.centerOn(rect.center())
        self.zoomChanged.emit(self._zoom)

    def zoom_in(self) -> None:
        self.set_zoom(self._zoom * 1.2)

    def zoom_out(self) -> None:
        self.set_zoom(self._zoom / 1.2)

    def dragEnterEvent(self, event) -> None:
        if any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.filesDropped.emit(paths)
            event.acceptProposedAction()
        else:
            event.ignore()

    def wheelEvent(self, event) -> None:
        if event.modifiers() & Qt.ControlModifier:
            delta = event.angleDelta().y()
            factor = 1.15 if delta > 0 else 1 / 1.15
            self.set_zoom(self._zoom * factor)
            event.accept()
        elif event.modifiers() & Qt.ShiftModifier:
            delta = event.angleDelta().y() or event.angleDelta().x()
            bar = self.horizontalScrollBar()
            bar.setValue(bar.value() - delta)
            event.accept()
        else:
            super().wheelEvent(event)

    def set_read_only(self, read_only: bool) -> None:
        self.read_only = read_only
        self.setInteractive(not read_only)
        self.setCursor(Qt.ArrowCursor)

    def set_manual_mode(self, manual: bool) -> None:
        self.manual_mode = manual
        self._clear_snap_guides()
        self._clear_handle_states()
        self.viewport().update()

    def set_smart_guides(self, enabled: bool) -> None:
        self.smart_guides = bool(enabled)
        if not self.smart_guides:
            self._clear_snap_guides()
            self.viewport().update()

    def set_allow_overlap(self, enabled: bool) -> None:
        self.allow_overlap = bool(enabled)

    def _clear_snap_guides(self) -> None:
        self._align_guides = []
        self._spacing_guides = []

    # -- handle hover -----------------------------------------------------
    def _selected_arrow_item(self) -> ArrowItem | None:
        for item in self.scene().selectedItems():
            if isinstance(item, ArrowItem):
                return item
        return None

    def _selected_shape_item(self) -> GraphicShapeItem | None:
        for item in self.scene().selectedItems():
            if isinstance(item, GraphicShapeItem):
                return item
        return None

    def _shape_handles_view(self, item: GraphicShapeItem) -> dict[str, QPointF]:
        w, h = item._w, item._h
        local = {
            "tl": QPointF(0, 0), "tr": QPointF(w, 0),
            "bl": QPointF(0, h), "br": QPointF(w, h),
            "rotate": QPointF(w / 2, -7.0),
        }
        return {
            key: QPointF(self.mapFromScene(item.mapToScene(point)))
            for key, point in local.items()
        }

    def _shape_handle_at(self, pos: QPointF) -> str | None:
        item = self._selected_shape_item()
        if item is None:
            return None
        for key, point in self._shape_handles_view(item).items():
            if (point.x() - pos.x()) ** 2 + (point.y() - pos.y()) ** 2 <= 14 ** 2:
                return key
        return None

    def _arrow_anchor_points_view(self, item: ArrowItem) -> dict[str, QPointF]:
        if item.settings.style == "callout":
            return {}
        start = QPointF(self.mapFromScene(item._p0))
        end = QPointF(self.mapFromScene(item._p1))
        dx, dy = end.x() - start.x(), end.y() - start.y()
        length = math.hypot(dx, dy)
        if length > 1.0:
            # Pull the two rings apart so short arrows remain draggable.
            offset = min(7.0, max(5.2, length * 0.22))
            ux, uy = dx / length, dy / length
            start = QPointF(start.x() - ux * offset, start.y() - uy * offset)
            end = QPointF(end.x() + ux * offset, end.y() + uy * offset)
        return {"from": start, "to": end}

    def _arrow_waypoint_points_view(self, item: ArrowItem) -> list[QPointF]:
        if item.settings.style == "callout":
            return []
        out: list[QPointF] = []
        raw_wps = getattr(item.settings, "waypoints", None) or []
        for idx, pair in enumerate(raw_wps):
            if item._waypoint_override is not None and item._waypoint_override[0] == idx:
                pt = item._waypoint_override[1]
            elif isinstance(pair, (list, tuple)) and len(pair) >= 2:
                pt = QPointF(self.margin_mm + float(pair[0]), self.margin_mm + float(pair[1]))
            else:
                continue
            out.append(QPointF(self.mapFromScene(pt)))
        return out

    def _arrow_waypoint_at(self, pos: QPointF) -> int | None:
        item = self._selected_arrow_item()
        if item is None:
            return None
        for idx, point in enumerate(self._arrow_waypoint_points_view(item)):
            if (point.x() - pos.x()) ** 2 + (point.y() - pos.y()) ** 2 <= 12 ** 2:
                return idx
        return None

    def _callout_handles_view(self, item: ArrowItem) -> dict[str, QPointF]:
        if item.settings.style != "callout" or item._roi_scene_rect.isEmpty():
            return {}
        r = item._roi_scene_rect
        return {
            "tl": QPointF(self.mapFromScene(r.topLeft())),
            "br": QPointF(self.mapFromScene(r.bottomRight())),
        }

    def _callout_handle_at(self, pos: QPointF) -> str | None:
        item = self._selected_arrow_item()
        if item is None or item.settings.style != "callout" or item._roi_scene_rect.isEmpty():
            return None
        for key, point in self._callout_handles_view(item).items():
            if (point.x() - pos.x()) ** 2 + (point.y() - pos.y()) ** 2 <= 12 ** 2:
                return key
        scene_pos = self.mapToScene(pos.toPoint())
        if item._roi_scene_rect.contains(scene_pos):
            return "move"
        return None

    @staticmethod
    def _best_waypoint_insert_index(item: ArrowItem, scene_pos: QPointF, margin: float) -> int:
        raw_wps = getattr(item.settings, "waypoints", None) or []
        if not raw_wps:
            return 0
        pts = [item._p0] + [
            QPointF(margin + float(p[0]), margin + float(p[1]))
            for p in raw_wps if isinstance(p, (list, tuple)) and len(p) >= 2
        ] + [item._p1]
        best_idx = len(raw_wps)
        best_dist = 1e18
        for seg_i in range(len(pts) - 1):
            a, b = pts[seg_i], pts[seg_i + 1]
            vx, vy = b.x() - a.x(), b.y() - a.y()
            l2 = vx * vx + vy * vy
            if l2 < 1e-9:
                proj = a
            else:
                t = max(0.0, min(1.0, ((scene_pos.x() - a.x()) * vx + (scene_pos.y() - a.y()) * vy) / l2))
                proj = QPointF(a.x() + t * vx, a.y() + t * vy)
            d = math.hypot(scene_pos.x() - proj.x(), scene_pos.y() - proj.y())
            if d < best_dist:
                best_dist = d
                best_idx = seg_i
        return best_idx

    def _arrow_anchor_at(self, pos: QPointF) -> str | None:
        item = self._selected_arrow_item()
        if item is None:
            return None
        for endpoint, point in self._arrow_anchor_points_view(item).items():
            if (point.x() - pos.x()) ** 2 + (point.y() - pos.y()) ** 2 <= 11 ** 2:
                return endpoint
        return None

    def _handle_at(self, pos: QPointF) -> str | None:
        shape_handle = self._shape_handle_at(pos)
        if shape_handle is not None:
            return f"shape:{shape_handle}"
        wp_idx = self._arrow_waypoint_at(pos)
        if wp_idx is not None:
            return f"wp:{wp_idx}"
        roi_h = self._callout_handle_at(pos)
        if roi_h is not None:
            return f"roi:{roi_h}"
        anchor = self._arrow_anchor_at(pos)
        if anchor is not None:
            return f"anchor:{anchor}"
        item = self._selected_panel_item()
        if item is None:
            return None
        best: tuple[float, str] | None = None
        if self.manual_mode:
            for corner, point in self._corner_points_view(item).items():
                d = (point.x() - pos.x()) ** 2 + (point.y() - pos.y()) ** 2
                if d <= 11 ** 2 and (best is None or d < best[0]):
                    best = (d, f"resize:{corner}")
        for side, point in self._side_points_view(item).items():
            d = (point.x() - pos.x()) ** 2 + (point.y() - pos.y()) ** 2
            if d <= 12 ** 2 and (best is None or d < best[0]):
                best = (d, f"conn:{side}")
        return best[1] if best else None

    def _cursor_for_handle(self, key: str):
        if key.startswith("conn:"):
            return Qt.PointingHandCursor
        if key.startswith("wp:"):
            return Qt.SizeAllCursor
        if key.startswith("roi:"):
            sub = key.split(":", 1)[1]
            return Qt.SizeFDiagCursor if sub in ("tl", "br") else Qt.OpenHandCursor
        if key.startswith("shape:"):
            handle = key.split(":", 1)[1]
            if handle == "body":
                return Qt.ClosedHandCursor
            if handle == "rotate":
                return Qt.CrossCursor
            if handle in ("tl", "br"):
                return Qt.SizeFDiagCursor
            return Qt.SizeBDiagCursor
        if key.startswith("anchor:"):
            arrow = self._selected_arrow_item()
            side = ""
            if arrow is not None:
                side = (
                    arrow.from_side_used if key.endswith("from")
                    else arrow.to_side_used
                )
            return Qt.SizeVerCursor if side in ("left", "right") else Qt.SizeHorCursor
        if key == "resize:tl" or key == "resize:br":
            return Qt.SizeFDiagCursor
        if key == "resize:tr" or key == "resize:bl":
            return Qt.SizeBDiagCursor
        return Qt.ArrowCursor

    def _hover_hint_for(self, key: str | None) -> str:
        if key is None:
            return ""
        if key.startswith("conn:"):
            return "拖动圆点到另一张图创建箭头，Esc 取消"
        if key.startswith("anchor:"):
            return "拖动锚点改变箭头的起点/终点位置"
        if key.startswith("shape:"):
            if key.endswith("rotate"):
                return "拖动旋转图形形状"
            return "拖动四角调整图形形状大小"
        return "拖动四角缩放；默认锁定纵横比"

    def _set_hover(self, key: str | None) -> None:
        if key == self._hover_handle:
            return
        self._hover_handle = key
        hint = self._hover_hint_for(key)
        self._hover_hint = hint
        self.handleHoverChanged.emit(hint)
        self.viewport().update()

    def _update_hover(self, pos: QPointF) -> None:
        key = self._handle_at(pos)
        self._set_hover(key)
        if key is not None:
            cursor = self._cursor_for_handle(key)
            self.setCursor(cursor)
            self.viewport().setCursor(cursor)
        elif self.manual_mode:
            panel = self._panel_at(pos)
            if panel is not None:
                self.setCursor(Qt.OpenHandCursor)
                self.viewport().setCursor(Qt.OpenHandCursor)
            else:
                self.unsetCursor()
                self.viewport().unsetCursor()
        elif isinstance(self.itemAt(pos.toPoint()), GraphicShapeItem):
            self.setCursor(Qt.OpenHandCursor)
            self.viewport().setCursor(Qt.OpenHandCursor)
        else:
            self.unsetCursor()
            self.viewport().unsetCursor()

    def _clear_handle_states(self, *_args) -> None:
        if self._anchor_drag is not None:
            self._cancel_anchor_drag()
        if self._shape_action is not None:
            item = self._shape_action.get("item")
            if item is not None:
                item.sync_from_model(item.settings, self.margin_mm)
            self._shape_action = None
        self._hover_handle = None
        self._active_handle = None
        if self._hover_hint:
            self._hover_hint = ""
            self.handleHoverChanged.emit("")
        self.unsetCursor()
        self.viewport().update()

    def leaveEvent(self, event) -> None:
        self._clear_handle_states()
        super().leaveEvent(event)

    def set_margin(self, margin: float) -> None:
        self.margin_mm = margin

    def set_canvas_width(self, width: float) -> None:
        self.canvas_width_mm = width

    # -- manual geometry --------------------------------------------------
    def _corner_points_view(self, item: PanelItem) -> dict[str, QPointF]:
        r = item.mapRectToScene(item.rect)
        return {
            "tl": QPointF(self.mapFromScene(QPointF(r.left(), r.top()))),
            "tr": QPointF(self.mapFromScene(QPointF(r.right(), r.top()))),
            "bl": QPointF(self.mapFromScene(QPointF(r.left(), r.bottom()))),
            "br": QPointF(self.mapFromScene(QPointF(r.right(), r.bottom()))),
        }

    def _resize_corner_at(self, pos: QPointF) -> str | None:
        item = self._selected_panel_item()
        if item is None:
            return None
        for corner, point in self._corner_points_view(item).items():
            if (point.x() - pos.x()) ** 2 + (point.y() - pos.y()) ** 2 <= 11 ** 2:
                return corner
        return None

    def _fit_for(self, panel, w: float, h: float) -> str:
        if abs(w / max(1e-6, h) - panel.aspect) < 0.02:
            return "fill"
        return panel.fit_mode if panel.fit_mode in ("contain", "cover") else "contain"

    def _start_manual_move(self, item: PanelItem, pos: QPointF) -> None:
        self._manual_action = {
            "kind": "move",
            "item": item,
            "start": self.mapToScene(pos.toPoint()),
            "x": item.pos().x() - self.margin_mm,
            "y": item.pos().y() - self.margin_mm,
            "w": item.rect.width(),
            "h": item.rect.height(),
            "fit": item.fit,
            "changed": False,
            "snap_x": None,
            "snap_y": None,
        }
        self._clear_snap_guides()
        self.setCursor(Qt.ClosedHandCursor)

    def _start_manual_resize(self, item: PanelItem, corner: str, pos: QPointF) -> None:
        x = item.pos().x() - self.margin_mm
        y = item.pos().y() - self.margin_mm
        w = item.rect.width()
        h = item.rect.height()
        self._manual_action = {
            "kind": "resize",
            "item": item,
            "corner": corner,
            "start": self.mapToScene(pos.toPoint()),
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "fit": item.fit,
            "panel": item.panel,
            "changed": False,
            "snap_x": None,
            "snap_y": None,
            "start_edge_x": x + w if "r" in corner else x,
            "start_edge_y": y + h if "b" in corner else y,
        }
        self._clear_snap_guides()
        self.setCursor(Qt.SizeFDiagCursor)

    # -- arrow anchor handles ---------------------------------------------
    def _start_anchor_drag(self, endpoint: str, pos: QPointF) -> None:
        arrow = self._selected_arrow_item()
        if arrow is None:
            return
        self._anchor_drag = {
            "arrow": arrow,
            "endpoint": endpoint,
            "side": (
                arrow.from_side_used if endpoint == "from"
                else arrow.to_side_used
            ),
            "t": (
                arrow.from_t_used if endpoint == "from"
                else arrow.to_t_used
            ),
        }
        self._active_handle = f"anchor:{endpoint}"
        self.setFocus()
        self.setCursor(self._cursor_for_handle(self._active_handle))
        self.viewport().setCursor(self._cursor_for_handle(self._active_handle))
        self.viewport().update()

    def _update_anchor_drag(self, pos: QPointF) -> None:
        state = self._anchor_drag
        if state is None:
            return
        arrow: ArrowItem = state["arrow"]
        endpoint = state["endpoint"]
        panel_item = arrow.from_item if endpoint == "from" else arrow.to_item
        rect = ArrowItem._panel_rect(panel_item)
        side, t = nearest_anchor(rect, self.mapToScene(pos.toPoint()))
        step = 1.0 / max(1.0, rect.height()) if side in ("left", "right") \
            else 1.0 / max(1.0, rect.width())
        t = max(0.0, min(1.0, round(t / step) * step))
        state["side"] = side
        state["t"] = t
        arrow.set_anchor_override(endpoint, side, t)
        self.setCursor(self._cursor_for_handle(f"anchor:{endpoint}"))
        self.viewport().update()

    def _finish_anchor_drag(self) -> None:
        state = self._anchor_drag
        if state is None:
            return
        arrow: ArrowItem = state["arrow"]
        endpoint = state["endpoint"]
        side, t = state["side"], state["t"]
        self._anchor_drag = None
        self._active_handle = None
        self.viewport().unsetCursor()
        self.viewport().update()
        self.arrowAnchorChanged.emit(arrow.settings.id, endpoint, side, t)

    def _cancel_anchor_drag(self) -> None:
        state = self._anchor_drag
        if state is None:
            return
        state["arrow"].clear_anchor_override()
        self._anchor_drag = None
        self._active_handle = None
        self.viewport().update()

    # -- graphic arrow handles --------------------------------------------
    def _start_shape_action(
        self, item: GraphicShapeItem, kind: str, handle: str, pos: QPointF
    ) -> None:
        scene_pos = self.mapToScene(pos.toPoint())
        state = {
            "item": item, "kind": kind, "handle": handle,
            "start": scene_pos,
            "orig": item.scene_geometry(),
        }
        if kind == "move":
            selected_shapes = [
                si for si in self.scene().selectedItems()
                if isinstance(si, GraphicShapeItem)
            ]
            if len(selected_shapes) > 1 and item in selected_shapes:
                state["peers"] = [
                    (si, si.scene_geometry()) for si in selected_shapes
                ]
        elif kind == "resize":
            corner = handle
            opposite = {
                "tl": "br", "tr": "bl", "bl": "tr", "br": "tl",
            }[corner]
            local = {
                "tl": QPointF(0, 0), "tr": QPointF(item._w, 0),
                "bl": QPointF(0, item._h), "br": QPointF(item._w, item._h),
            }[opposite]
            state["anchor"] = item.mapToScene(local)
            state["rotation"] = math.radians(item.rotation())
            state["signs"] = {
                "tl": (-1, -1), "tr": (1, -1), "bl": (-1, 1), "br": (1, 1),
            }[corner]
        elif kind == "rotate":
            state["center"] = item.mapToScene(QPointF(item._w / 2, item._h / 2))
        self._shape_action = state
        self._active_handle = f"shape:{handle}"
        self.setFocus()
        self.setCursor(self._cursor_for_handle(self._active_handle))
        self.viewport().setCursor(self._cursor_for_handle(self._active_handle))
        self.viewport().update()

    @staticmethod
    def _rotate_point(point: QPointF, angle: float) -> QPointF:
        c, s = math.cos(angle), math.sin(angle)
        return QPointF(point.x() * c - point.y() * s, point.x() * s + point.y() * c)

    def _other_shape_rects(
        self, exclude_id: str
    ) -> list[tuple[float, float, float, float]]:
        out: list[tuple[float, float, float, float]] = []
        for shape_id, item in self.scene().shape_items.items():
            if shape_id == exclude_id:
                continue
            sx, sy, sw, sh, _rot = item.scene_geometry()
            out.append((sx, sy, sw, sh))
        return out

    def _snap_shape_move(
        self,
        raw_x: float,
        raw_y: float,
        w: float,
        h: float,
        item: GraphicShapeItem,
        state: dict,
        allow_smart: bool = True,
    ) -> tuple[float, float]:
        if not self.smart_guides:
            state["snap_x"] = state["snap_y"] = None
            self._clear_snap_guides()
            return round(raw_x * 2) / 2, round(raw_y * 2) / 2
        if not allow_smart:
            state["snap_x"] = state["snap_y"] = None
            self._clear_snap_guides()
            return round(raw_x * 2) / 2, round(raw_y * 2) / 2

        threshold = self._threshold_mm()
        prev_x = state.get("snap_x")
        prev_y = state.get("snap_y")
        # Snap shape-to-shape and shape-to-canvas only (ignore image panels).
        others = self._other_shape_rects(item.settings.id)
        xs = [
            c for c in self._collect_move_x(raw_x, raw_y, w, h, others)
            if self._choice_allowed(c, raw_x, prev_x, threshold)
        ]
        ys = [
            c for c in self._collect_move_y(raw_x, raw_y, w, h, others)
            if self._choice_allowed(c, raw_y, prev_y, threshold)
        ]
        xs.sort(key=lambda c: self._choice_score(c, prev_x))
        ys.sort(key=lambda c: self._choice_score(c, prev_y))

        cx = xs[0] if xs else None
        cy = ys[0] if ys else None
        x = cx.value if cx is not None else round(raw_x * 2) / 2
        y = cy.value if cy is not None else round(raw_y * 2) / 2

        guides: list[_AlignGuide] = []
        spacings: list[_SpacingGuide] = []
        for choice in (cx, cy):
            if choice is None:
                continue
            g, s = self._guides_from_choice(choice, (x, y, w, h))
            guides.extend(g)
            spacings.extend(s)
        self._align_guides = guides
        self._spacing_guides = spacings
        state["snap_x"] = cx.value if cx is not None else None
        state["snap_y"] = cy.value if cy is not None else None
        return x, y

    def _update_shape_action(
        self, pos: QPointF, keep_ratio: bool = False, allow_smart: bool = True
    ) -> None:
        state = self._shape_action
        if state is None:
            return
        item: GraphicShapeItem = state["item"]
        scene_pos = self.mapToScene(pos.toPoint())
        x, y, w, h, rotation = state["orig"]
        if state["kind"] == "move":
            dx = scene_pos.x() - state["start"].x()
            dy = scene_pos.y() - state["start"].y()
            peers = state.get("peers")
            if peers:
                sdx = round(dx * 2) / 2
                sdy = round(dy * 2) / 2
                self._clear_snap_guides()
                for peer, (px, py, pw, ph, prot) in peers:
                    peer.set_preview_geometry(px + sdx, py + sdy, pw, ph, prot)
            else:
                raw_x = state["orig"][0] + dx
                raw_y = state["orig"][1] + dy
                x, y = self._snap_shape_move(
                    raw_x, raw_y, w, h, item, state, allow_smart=allow_smart
                )
                item.set_preview_geometry(x, y, w, h, rotation)
        elif state["kind"] == "resize":
            vector = scene_pos - state["anchor"]
            local = self._rotate_point(vector, -state["rotation"])
            sx, sy = state["signs"]
            new_w = max(4.0, abs(local.x()))
            new_h = max(4.0, abs(local.y()))
            if keep_ratio:
                ratio = w / max(1e-6, h)
                if new_w / max(1e-6, new_h) > ratio:
                    new_w = new_h * ratio
                else:
                    new_h = new_w / ratio
            offset = self._rotate_point(
                QPointF(sx * new_w / 2, sy * new_h / 2), state["rotation"]
            )
            center = state["anchor"] + offset
            x = round((center.x() - self.margin_mm - new_w / 2) * 2) / 2
            y = round((center.y() - self.margin_mm - new_h / 2) * 2) / 2
            item.set_preview_geometry(x, y, new_w, new_h, rotation)
        elif state["kind"] == "rotate":
            center = state["center"]
            angle = math.degrees(math.atan2(
                scene_pos.y() - center.y(), scene_pos.x() - center.x()
            )) + 90.0
            item.set_preview_geometry(x, y, w, h, angle % 360.0)
        self.viewport().update()

    def _finish_shape_action(self) -> None:
        state = self._shape_action
        if state is None:
            return
        item: GraphicShapeItem = state["item"]
        peers = state.get("peers")
        self._shape_action = None
        self._active_handle = None
        self._clear_snap_guides()
        self.viewport().unsetCursor()
        self.viewport().update()
        if peers:
            moves = []
            for peer, _orig in peers:
                px, py, _pw, _ph, _prot = peer.scene_geometry()
                moves.append((peer.settings.id, px, py))
            self.shapesBatchMoved.emit(moves)
            return
        x, y, w, h, rotation = item.scene_geometry()
        self.shapeGeometryChanged.emit(
            item.settings.id, x, y, w, h, rotation
        )

    def _cancel_shape_action(self) -> None:
        state = self._shape_action
        if state is None:
            return
        peers = state.get("peers")
        if peers:
            for peer, _orig in peers:
                peer.sync_from_model(peer.settings, self.margin_mm)
        else:
            item: GraphicShapeItem = state["item"]
            item.sync_from_model(item.settings, self.margin_mm)
        self._shape_action = None
        self._active_handle = None
        self._clear_snap_guides()
        self.viewport().update()

    # -- smart alignment --------------------------------------------------
    def _threshold_mm(self) -> float:
        scale = PX_PER_MM_96 * max(0.1, self._zoom)
        return max(0.8, min(2.5, 6.0 / scale))

    def _other_panel_rects(
        self, exclude_id: str
    ) -> list[tuple[float, float, float, float]]:
        margin = self.margin_mm
        out: list[tuple[float, float, float, float]] = []
        for pid, item in self.scene().panel_items.items():
            if pid == exclude_id:
                continue
            out.append((
                item.pos().x() - margin,
                item.pos().y() - margin,
                item.rect.width(),
                item.rect.height(),
            ))
        return out

    def _in_bounds(self, x: float, y: float, w: float, h: float) -> bool:
        width = self.canvas_width_mm
        return (
            x >= -1e-6
            and y >= -1e-6
            and x + w <= width + 1e-6
            and w >= 0
            and h >= 0
        )

    def _overlaps_any(
        self, x: float, y: float, w: float, h: float, exclude_id: str
    ) -> bool:
        eps = 0.05
        for ox, oy, ow, oh in self._other_panel_rects(exclude_id):
            if (
                x + w > ox + eps
                and ox + ow > x + eps
                and y + h > oy + eps
                and oy + oh > y + eps
            ):
                return True
        return False

    def _choice_allowed(
        self,
        choice: _SnapChoice,
        raw: float,
        previous: float | None,
        threshold: float,
    ) -> bool:
        distance = abs(choice.value - raw)
        if distance <= threshold:
            return True
        return (
            previous is not None
            and abs(choice.value - previous) < 0.02
            and distance <= threshold * 2.0
        )

    def _choice_score(self, choice: _SnapChoice, previous: float | None) -> float:
        score = round(choice.distance, 6) + 0.35 * choice.priority
        if previous is not None and abs(choice.value - previous) < 0.02:
            score -= 0.20
        return score

    @staticmethod
    def _fmt_gap(value: float) -> str:
        return f"{max(0.0, value):.1f} mm"

    def _collect_move_x(
        self,
        raw_x: float,
        raw_y: float,
        w: float,
        h: float,
        others: list[tuple[float, float, float, float]],
    ) -> list[_SnapChoice]:
        out: list[_SnapChoice] = []
        moved = (
            ("left", raw_x), ("right", raw_x + w), ("center", raw_x + w / 2),
        )
        for ox, oy, ow, oh in others:
            target = (
                ("left", ox), ("right", ox + ow), ("center", ox + ow / 2),
            )
            for mk, mv in moved:
                for tk, tv in target:
                    if (mk == "center") != (tk == "center"):
                        continue
                    value = raw_x + (tv - mv)
                    out.append(_SnapChoice(
                        value, abs(value - raw_x), 1,
                        (ox, oy, ow, oh), "x", tv,
                        "center" if tk == "center" else "edge",
                    ))
        width = self.canvas_width_mm
        for mk, mv in moved:
            if mk == "center":
                tv = width / 2.0
                value = raw_x + (tv - mv)
                out.append(_SnapChoice(
                    value, abs(value - raw_x), 2, None, "x", tv, "center"
                ))
            else:
                for tv in (0.0, width):
                    value = raw_x + (tv - mv)
                    out.append(_SnapChoice(
                        value, abs(value - raw_x), 2, None, "x", tv, "edge"
                    ))
        out.extend(self._spacing_x_choices(raw_x, raw_y, w, h, others))
        return out

    def _collect_move_y(
        self,
        raw_x: float,
        raw_y: float,
        w: float,
        h: float,
        others: list[tuple[float, float, float, float]],
    ) -> list[_SnapChoice]:
        out: list[_SnapChoice] = []
        moved = (
            ("top", raw_y), ("bottom", raw_y + h), ("center", raw_y + h / 2),
        )
        for ox, oy, ow, oh in others:
            target = (
                ("top", oy), ("bottom", oy + oh), ("center", oy + oh / 2),
            )
            for mk, mv in moved:
                for tk, tv in target:
                    if (mk == "center") != (tk == "center"):
                        continue
                    value = raw_y + (tv - mv)
                    out.append(_SnapChoice(
                        value, abs(value - raw_y), 1,
                        (ox, oy, ow, oh), "y", tv,
                        "center" if tk == "center" else "edge",
                    ))
        # Top of the canvas is the only fixed vertical edge.
        tv = 0.0
        value = raw_y + (tv - raw_y)
        out.append(_SnapChoice(
            value, abs(value - raw_y), 2, None, "y", tv, "edge"
        ))
        out.extend(self._spacing_y_choices(raw_x, raw_y, w, h, others))
        return out

    def _spacing_x_choices(
        self,
        raw_x: float,
        raw_y: float,
        w: float,
        h: float,
        others: list[tuple[float, float, float, float]],
    ) -> list[_SnapChoice]:
        row = []
        for rect in others:
            ox, oy, ow, oh = rect
            overlap = min(raw_y + h, oy + oh) - max(raw_y, oy)
            if overlap >= 0.5 * min(h, oh):
                row.append(rect)
        row.sort(key=lambda r: r[0])
        out: list[_SnapChoice] = []
        y_mid = raw_y + h / 2.0
        for i in range(len(row) - 1):
            ax, ay, aw, ah = row[i]
            bx, by, bw, bh = row[i + 1]
            gap = bx - (ax + aw)
            if gap < 0.5:
                continue
            text = self._fmt_gap(gap)
            y_ab = (ay + ah / 2.0 + by + bh / 2.0) / 2.0
            # Continue the same gap to the left of A.
            value = ax - gap - w
            out.append(_SnapChoice(
                value, abs(value - raw_x), 0, None, spacings=[
                    _SpacingGuide("x", value + w, ax, y_mid, text),
                    _SpacingGuide("x", ax + aw, bx, y_ab, text),
                ],
            ))
            # Sit between A and B with two equal gaps.
            available = bx - (ax + aw)
            if available >= w + 1.0:
                equal_gap = (available - w) / 2.0
                value = ax + aw + equal_gap
                text_mid = self._fmt_gap(equal_gap)
                out.append(_SnapChoice(
                    value, abs(value - raw_x), 0, None, spacings=[
                        _SpacingGuide("x", ax + aw, value, y_mid, text_mid),
                        _SpacingGuide("x", value + w, bx, y_mid, text_mid),
                    ],
                ))
            # Continue the same gap to the right of B.
            value = bx + bw + gap
            out.append(_SnapChoice(
                value, abs(value - raw_x), 0, None, spacings=[
                    _SpacingGuide("x", ax + aw, bx, y_ab, text),
                    _SpacingGuide("x", bx + bw, value, y_mid, text),
                ],
            ))
        return out

    def _spacing_y_choices(
        self,
        raw_x: float,
        raw_y: float,
        w: float,
        h: float,
        others: list[tuple[float, float, float, float]],
    ) -> list[_SnapChoice]:
        col = []
        for rect in others:
            ox, oy, ow, oh = rect
            overlap = min(raw_x + w, ox + ow) - max(raw_x, ox)
            if overlap >= 0.5 * min(w, ow):
                col.append(rect)
        col.sort(key=lambda r: r[1])
        out: list[_SnapChoice] = []
        x_mid = raw_x + w / 2.0
        for i in range(len(col) - 1):
            ax, ay, aw, ah = col[i]
            bx, by, bw, bh = col[i + 1]
            gap = by - (ay + ah)
            if gap < 0.5:
                continue
            text = self._fmt_gap(gap)
            x_ab = (ax + aw / 2.0 + bx + bw / 2.0) / 2.0
            value = ay - gap - h
            out.append(_SnapChoice(
                value, abs(value - raw_y), 0, None, spacings=[
                    _SpacingGuide("y", value + h, ay, x_mid, text),
                    _SpacingGuide("y", ay + ah, by, x_ab, text),
                ],
            ))
            available = by - (ay + ah)
            if available >= h + 1.0:
                equal_gap = (available - h) / 2.0
                value = ay + ah + equal_gap
                text_mid = self._fmt_gap(equal_gap)
                out.append(_SnapChoice(
                    value, abs(value - raw_y), 0, None, spacings=[
                        _SpacingGuide("y", ay + ah, value, x_mid, text_mid),
                        _SpacingGuide("y", value + h, by, x_mid, text_mid),
                    ],
                ))
            value = by + bh + gap
            out.append(_SnapChoice(
                value, abs(value - raw_y), 0, None, spacings=[
                    _SpacingGuide("y", ay + ah, by, x_ab, text),
                    _SpacingGuide("y", by + bh, value, x_mid, text),
                ],
            ))
        return out

    def _guides_from_choice(
        self,
        choice: _SnapChoice,
        rect: tuple[float, float, float, float],
    ) -> tuple[list[_AlignGuide], list[_SpacingGuide]]:
        if choice.guide_axis is None:
            return [], list(choice.spacings)
        x, y, w, h = rect
        if choice.guide_axis == "x":
            if choice.target_rect is not None:
                ox, oy, ow, oh = choice.target_rect
                lo = min(y, oy)
                hi = max(y + h, oy + oh)
            else:
                lo = hi = None
            return [_AlignGuide("x", choice.guide_pos, lo, hi, choice.guide_kind)], []
        if choice.target_rect is not None:
            ox, oy, ow, oh = choice.target_rect
            lo = min(x, ox)
            hi = max(x + w, ox + ow)
        else:
            lo = hi = None
        return [_AlignGuide("y", choice.guide_pos, lo, hi, choice.guide_kind)], []

    def _clamp_grid(self, raw: float) -> float:
        return round(raw)

    def _snap_move(
        self,
        raw_x: float,
        raw_y: float,
        w: float,
        h: float,
        item: PanelItem,
        state: dict,
        allow_smart: bool = True,
    ) -> tuple[float, float]:
        if not self.smart_guides:
            state["snap_x"] = state["snap_y"] = None
            self._clear_snap_guides()
            return self._clamp_grid(raw_x), self._clamp_grid(raw_y)
        if not allow_smart:
            state["snap_x"] = state["snap_y"] = None
            self._clear_snap_guides()
            return raw_x, raw_y

        threshold = self._threshold_mm()
        prev_x = state.get("snap_x")
        prev_y = state.get("snap_y")
        others = self._other_panel_rects(item.panel.id)
        xs = [
            c for c in self._collect_move_x(raw_x, raw_y, w, h, others)
            if self._choice_allowed(c, raw_x, prev_x, threshold)
        ]
        ys = [
            c for c in self._collect_move_y(raw_x, raw_y, w, h, others)
            if self._choice_allowed(c, raw_y, prev_y, threshold)
        ]
        xs.sort(key=lambda c: self._choice_score(c, prev_x))
        ys.sort(key=lambda c: self._choice_score(c, prev_y))

        best = None
        for cx in [None] + xs[:4]:
            for cy in [None] + ys[:4]:
                x = cx.value if cx is not None else self._clamp_grid(raw_x)
                y = cy.value if cy is not None else self._clamp_grid(raw_y)
                if not self._in_bounds(x, y, w, h):
                    continue
                if not self.allow_overlap and self._overlaps_any(x, y, w, h, item.panel.id):
                    continue
                missing = (1 if cx is None else 0) + (1 if cy is None else 0)
                score = (
                    (self._choice_score(cx, prev_x) if cx else 0.0)
                    + (self._choice_score(cy, prev_y) if cy else 0.0)
                )
                key = (missing, score)
                if best is None or key < best[0]:
                    best = (key, x, y, cx, cy)

        if best is None:
            state["snap_x"] = state["snap_y"] = None
            self._clear_snap_guides()
            return self._clamp_grid(raw_x), self._clamp_grid(raw_y)

        _, x, y, cx, cy = best
        guides: list[_AlignGuide] = []
        spacings: list[_SpacingGuide] = []
        for choice in (cx, cy):
            if choice is None:
                continue
            g, s = self._guides_from_choice(choice, (x, y, w, h))
            guides.extend(g)
            spacings.extend(s)
        self._align_guides = guides
        self._spacing_guides = spacings
        state["snap_x"] = cx.value if cx is not None else None
        state["snap_y"] = cy.value if cy is not None else None
        return x, y

    def _collect_edge_candidates(
        self,
        axis: str,
        edge: float,
        others: list[tuple[float, float, float, float]],
    ) -> list[_SnapChoice]:
        out: list[_SnapChoice] = []
        for ox, oy, ow, oh in others:
            lines = (ox, ox + ow) if axis == "x" else (oy, oy + oh)
            for tv in lines:
                out.append(_SnapChoice(
                    tv, abs(tv - edge), 1, (ox, oy, ow, oh),
                    axis, tv, "edge",
                ))
        canvas_lines = (
            (0.0, self.canvas_width_mm) if axis == "x" else (0.0,)
        )
        for tv in canvas_lines:
            out.append(_SnapChoice(
                tv, abs(tv - edge), 2, None, axis, tv, "edge"
            ))
        return out

    def _snap_resize(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        corner: str,
        item: PanelItem,
        state: dict,
        allow_smart: bool = True,
    ) -> tuple[float, float, float, float]:
        if not self.smart_guides or not allow_smart:
            state["snap_x"] = state["snap_y"] = None
            self._clear_snap_guides()
            return x, y, w, h

        threshold = self._threshold_mm()
        prev_x = state.get("snap_x")
        prev_y = state.get("snap_y")
        moving_right = "r" in corner
        moving_bottom = "b" in corner
        anchor_x = x if moving_right else x + w
        anchor_y = y if moving_bottom else y + h
        edge_x = x + w if moving_right else x
        edge_y = y + h if moving_bottom else y
        others = self._other_panel_rects(item.panel.id)
        moved_x = abs(edge_x - float(state.get("start_edge_x", edge_x))) > 0.05
        moved_y = abs(edge_y - float(state.get("start_edge_y", edge_y))) > 0.05

        xs = []
        if moved_x:
            xs = [
                c for c in self._collect_edge_candidates("x", edge_x, others)
                if self._choice_allowed(c, edge_x, prev_x, threshold)
            ]
        ys = []
        if moved_y:
            ys = [
                c for c in self._collect_edge_candidates("y", edge_y, others)
                if self._choice_allowed(c, edge_y, prev_y, threshold)
            ]
        xs.sort(key=lambda c: self._choice_score(c, prev_x))
        ys.sort(key=lambda c: self._choice_score(c, prev_y))
        aspect = max(0.05, item.panel.aspect)
        locked = bool(item.panel.aspect_locked)

        def rect_for(vx: float, vy: float) -> tuple[float, float, float, float] | None:
            if moving_right:
                x2, w2 = anchor_x, vx - anchor_x
            else:
                x2, w2 = vx, anchor_x - vx
            if moving_bottom:
                y2, h2 = anchor_y, vy - anchor_y
            else:
                y2, h2 = vy, anchor_y - vy
            if w2 < 10.0 - 1e-6 or h2 < 10.0 - 1e-6:
                return None
            return x2, y2, w2, h2

        best = None
        if locked:
            for cx in xs[:8]:
                # Preserve the aspect ratio while keeping the opposite corner fixed.
                w2 = cx.value - anchor_x if moving_right else anchor_x - cx.value
                if w2 < 10.0 - 1e-6:
                    continue
                h2 = w2 / aspect
                x2 = anchor_x if moving_right else anchor_x - w2
                y2 = anchor_y if moving_bottom else anchor_y - h2
                rr = (x2, y2, w2, h2)
                if not self._in_bounds(*rr) or (not self.allow_overlap and self._overlaps_any(*rr, item.panel.id)):
                    continue
                score = self._choice_score(cx, prev_x)
                if best is None or score < best[0]:
                    best = (score, rr, cx, None)
            for cy in ys[:8]:
                h2 = cy.value - anchor_y if moving_bottom else anchor_y - cy.value
                if h2 < 10.0 - 1e-6:
                    continue
                w2 = h2 * aspect
                x2 = anchor_x if moving_right else anchor_x - w2
                y2 = anchor_y if moving_bottom else anchor_y - h2
                rr = (x2, y2, w2, h2)
                if not self._in_bounds(*rr) or (not self.allow_overlap and self._overlaps_any(*rr, item.panel.id)):
                    continue
                score = self._choice_score(cy, prev_y)
                if best is None or score < best[0]:
                    best = (score, rr, None, cy)
        else:
            for cx in [None] + xs[:4]:
                for cy in [None] + ys[:4]:
                    vx = cx.value if cx is not None else edge_x
                    vy = cy.value if cy is not None else edge_y
                    rect = rect_for(vx, vy)
                    if rect is None or not self._in_bounds(*rect):
                        continue
                    if not self.allow_overlap and self._overlaps_any(*rect, item.panel.id):
                        continue
                    missing = (1 if cx is None else 0) + (1 if cy is None else 0)
                    score = (
                        (self._choice_score(cx, prev_x) if cx else 0.0)
                        + (self._choice_score(cy, prev_y) if cy else 0.0)
                    )
                    key = (missing, score)
                    if best is None or key < best[0]:
                        best = (key, rect, cx, cy)
        if best is None:
            state["snap_x"] = state["snap_y"] = None
            self._clear_snap_guides()
            return x, y, w, h

        _, rect, cx, cy = best
        guides: list[_AlignGuide] = []
        for choice in (cx, cy):
            if choice is None:
                continue
            g, _ = self._guides_from_choice(choice, rect)
            guides.extend(g)
        self._align_guides = guides
        self._spacing_guides = []
        state["snap_x"] = cx.value if cx is not None else None
        state["snap_y"] = cy.value if cy is not None else None
        return rect

    def _update_manual(self, pos: QPointF) -> None:
        state = self._manual_action
        if state is None:
            return
        item: PanelItem = state["item"]
        start = state["start"]
        now = self.mapToScene(pos.toPoint())
        dx = now.x() - start.x()
        dy = now.y() - start.y()
        if QGuiApplication.keyboardModifiers() & Qt.ShiftModifier:
            if abs(dx) >= abs(dy):
                dy = 0.0
            else:
                dx = 0.0

        allow_smart = not bool(
            QGuiApplication.keyboardModifiers() & Qt.AltModifier
        )

        if state["kind"] == "move":
            x, y = self._snap_move(
                state["x"] + dx, state["y"] + dy,
                state["w"], state["h"], item, state, allow_smart,
            )
            w, h = state["w"], state["h"]
            fit = state["fit"]
            width = self.canvas_width_mm
            cx = max(0.0, min(x, max(0.0, width - w)))
            cy = max(0.0, y)
            if abs(cx - x) > 1e-6 or abs(cy - y) > 1e-6:
                self._clear_snap_guides()
            x, y = cx, cy
        else:
            x0, y0 = state["x"], state["y"]
            w0, h0 = state["w"], state["h"]
            corner = state["corner"]
            panel = state["panel"]
            aspect = max(0.05, panel.aspect)
            if panel.aspect_locked:
                dw = dx if corner in ("tr", "br") else -dx
                dh = dy if corner in ("bl", "br") else -dy
                if abs(dw) >= abs(dh) * aspect:
                    w = max(10.0, w0 + dw)
                    h = w / aspect
                else:
                    h = max(10.0, h0 + dh)
                    w = h * aspect
                x = x0 if corner in ("tr", "br") else x0 + w0 - w
                y = y0 if corner in ("bl", "br") else y0 + h0 - h
            else:
                x, y, w, h = x0, y0, w0, h0
                if corner in ("tl", "bl"):
                    x = x0 + dx
                    w = w0 - dx
                else:
                    w = w0 + dx
                if corner in ("tl", "tr"):
                    y = y0 + dy
                    h = h0 - dy
                else:
                    h = h0 + dy
                if w < 10:
                    if corner in ("tl", "bl"):
                        x = x0 + w0 - 10
                    w = 10
                if h < 10:
                    if corner in ("tl", "tr"):
                        y = y0 + h0 - 10
                    h = 10
            sx, sy, sw, sh = self._snap_resize(
                x, y, w, h, corner, item, state, allow_smart
            )
            pre_clamp = (sx, sy, sw, sh)
            width = self.canvas_width_mm
            if sx < 0:
                sw += sx
                sx = 0
            if sx + sw > width:
                sw = width - sx
            sx = max(0.0, sx)
            sy = max(0.0, sy)
            sw = max(10.0, sw)
            sh = max(10.0, sh)
            if any(
                abs(a - b) > 1e-6
                for a, b in zip((sx, sy, sw, sh), pre_clamp)
            ):
                self._clear_snap_guides()
            x, y, w, h = sx, sy, sw, sh
            fit = self._fit_for(panel, w, h)

        item.set_manual_geometry(
            self.margin_mm + x, self.margin_mm + y, w, h, fit
        )
        self.scene().refresh_arrows_for(item.panel.id)
        self.viewport().update()
        if (
            abs(x - state["x"]) > 1e-9 or abs(y - state["y"]) > 1e-9
            or abs(w - state["w"]) > 1e-9 or abs(h - state["h"]) > 1e-9
        ):
            state["changed"] = True

    def _finish_manual(self) -> None:
        state = self._manual_action
        self._manual_action = None
        self._active_handle = None
        self._clear_snap_guides()
        self.viewport().update()
        self.unsetCursor()
        if state is None or not state["changed"]:
            return
        item: PanelItem = state["item"]
        self.manualEditFinished.emit(
            item.panel.id,
            item.pos().x() - self.margin_mm,
            item.pos().y() - self.margin_mm,
            item.rect.width(),
            item.rect.height(),
        )

    def _cancel_manual(self) -> None:
        state = self._manual_action
        self._manual_action = None
        self._active_handle = None
        self._clear_snap_guides()
        self.viewport().update()
        self.unsetCursor()
        if state is None:
            return
        item: PanelItem = state["item"]
        item.set_manual_geometry(
            self.margin_mm + state["x"], self.margin_mm + state["y"],
            state["w"], state["h"], state["fit"],
        )
        self.scene().refresh_arrows_for(item.panel.id)
        self.viewport().update()

    def animate_geometry(
        self, moves: dict[str, tuple[float, float, float, float]],
        duration: int = 180, done=None,
    ) -> None:
        starts: dict[str, tuple[float, float, float, float]] = {}
        for panel_id in moves:
            item = self.scene().panel_items.get(panel_id)
            if item is None:
                continue
            starts[panel_id] = (
                item.pos().x() - self.margin_mm,
                item.pos().y() - self.margin_mm,
                item.rect.width(),
                item.rect.height(),
            )
        if not starts:
            if done:
                done()
            return
        self._animating = True
        anim = QVariantAnimation(self)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setDuration(duration)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        self._geometry_anim = anim

        def tick(value) -> None:
            t = float(value)
            for panel_id, start in starts.items():
                end = moves[panel_id]
                if panel_id not in self.scene().panel_items:
                    continue
                x = start[0] + (end[0] - start[0]) * t
                y = start[1] + (end[1] - start[1]) * t
                w = start[2] + (end[2] - start[2]) * t
                h = start[3] + (end[3] - start[3]) * t
                item = self.scene().panel_items[panel_id]
                item.set_manual_geometry(
                    self.margin_mm + x, self.margin_mm + y, w, h,
                    self._fit_for(item.panel, w, h),
                )
                self.scene().refresh_arrows_for(panel_id)
            self.viewport().update()

        anim.valueChanged.connect(tick)

        def finished() -> None:
            self._animating = False
            self._geometry_anim = None
            if done:
                done()

        anim.finished.connect(finished)
        anim.start()

    # -- connector handles ------------------------------------------------
    def _selected_panel_item(self) -> PanelItem | None:
        for item in self.scene().selectedItems():
            if isinstance(item, PanelItem):
                return item
        return None

    @staticmethod
    def _side_point_scene(item: PanelItem, side: str) -> QPointF:
        r = item.mapRectToScene(item.visual_rect())
        return {
            "left": QPointF(r.left(), r.center().y()),
            "right": QPointF(r.right(), r.center().y()),
            "top": QPointF(r.center().x(), r.top()),
            "bottom": QPointF(r.center().x(), r.bottom()),
        }[side]

    def _side_points_view(self, item: PanelItem) -> dict[str, QPointF]:
        return {
            side: QPointF(self.mapFromScene(self._side_point_scene(item, side)))
            for side in ("left", "right", "top", "bottom")
        }

    def _connector_side_at(self, pos: QPointF) -> str | None:
        item = self._selected_panel_item()
        if item is None:
            return None
        for side, point in self._side_points_view(item).items():
            if (point.x() - pos.x()) ** 2 + (point.y() - pos.y()) ** 2 <= 12 ** 2:
                return side
        return None

    def _panel_at(self, pos: QPointF) -> PanelItem | None:
        for item in self.items(pos.toPoint()):
            if isinstance(item, PanelItem):
                return item
        return None

    def _nearest_side(self, item: PanelItem, pos: QPointF) -> str:
        points = self._side_points_view(item)
        return min(
            points,
            key=lambda side: (points[side].x() - pos.x()) ** 2
            + (points[side].y() - pos.y()) ** 2,
        )

    def _start_connector(self, item: PanelItem, side: str, pos: QPointF) -> None:
        self._connect_source = item
        self._connect_side = side
        preview = QGraphicsPathItem()
        pen = QPen(QColor(theme.ACCENT))
        pen.setStyle(Qt.DashLine)
        pen.setWidthF(1.6)
        pen.setCosmetic(True)
        preview.setPen(pen)
        preview.setBrush(Qt.NoBrush)
        preview.setZValue(40)
        self.scene().addItem(preview)
        self._connect_preview = preview
        self.setCursor(Qt.CrossCursor)
        self._update_connector(pos)

    def _clear_connect_target(self) -> None:
        if self._connect_target is not None:
            self._connect_target.drag_hover = False
            self._connect_target.update()
            self._connect_target = None

    def _update_connector(self, pos: QPointF) -> None:
        if self._connect_source is None or self._connect_preview is None:
            return
        start = self._side_point_scene(self._connect_source, self._connect_side or "right")
        target = self._panel_at(pos)
        if target is self._connect_source:
            target = None

        if target is not self._connect_target:
            self._clear_connect_target()
            if target is not None:
                self._connect_target = target
                target.drag_hover = True
                target.update()

        if target is not None:
            side = self._nearest_side(target, pos)
            end = self._side_point_scene(target, side)
        else:
            end = self.mapToScene(pos.toPoint())

        path = QPainterPath(start)
        path.lineTo(end)
        self._connect_preview.setPath(path)

    def _finish_connector(self, pos: QPointF) -> None:
        source = self._connect_source
        side = self._connect_side
        target = self._panel_at(pos)
        if target is self._connect_source:
            target = None
        if source is not None and target is not None and side is not None:
            to_side = self._nearest_side(target, pos)
            self.arrowConnectRequested.emit(
                source.panel.id, target.panel.id, side, to_side
            )
        self._cancel_connector()

    def _cancel_connector(self) -> None:
        self._clear_connect_target()
        if self._connect_preview is not None:
            self.scene().removeItem(self._connect_preview)
            self._connect_preview = None
        self._connect_source = None
        self._connect_side = None
        self._active_handle = None
        self.unsetCursor()
        self.viewport().update()

    def viewportEvent(self, event) -> bool:
        result = super().viewportEvent(event)
        if self.read_only or event.type() not in (
            QEvent.MouseMove, QEvent.HoverMove, QEvent.HoverEnter,
        ):
            return result
        buttons = event.buttons() if hasattr(event, "buttons") else Qt.NoButton
        if buttons & Qt.LeftButton:
            return result
        try:
            pos = QPointF(event.position())
        except Exception:
            return result
        key = self._handle_at(pos)
        if key is not None:
            self.viewport().setCursor(self._cursor_for_handle(key))
        elif isinstance(self.itemAt(pos.toPoint()), GraphicShapeItem):
            self.viewport().setCursor(Qt.OpenHandCursor)
        return result

    def _start_pan(self, pos: QPointF) -> None:
        self._pan_state = {
            "start": QPointF(pos),
            "hbar": self.horizontalScrollBar().value(),
            "vbar": self.verticalScrollBar().value(),
        }
        self.setCursor(Qt.ClosedHandCursor)
        self.viewport().setCursor(Qt.ClosedHandCursor)

    def _update_pan(self, pos: QPointF) -> None:
        if self._pan_state is None:
            return
        delta = pos - self._pan_state["start"]
        self.horizontalScrollBar().setValue(self._pan_state["hbar"] - round(delta.x()))
        self.verticalScrollBar().setValue(self._pan_state["vbar"] - round(delta.y()))

    def _finish_pan(self) -> None:
        self._pan_state = None
        if self._space_down:
            self.setCursor(Qt.OpenHandCursor)
            self.viewport().setCursor(Qt.OpenHandCursor)
        else:
            self.unsetCursor()
            self.viewport().unsetCursor()

    def _update_label_drag(self, pos: QPointF) -> None:
        state = self._label_drag
        if state is None:
            return
        if not state["moved"] and (pos - state["start_view"]).manhattanLength() <= 3:
            return
        state["moved"] = True
        self.viewport().setCursor(Qt.ClosedHandCursor)
        scene_pos = self.mapToScene(pos.toPoint())
        if state["kind"] == "arrow":
            delta = scene_pos - state["start_scene"]
            nx = round((state["orig"][0] + delta.x()) * 10) / 10
            ny = round((state["orig"][1] + delta.y()) * 10) / 10
            state["cur"] = (nx, ny)
            state["arrow_item"].set_label_offset_override((state["secondary"], nx, ny))
        elif state["kind"] == "shape":
            shape_item: GraphicShapeItem = state["shape_item"]
            d_local = shape_item.mapFromScene(scene_pos) - shape_item.mapFromScene(state["start_scene"])
            nx = round((state["orig"][0] + d_local.x()) * 10) / 10
            ny = round((state["orig"][1] + d_local.y()) * 10) / 10
            state["cur"] = (nx, ny)
            shape_item.set_label_offset_override((nx, ny))
        self.viewport().update()

    def _finish_label_drag(self) -> None:
        state = self._label_drag
        self._label_drag = None
        self.viewport().unsetCursor()
        if state is None:
            return
        if state["kind"] == "arrow":
            arrow_item: ArrowItem = state["arrow_item"]
            arrow_item.set_label_offset_override(None)
            if state["moved"] and "cur" in state:
                nx, ny = state["cur"]
                self.arrowLabelOffsetChanged.emit(
                    arrow_item.settings.id, state["secondary"], nx, ny
                )
        elif state["kind"] == "shape":
            shape_item: GraphicShapeItem = state["shape_item"]
            shape_item.set_label_offset_override(None)
            if state["moved"] and "cur" in state:
                nx, ny = state["cur"]
                self.shapeLabelOffsetChanged.emit(shape_item.settings.id, nx, ny)
        self.viewport().update()

    def _cancel_label_drag(self) -> None:
        state = self._label_drag
        self._label_drag = None
        self.viewport().unsetCursor()
        if state is None:
            return
        if state["kind"] == "arrow":
            state["arrow_item"].set_label_offset_override(None)
        elif state["kind"] == "shape":
            state["shape_item"].set_label_offset_override(None)
        self.viewport().update()

    def _start_waypoint_drag(self, idx: int, pos: QPointF) -> None:
        arrow = self._selected_arrow_item()
        if arrow is None:
            return
        self._waypoint_drag = {"arrow": arrow, "idx": idx}
        self._active_handle = f"wp:{idx}"
        self.viewport().setCursor(Qt.SizeAllCursor)
        self._update_waypoint_drag(pos, snap=True)

    def _update_waypoint_drag(self, pos: QPointF, snap: bool = True) -> None:
        if self._waypoint_drag is None:
            return
        arrow: ArrowItem = self._waypoint_drag["arrow"]
        idx: int = self._waypoint_drag["idx"]
        scene_pos = self.mapToScene(pos.toPoint())
        cx = scene_pos.x() - self.margin_mm
        cy = scene_pos.y() - self.margin_mm
        if snap:
            cx = round(cx * 2) / 2
            cy = round(cy * 2) / 2
        self._waypoint_drag["cur"] = (round(cx, 2), round(cy, 2))
        arrow.set_waypoint_override((idx, QPointF(self.margin_mm + cx, self.margin_mm + cy)))
        self.viewport().update()

    def _finish_waypoint_drag(self) -> None:
        state = self._waypoint_drag
        self._waypoint_drag = None
        self._active_handle = None
        self.viewport().unsetCursor()
        if state is None:
            return
        arrow: ArrowItem = state["arrow"]
        arrow.set_waypoint_override(None)
        if "cur" in state:
            cx, cy = state["cur"]
            self.arrowWaypointMoved.emit(arrow.settings.id, state["idx"], cx, cy)
        self.viewport().update()

    def _cancel_waypoint_drag(self) -> None:
        state = self._waypoint_drag
        self._waypoint_drag = None
        self._active_handle = None
        self.viewport().unsetCursor()
        if state is not None:
            state["arrow"].set_waypoint_override(None)
        self.viewport().update()

    def _start_roi_drag(self, handle: str, pos: QPointF) -> None:
        arrow = self._selected_arrow_item()
        if arrow is None:
            return
        raw = getattr(arrow.settings, "roi_rect", None) or [0.35, 0.35, 0.3, 0.3]
        self._roi_drag = {
            "arrow": arrow,
            "handle": handle,
            "orig": [float(v) for v in raw[:4]],
            "start_scene": self.mapToScene(pos.toPoint()),
        }
        self._active_handle = f"roi:{handle}"
        self.viewport().setCursor(
            Qt.SizeFDiagCursor if handle in ("tl", "br") else Qt.ClosedHandCursor
        )

    def _update_roi_drag(self, pos: QPointF) -> None:
        state = self._roi_drag
        if state is None:
            return
        arrow: ArrowItem = state["arrow"]
        r0 = arrow._panel_rect(arrow.from_item)
        if r0.width() < 1e-6 or r0.height() < 1e-6:
            return
        scene_pos = self.mapToScene(pos.toPoint())
        ox, oy, ow, oh = state["orig"]
        handle = state["handle"]
        if handle == "move":
            dx = (scene_pos.x() - state["start_scene"].x()) / r0.width()
            dy = (scene_pos.y() - state["start_scene"].y()) / r0.height()
            nx = max(0.0, min(1.0 - ow, ox + dx))
            ny = max(0.0, min(1.0 - oh, oy + dy))
            cur = [round(nx, 4), round(ny, 4), round(ow, 4), round(oh, 4)]
        elif handle == "br":
            px = (scene_pos.x() - r0.x()) / r0.width()
            py = (scene_pos.y() - r0.y()) / r0.height()
            nw = max(0.05, min(1.0 - ox, px - ox))
            nh = max(0.05, min(1.0 - oy, py - oy))
            cur = [round(ox, 4), round(oy, 4), round(nw, 4), round(nh, 4)]
        else:  # "tl"
            px = (scene_pos.x() - r0.x()) / r0.width()
            py = (scene_pos.y() - r0.y()) / r0.height()
            right, bottom = ox + ow, oy + oh
            nx = max(0.0, min(right - 0.05, px))
            ny = max(0.0, min(bottom - 0.05, py))
            cur = [round(nx, 4), round(ny, 4), round(right - nx, 4), round(bottom - ny, 4)]
        state["cur"] = cur
        arrow.set_roi_override(cur)
        self.viewport().update()

    def _finish_roi_drag(self) -> None:
        state = self._roi_drag
        self._roi_drag = None
        self._active_handle = None
        self.viewport().unsetCursor()
        if state is None:
            return
        arrow: ArrowItem = state["arrow"]
        arrow.set_roi_override(None)
        if "cur" in state:
            nx, ny, nw, nh = state["cur"]
            self.arrowRoiChanged.emit(arrow.settings.id, nx, ny, nw, nh)
        self.viewport().update()

    def _cancel_roi_drag(self) -> None:
        state = self._roi_drag
        self._roi_drag = None
        self._active_handle = None
        self.viewport().unsetCursor()
        if state is not None:
            state["arrow"].set_roi_override(None)
        self.viewport().update()

    # -- drag to swap -----------------------------------------------------
    def mousePressEvent(self, event) -> None:
        if self.read_only:
            super().mousePressEvent(event)
            return
        if self._animating:
            event.accept()
            return
        if event.button() == Qt.MiddleButton or (
            event.button() == Qt.LeftButton and self._space_down
        ):
            self.setFocus()
            self._start_pan(event.position())
            event.accept()
            return
        if event.button() == Qt.LeftButton:
            shape_handle = self._shape_handle_at(event.position())
            shape_item = self._selected_shape_item()
            if shape_handle is not None and shape_item is not None:
                kind = "rotate" if shape_handle == "rotate" else "resize"
                self._start_shape_action(shape_item, kind, shape_handle, event.position())
                event.accept()
                return
            item = self.itemAt(event.position().toPoint())
            scene_pos = self.mapToScene(event.position().toPoint())
            multi_mod = bool(event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier))
            if isinstance(item, ArrowLabelItem) and not multi_mod:
                self.setFocus()
                self.scene().clearSelection()
                item.arrow.setSelected(True)
                s = item.arrow.settings
                is_sec = bool(
                    item.arrow._has_label2
                    and item.arrow._label2_box.adjusted(-0.8, -0.8, 0.8, 0.8).contains(scene_pos)
                )
                orig = (
                    (
                        getattr(s, "label_secondary_offset_x_mm", 0.0),
                        getattr(s, "label_secondary_offset_y_mm", 0.0),
                    )
                    if is_sec
                    else (s.label_offset_x_mm, s.label_offset_y_mm)
                )
                self._label_drag = {
                    "kind": "arrow",
                    "arrow_item": item.arrow,
                    "secondary": is_sec,
                    "start_scene": scene_pos,
                    "start_view": QPointF(event.position()),
                    "moved": False,
                    "orig": orig,
                }
                event.accept()
                return
            if isinstance(item, GraphicShapeItem):
                self.setFocus()
                if multi_mod:
                    item.setSelected(not item.isSelected())
                    event.accept()
                    return
                if not item.isSelected():
                    self.scene().clearSelection()
                    item.setSelected(True)
                if item.external_label_contains(scene_pos):
                    self._label_drag = {
                        "kind": "shape",
                        "shape_item": item,
                        "start_scene": scene_pos,
                        "start_view": QPointF(event.position()),
                        "moved": False,
                        "orig": (
                            item.settings.label_offset_x_mm,
                            item.settings.label_offset_y_mm,
                        ),
                    }
                    event.accept()
                    return
                self._start_shape_action(item, "move", "body", event.position())
                event.accept()
                return
            wp_idx = self._arrow_waypoint_at(event.position())
            if wp_idx is not None:
                self.setFocus()
                self._start_waypoint_drag(wp_idx, event.position())
                event.accept()
                return
            roi_h = self._callout_handle_at(event.position())
            if roi_h is not None:
                self.setFocus()
                self._start_roi_drag(roi_h, event.position())
                event.accept()
                return
            anchor = self._arrow_anchor_at(event.position())
            if anchor is not None:
                self._start_anchor_drag(anchor, event.position())
                event.accept()
                return
            side = self._connector_side_at(event.position())
            if side is not None:
                item = self._selected_panel_item()
                if item is not None:
                    self._active_handle = f"conn:{side}"
                    self._start_connector(item, side, event.position())
                    self.viewport().update()
                    event.accept()
                    return
            item = self.itemAt(event.position().toPoint())
            if self.manual_mode:
                corner = self._resize_corner_at(event.position())
                if corner is not None:
                    selected = self._selected_panel_item()
                    if selected is not None:
                        self.setFocus()
                        self._active_handle = f"resize:{corner}"
                        self._start_manual_resize(selected, corner, event.position())
                        self.viewport().update()
                        event.accept()
                        return
                if isinstance(item, PanelItem):
                    self.setFocus()
                    if multi_mod:
                        item.setSelected(not item.isSelected())
                        event.accept()
                        return
                    self.scene().clearSelection()
                    item.setSelected(True)
                    self._start_manual_move(item, event.position())
                    event.accept()
                    return
            if isinstance(item, PanelItem):
                if multi_mod:
                    self.setFocus()
                    item.setSelected(not item.isSelected())
                    event.accept()
                    return
                self._press_item = item
                self._press_pos = event.position()
                self._dragging = False
            elif item is None:
                self.setFocus()
                if not multi_mod:
                    self.scene().clearSelection()
                self._marquee_start = event.position()
                self._marquee_rect = QRectF(event.position(), event.position())
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self.read_only:
            super().mouseMoveEvent(event)
            return
        if self._pan_state is not None:
            self._update_pan(event.position())
            event.accept()
            return
        if self._label_drag is not None:
            self._update_label_drag(event.position())
            event.accept()
            return
        if self._waypoint_drag is not None:
            self._update_waypoint_drag(
                event.position(), snap=not bool(event.modifiers() & Qt.AltModifier)
            )
            event.accept()
            return
        if self._roi_drag is not None:
            self._update_roi_drag(event.position())
            event.accept()
            return
        if self._shape_action is not None:
            self._update_shape_action(
                event.position(),
                bool(event.modifiers() & Qt.ShiftModifier),
                allow_smart=not bool(event.modifiers() & Qt.AltModifier),
            )
            event.accept()
            return
        if self._anchor_drag is not None:
            self._update_anchor_drag(event.position())
            event.accept()
            return
        if self._manual_action is not None:
            self._update_manual(event.position())
            event.accept()
            return
        if self._connect_source is not None:
            self._update_connector(event.position())
            event.accept()
            return
        if self._marquee_start is not None:
            self._marquee_rect = QRectF(self._marquee_start, event.position()).normalized()
            self.viewport().update()
            event.accept()
            return
        if not (event.buttons() & Qt.LeftButton):
            self._update_hover(event.position())
            event.accept()
            return
        if self._press_item is not None and event.buttons() & Qt.LeftButton:
            if not self._dragging:
                if (event.position() - self._press_pos).manhattanLength() > 6:
                    self._dragging = True
                    self.setCursor(Qt.ClosedHandCursor)
            if self._dragging:
                target = self.itemAt(event.position().toPoint())
                target = target if isinstance(target, PanelItem) and target is not self._press_item else None
                if target is not self._hover_item:
                    if self._hover_item is not None:
                        self._hover_item.drag_hover = False
                        self._hover_item.update()
                    self._hover_item = target
                    if target is not None:
                        target.drag_hover = True
                        target.update()
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self.read_only:
            super().mouseReleaseEvent(event)
            return
        if self._pan_state is not None:
            self._finish_pan()
            event.accept()
            return
        if self._label_drag is not None:
            self._finish_label_drag()
            event.accept()
            return
        if self._waypoint_drag is not None:
            self._finish_waypoint_drag()
            event.accept()
            return
        if self._roi_drag is not None:
            self._finish_roi_drag()
            event.accept()
            return
        if self._shape_action is not None:
            self._finish_shape_action()
            event.accept()
            return
        if self._anchor_drag is not None:
            self._finish_anchor_drag()
            event.accept()
            return
        if self._manual_action is not None:
            self._finish_manual()
            self._active_handle = None
            self.viewport().update()
            event.accept()
            return
        if self._marquee_start is not None:
            rect = self._marquee_rect or QRectF()
            self._marquee_start = None
            self._marquee_rect = None
            if rect.width() > 4 or rect.height() > 4:
                scene_rect = self.mapToScene(rect.toRect()).boundingRect()
                items = self.scene().items(scene_rect, Qt.IntersectsItemShape)
                shapes = [i for i in items if isinstance(i, GraphicShapeItem)]
                panels = [i for i in items if isinstance(i, PanelItem)]
                targets = shapes if shapes else (panels if self.manual_mode else [])
                for t in targets:
                    t.setSelected(True)
            self.viewport().update()
            event.accept()
            return
        if self._connect_source is not None:
            self._finish_connector(event.position())
            self._active_handle = None
            self.viewport().update()
            event.accept()
            return
        self._active_handle = None
        was_drag = self._dragging
        source = self._press_item
        if self._hover_item is not None:
            self._hover_item.drag_hover = False
            self._hover_item.update()
            self._hover_item = None
        self._press_item = None
        self._dragging = False
        self.unsetCursor()
        super().mouseReleaseEvent(event)
        if was_drag and source is not None:
            target = self.itemAt(event.position().toPoint())
            if isinstance(target, PanelItem) and target is not source:
                self.swapRequested.emit(source.panel.id, target.panel.id)
        if was_drag:
            event.accept()

    def mouseDoubleClickEvent(self, event) -> None:
        if self.read_only:
            super().mouseDoubleClickEvent(event)
            return
        if self._label_drag is not None:
            self._cancel_label_drag()
        item = self.itemAt(event.position().toPoint())
        if isinstance(item, ArrowLabelItem):
            scene_pos = self.mapToScene(event.position().toPoint())
            if (
                item.arrow._has_label2
                and item.arrow._label2_box.adjusted(-0.8, -0.8, 0.8, 0.8).contains(scene_pos)
            ):
                item.arrow._edit_label_target = "secondary"
            else:
                item.arrow._edit_label_target = "primary"
            self.arrowEditRequested.emit(item.arrow.settings.id)
            event.accept()
            return
        if isinstance(item, GraphicShapeItem):
            self.shapeEditRequested.emit(item.settings.id)
            event.accept()
            return
        if isinstance(item, ArrowItem):
            self.arrowEditRequested.emit(item.settings.id)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Space and not event.isAutoRepeat() and not self.read_only:
            self._space_down = True
            if self._pan_state is None:
                self.setCursor(Qt.OpenHandCursor)
                self.viewport().setCursor(Qt.OpenHandCursor)
            event.accept()
            return
        if event.matches(QKeySequence.Undo):
            self.undoRequested.emit()
            event.accept()
            return
        if event.matches(QKeySequence.Redo):
            self.redoRequested.emit()
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._label_drag is not None:
            self._cancel_label_drag()
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._waypoint_drag is not None:
            self._cancel_waypoint_drag()
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._roi_drag is not None:
            self._cancel_roi_drag()
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._marquee_start is not None:
            self._marquee_start = None
            self._marquee_rect = None
            self.viewport().update()
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._shape_action is not None:
            self._cancel_shape_action()
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._anchor_drag is not None:
            self._cancel_anchor_drag()
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._connect_source is not None:
            self._cancel_connector()
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._manual_action is not None:
            self._cancel_manual()
            event.accept()
            return
        if event.key() == Qt.Key_Delete and not self.read_only:
            selected = self.scene().selectedItems()
            shape_ids = [i.settings.id for i in selected if isinstance(i, GraphicShapeItem)]
            arrow_ids = [i.settings.id for i in selected if isinstance(i, ArrowItem)]
            if len(shape_ids) + len(arrow_ids) > 1:
                self.batchDeleteRequested.emit(shape_ids, arrow_ids)
                event.accept()
                return
            if shape_ids:
                self.shapeDeleteRequested.emit(shape_ids[0])
                event.accept()
                return
            if arrow_ids:
                self.arrowDeleteRequested.emit(arrow_ids[0])
                event.accept()
                return
        if (
            not self.read_only
            and event.key() in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down)
        ):
            selected = self.scene().selectedItems()
            has_shapes = any(isinstance(i, GraphicShapeItem) for i in selected)
            has_manual_panels = self.manual_mode and any(
                isinstance(i, PanelItem) for i in selected
            )
            if has_shapes or has_manual_panels:
                mods = event.modifiers()
                step = (
                    5.0 if (mods & Qt.ShiftModifier)
                    else (0.2 if (mods & Qt.AltModifier) else 1.0)
                )
                dx = -step if event.key() == Qt.Key_Left else (step if event.key() == Qt.Key_Right else 0.0)
                dy = -step if event.key() == Qt.Key_Up else (step if event.key() == Qt.Key_Down else 0.0)
                self.nudgeRequested.emit(dx, dy)
                event.accept()
                return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self._space_down = False
            if self._pan_state is None:
                self.unsetCursor()
                self.viewport().unsetCursor()
            event.accept()
            return
        super().keyReleaseEvent(event)

    def focusOutEvent(self, event) -> None:
        if self._space_down:
            self._space_down = False
            if self._pan_state is None:
                self.unsetCursor()
                self.viewport().unsetCursor()
        super().focusOutEvent(event)

    def contextMenuEvent(self, event) -> None:
        if self.read_only:
            super().contextMenuEvent(event)
            return
        selected = self.scene().selectedItems()
        shapes = [i for i in selected if isinstance(i, GraphicShapeItem)]
        panels = [i for i in selected if isinstance(i, PanelItem)] if self.manual_mode else []
        count = len(shapes) if len(shapes) >= 2 else len(panels)
        if count < 2:
            hit = self.itemAt(event.pos())
            arrow = hit if isinstance(hit, ArrowItem) else self._selected_arrow_item()
            if arrow is not None and arrow.settings.style != "callout":
                self.scene().clearSelection()
                arrow.setSelected(True)
                pos_f = QPointF(event.pos())
                scene_pos = self.mapToScene(event.pos())
                wp_idx = self._arrow_waypoint_at(pos_f)
                menu = QMenu(self)
                if wp_idx is not None:
                    del_act = menu.addAction("删除此拐点")
                    del_act.triggered.connect(
                        lambda checked=False, aid=arrow.settings.id, i=wp_idx:
                        self.arrowWaypointRemoved.emit(aid, i)
                    )
                else:
                    ins_idx = self._best_waypoint_insert_index(arrow, scene_pos, self.margin_mm)
                    cx = round((scene_pos.x() - self.margin_mm) * 2) / 2
                    cy = round((scene_pos.y() - self.margin_mm) * 2) / 2
                    add_act = menu.addAction("在此处添加拐点")
                    add_act.triggered.connect(
                        lambda checked=False, aid=arrow.settings.id, i=ins_idx, x=cx, y=cy:
                        self.arrowWaypointAdded.emit(aid, i, x, y)
                    )
                if getattr(arrow.settings, "waypoints", None):
                    menu.addSeparator()
                    rst_act = menu.addAction("重置为自动路由")
                    rst_act.triggered.connect(
                        lambda checked=False, aid=arrow.settings.id:
                        self.arrowWaypointRemoved.emit(aid, -1)
                    )
                menu.exec(event.globalPos())
                return
            super().contextMenuEvent(event)
            return
        menu = QMenu(self)
        actions = [
            ("左对齐", "left"),
            ("水平居中", "hcenter"),
            ("右对齐", "right"),
            (None, None),
            ("顶端对齐", "top"),
            ("垂直居中", "vcenter"),
            ("底端对齐", "bottom"),
        ]
        if count >= 3:
            actions.extend([
                (None, None),
                ("横向等距分布", "dist_h"),
                ("纵向等距分布", "dist_v"),
            ])
        for label, mode in actions:
            if label is None:
                menu.addSeparator()
                continue
            act = menu.addAction(label)
            act.triggered.connect(
                lambda checked=False, m=mode: self.contextAlignRequested.emit(m)
            )
        menu.exec(event.globalPos())

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:
        if self.read_only:
            return
        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QPainter.Antialiasing, True)
        self._draw_align_guides(painter)
        if self._marquee_rect is not None:
            painter.setPen(QPen(QColor(0, 113, 227, 200), 1.2, Qt.SolidLine))
            painter.setBrush(QColor(0, 113, 227, 30))
            painter.drawRect(self._marquee_rect)
        shape = self._selected_shape_item()
        if shape is not None:
            points = self._shape_handles_view(shape)
            rotate = points["rotate"]
            top_center = QPointF(
                (points["tl"].x() + points["tr"].x()) / 2,
                (points["tl"].y() + points["tr"].y()) / 2,
            )
            painter.setPen(QPen(QColor(theme.ACCENT), 1.2, Qt.DashLine))
            painter.drawLine(top_center, rotate)
            for corner in ("tl", "tr", "bl", "br"):
                key = f"shape:{corner}"
                hot = key in (self._hover_handle, self._active_handle)
                point = points[corner]
                if hot:
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor(0, 113, 227, 50))
                    painter.drawEllipse(point, 11.5, 11.5)
                    half = 7.0
                    painter.setPen(QPen(QColor("#FFFFFF"), 2.2))
                    painter.setBrush(QColor(theme.ACCENT))
                    painter.drawRect(QRectF(
                        point.x() - half, point.y() - half, half * 2, half * 2
                    ))
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor("#FFFFFF"))
                    painter.drawEllipse(point, 1.7, 1.7)
                else:
                    half = 4.5
                    painter.setPen(QPen(QColor(theme.ACCENT), 1.4))
                    painter.setBrush(QColor("#FFFFFF"))
                    painter.drawRect(QRectF(
                        point.x() - half, point.y() - half, half * 2, half * 2
                    ))
            hot = "shape:rotate" in (self._hover_handle, self._active_handle)
            if hot:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(0, 113, 227, 55))
                painter.drawEllipse(rotate, 11.5, 11.5)
                painter.setPen(QPen(QColor("#FFFFFF"), 2.2))
                painter.setBrush(QColor(theme.ACCENT))
                radius = 6.8
            else:
                painter.setPen(QPen(QColor(theme.ACCENT), 1.5))
                painter.setBrush(QColor("#FFFFFF"))
                radius = 4.8
            painter.drawEllipse(rotate, radius, radius)
            if hot:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#FFFFFF"))
                painter.drawEllipse(rotate, 1.7, 1.7)
            painter.restore()
            return
        arrow = self._selected_arrow_item()
        if arrow is not None:
            for endpoint, point in self._arrow_anchor_points_view(arrow).items():
                key = f"anchor:{endpoint}"
                hot = key in (self._hover_handle, self._active_handle)
                radius = 5.6 if hot else 4.4
                painter.setPen(QPen(QColor(theme.ACCENT), 1.8))
                painter.setBrush(
                    QColor(0, 113, 227, 55) if hot else QColor(255, 255, 255, 210)
                )
                painter.drawEllipse(point, radius, radius)
            for idx, point in enumerate(self._arrow_waypoint_points_view(arrow)):
                key = f"wp:{idx}"
                hot = key in (self._hover_handle, self._active_handle)
                r = 6.2 if hot else 4.8
                diamond = QPolygonF([
                    QPointF(point.x(), point.y() - r),
                    QPointF(point.x() + r, point.y()),
                    QPointF(point.x(), point.y() + r),
                    QPointF(point.x() - r, point.y()),
                ])
                painter.setPen(QPen(QColor("#FFFFFF" if hot else theme.ACCENT), 1.6))
                painter.setBrush(QColor(theme.ACCENT) if hot else QColor("#FFFFFF"))
                painter.drawPolygon(diamond)
            for hkey, point in self._callout_handles_view(arrow).items():
                key = f"roi:{hkey}"
                hot = key in (self._hover_handle, self._active_handle)
                half = 5.8 if hot else 4.5
                painter.setPen(QPen(QColor("#FFFFFF" if hot else theme.ACCENT), 1.5))
                painter.setBrush(QColor(theme.ACCENT) if hot else QColor("#FFFFFF"))
                painter.drawRect(QRectF(point.x() - half, point.y() - half, half * 2, half * 2))
            painter.restore()
            return
        item = self._selected_panel_item()
        if item is None:
            painter.restore()
            return
        points = self._side_points_view(item)
        for side, point in points.items():
            key = f"conn:{side}"
            hot = key in (self._hover_handle, self._active_handle)
            if hot:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(0, 113, 227, 45))
                painter.drawEllipse(point, 10.5, 10.5)
            painter.setPen(QPen(QColor("#FFFFFF"), 2.2 if hot else 2.0))
            painter.setBrush(QColor(theme.ACCENT))
            radius = 6.6 if hot else 5.2
            painter.drawEllipse(point, radius, radius)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawEllipse(point, 1.7, 1.7)
        if self.manual_mode:
            for corner, point in self._corner_points_view(item).items():
                key = f"resize:{corner}"
                hot = key in (self._hover_handle, self._active_handle)
                half = 6.0 if hot else 4.5
                square = QRectF(point.x() - half, point.y() - half, half * 2, half * 2)
                if hot:
                    painter.setPen(QPen(QColor("#FFFFFF"), 1.8))
                    painter.setBrush(QColor(theme.ACCENT))
                else:
                    painter.setPen(QPen(QColor(theme.ACCENT), 1.4))
                    painter.setBrush(QColor("#FFFFFF"))
                painter.drawRect(square)
        painter.restore()

    def _draw_align_guides(self, painter: QPainter) -> None:
        if not self._align_guides and not self._spacing_guides:
            return
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        accent = QColor(theme.ACCENT)
        halo_color = QColor(255, 255, 255, 225)
        content = self.scene().content_rect() if self.scene() is not None else QRectF()

        def vp(x: float, y: float) -> QPointF:
            return QPointF(self.mapFromScene(QPointF(x, y)))

        halo_pen = QPen(halo_color, 4.0, Qt.SolidLine, Qt.RoundCap)
        accent_pen = QPen(accent, 1.5, Qt.SolidLine, Qt.RoundCap)
        for guide in self._align_guides:
            if guide.axis == "x":
                x = self.margin_mm + guide.pos
                if guide.lo is None:
                    y1, y2 = content.top(), content.bottom()
                else:
                    y1 = self.margin_mm + guide.lo
                    y2 = self.margin_mm + guide.hi
                p1, p2 = vp(x, y1), vp(x, y2)
                vertical = True
            else:
                y = self.margin_mm + guide.pos
                if guide.lo is None:
                    x1, x2 = content.left(), content.right()
                else:
                    x1 = self.margin_mm + guide.lo
                    x2 = self.margin_mm + guide.hi
                p1, p2 = vp(x1, y), vp(x2, y)
                vertical = False
            painter.setPen(halo_pen)
            painter.drawLine(p1, p2)
            painter.setPen(accent_pen)
            painter.drawLine(p1, p2)
            for point in (p1, p2):
                if vertical:
                    painter.drawLine(
                        QPointF(point.x() - 3.0, point.y()),
                        QPointF(point.x() + 3.0, point.y()),
                    )
                else:
                    painter.drawLine(
                        QPointF(point.x(), point.y() - 3.0),
                        QPointF(point.x(), point.y() + 3.0),
                    )

        if not self._spacing_guides:
            painter.restore()
            return
        painter.setFont(self._guide_font)
        metrics = painter.fontMetrics()
        for guide in self._spacing_guides:
            margin = self.margin_mm
            if guide.axis == "x":
                p1 = vp(margin + guide.start, margin + guide.pos)
                p2 = vp(margin + guide.end, margin + guide.pos)
                vertical = False
            else:
                p1 = vp(margin + guide.pos, margin + guide.start)
                p2 = vp(margin + guide.pos, margin + guide.end)
                vertical = True
            painter.setPen(halo_pen)
            painter.drawLine(p1, p2)
            painter.setPen(accent_pen)
            painter.drawLine(p1, p2)
            for point, direction in ((p1, -1.0), (p2, 1.0)):
                if vertical:
                    painter.drawLine(
                        QPointF(point.x() - 4.0, point.y()),
                        QPointF(point.x() + 4.0, point.y()),
                    )
                    painter.drawLine(
                        point,
                        QPointF(point.x() - 2.5, point.y() + direction * 4.0),
                    )
                    painter.drawLine(
                        point,
                        QPointF(point.x() + 2.5, point.y() + direction * 4.0),
                    )
                else:
                    painter.drawLine(
                        QPointF(point.x(), point.y() - 4.0),
                        QPointF(point.x(), point.y() + 4.0),
                    )
                    painter.drawLine(
                        point,
                        QPointF(point.x() + direction * 4.0, point.y() - 2.5),
                    )
                    painter.drawLine(
                        point,
                        QPointF(point.x() + direction * 4.0, point.y() + 2.5),
                    )
            text = guide.text
            tw = metrics.horizontalAdvance(text)
            th = metrics.height()
            if vertical:
                cx = max(p1.x(), p2.x()) + tw / 2.0 + 12.0
                cy = (p1.y() + p2.y()) / 2.0
            else:
                cx = (p1.x() + p2.x()) / 2.0
                cy = min(p1.y(), p2.y()) - th / 2.0 - 10.0
            cx = max(tw / 2.0 + 8.0, min(self.viewport().width() - tw / 2.0 - 8.0, cx))
            cy = max(th / 2.0 + 8.0, min(self.viewport().height() - th / 2.0 - 8.0, cy))
            pill = QRectF(cx - tw / 2.0 - 5.0, cy - th / 2.0 - 2.0, tw + 10.0, th + 4.0)
            painter.setPen(QPen(QColor(0, 113, 227, 95), 1.0))
            painter.setBrush(QColor(255, 255, 255, 238))
            painter.drawRoundedRect(pill, 5.0, 5.0)
            painter.setPen(accent)
            painter.drawText(pill, Qt.AlignCenter, text)
        painter.restore()

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        painter.fillRect(rect, QColor(theme.BG_CANVAS))
        paper = self.sceneRect()
        if paper.isEmpty():
            return
        painter.setRenderHint(QPainter.Antialiasing, True)
        # soft paper shadow
        for i, alpha in ((3.0, 10), (1.8, 14)):
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(paper.adjusted(-i, i, i, i), 3, 3)
        painter.setPen(QPen(QColor("#E2E2E6"), 0.3))
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawRoundedRect(paper, 3, 3)
