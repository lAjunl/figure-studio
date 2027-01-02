"""Non-destructive crop editor for one panel image."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from . import theme
from .widgets import make_button

MIN_FRACTION = 0.015


def _clamp_crop(crop: list[float]) -> list[float]:
    x, y, w, h = (float(v) for v in crop)
    w = max(MIN_FRACTION, min(1.0, w))
    h = max(MIN_FRACTION, min(1.0, h))
    x = max(0.0, min(1.0 - w, x))
    y = max(0.0, min(1.0 - h, y))
    return [x, y, w, h]


class CropView(QWidget):
    changed = Signal()

    def __init__(self, image: QImage, crop: list[float] | None, parent=None):
        super().__init__(parent)
        self.image = image
        self.crop = _clamp_crop(crop) if crop else [0.0, 0.0, 1.0, 1.0]
        self.ratio = 0.0
        self._drag: dict | None = None
        self._hover_corner: str | None = None
        self.setMouseTracking(True)
        self.setMinimumSize(640, 420)

    # -- geometry ---------------------------------------------------------
    def _image_rect(self) -> QRectF:
        area = QRectF(self.rect()).adjusted(24, 20, -24, -20)
        if self.image.isNull() or area.width() <= 0 or area.height() <= 0:
            return QRectF()
        aspect = self.image.width() / max(1, self.image.height())
        if area.width() / area.height() > aspect:
            height = area.height()
            width = height * aspect
        else:
            width = area.width()
            height = width / aspect
        return QRectF(
            area.center().x() - width / 2, area.center().y() - height / 2,
            width, height,
        )

    def _crop_rect(self) -> QRectF:
        image_rect = self._image_rect()
        x, y, w, h = self.crop
        return QRectF(
            image_rect.x() + x * image_rect.width(),
            image_rect.y() + y * image_rect.height(),
            w * image_rect.width(), h * image_rect.height(),
        )

    def _corner_points(self) -> dict[str, QPointF]:
        r = self._crop_rect()
        return {
            "tl": QPointF(r.left(), r.top()),
            "tr": QPointF(r.right(), r.top()),
            "bl": QPointF(r.left(), r.bottom()),
            "br": QPointF(r.right(), r.bottom()),
            "t": QPointF(r.center().x(), r.top()),
            "b": QPointF(r.center().x(), r.bottom()),
            "l": QPointF(r.left(), r.center().y()),
            "r": QPointF(r.right(), r.center().y()),
        }

    def _corner_at(self, pos: QPointF) -> str | None:
        # Check corners first so tiny crop boxes still prioritize corner grabs.
        pts = self._corner_points()
        for key in ("tl", "tr", "bl", "br", "t", "b", "l", "r"):
            point = pts[key]
            if (point.x() - pos.x()) ** 2 + (point.y() - pos.y()) ** 2 <= 13 ** 2:
                return key
        return None

    # -- state ------------------------------------------------------------
    def set_crop(self, crop: list[float]) -> None:
        self.crop = _clamp_crop(crop)
        self.changed.emit()
        self.update()

    def set_ratio(self, ratio: float) -> None:
        self.ratio = max(0.0, ratio)
        if self.ratio > 0:
            x, y, w, h = self.crop
            cx, cy = x + w / 2, y + h / 2
            image_ratio = self.image.width() / max(1, self.image.height())
            target = self.ratio / image_ratio
            if w / h > target:
                w = h * target
            else:
                h = w / target
            x = max(0.0, min(1.0 - w, cx - w / 2))
            y = max(0.0, min(1.0 - h, cy - h / 2))
            self.crop = _clamp_crop([x, y, w, h])
            self.changed.emit()
            self.update()

    def crop_value(self) -> list[float] | None:
        x, y, w, h = self.crop
        if x < 0.002 and y < 0.002 and w > 0.998 and h > 0.998:
            return None
        return [round(x, 6), round(y, 6), round(w, 6), round(h, 6)]

    def crop_pixels(self) -> tuple[int, int]:
        return (
            max(1, round(self.crop[2] * self.image.width())),
            max(1, round(self.crop[3] * self.image.height())),
        )

    def auto_trim(self) -> None:
        img = self.image
        if img.isNull():
            return
        scaled = img.scaled(
            512, 512, Qt.KeepAspectRatio, Qt.SmoothTransformation
        ).convertToFormat(QImage.Format_RGB32)
        w, h = scaled.width(), scaled.height()
        stride = scaled.bytesPerLine()
        data = bytes(scaled.constBits())
        min_x, min_y, max_x, max_y = w, h, -1, -1
        for y in range(h):
            row = data[y * stride:y * stride + w * 4]
            for x in range(w):
                i = x * 4
                b, g, r = row[i], row[i + 1], row[i + 2]
                if min(r, g, b) < 247:
                    if x < min_x:
                        min_x = x
                    if x > max_x:
                        max_x = x
                    if y < min_y:
                        min_y = y
                    if y > max_y:
                        max_y = y
        if max_x < min_x or max_y < min_y:
            return
        margin_x = max(1, round(w * 0.008))
        margin_y = max(1, round(h * 0.008))
        x0 = max(0, min_x - margin_x)
        y0 = max(0, min_y - margin_y)
        x1 = min(w, max_x + 1 + margin_x)
        y1 = min(h, max_y + 1 + margin_y)
        self.set_crop([x0 / w, y0 / h, (x1 - x0) / w, (y1 - y0) / h])

    # -- painting ---------------------------------------------------------
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#1B1B1D"))
        image_rect = self._image_rect()
        if image_rect.isEmpty() or self.image.isNull():
            return
        painter.fillRect(image_rect, QColor("#FFFFFF"))
        painter.drawImage(image_rect, self.image)

        crop = self._crop_rect()
        shade = QColor(0, 0, 0, 135)
        painter.setPen(Qt.NoPen)
        painter.setBrush(shade)
        for rect in (
            QRectF(image_rect.left(), image_rect.top(), image_rect.width(), crop.top() - image_rect.top()),
            QRectF(image_rect.left(), crop.bottom(), image_rect.width(), image_rect.bottom() - crop.bottom()),
            QRectF(image_rect.left(), crop.top(), crop.left() - image_rect.left(), crop.height()),
            QRectF(crop.right(), crop.top(), image_rect.right() - crop.right(), crop.height()),
        ):
            if rect.width() > 0 and rect.height() > 0:
                painter.drawRect(rect)

        pen = QPen(QColor("#FFFFFF"), 1.6)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(crop)

        grid_pen = QPen(QColor(255, 255, 255, 90), 1)
        grid_pen.setStyle(Qt.DashLine)
        painter.setPen(grid_pen)
        for i in (1, 2):
            x = crop.left() + crop.width() * i / 3
            y = crop.top() + crop.height() * i / 3
            painter.drawLine(QPointF(x, crop.top()), QPointF(x, crop.bottom()))
            painter.drawLine(QPointF(crop.left(), y), QPointF(crop.right(), y))

        for corner, point in self._corner_points().items():
            hot = corner == self._hover_corner
            painter.setPen(QPen(QColor(theme.ACCENT), 1.6))
            painter.setBrush(QColor(theme.ACCENT) if hot else QColor("#FFFFFF"))
            if corner in ("t", "b"):
                hw, hh = (9.0, 3.5) if hot else (8.0, 3.0)
                painter.drawRoundedRect(QRectF(point.x() - hw, point.y() - hh, hw * 2, hh * 2), 2.5, 2.5)
            elif corner in ("l", "r"):
                hw, hh = (3.5, 9.0) if hot else (3.0, 8.0)
                painter.drawRoundedRect(QRectF(point.x() - hw, point.y() - hh, hw * 2, hh * 2), 2.5, 2.5)
            else:
                half = 6.0 if hot else 5.0
                box = QRectF(point.x() - half, point.y() - half, half * 2, half * 2)
                painter.drawRect(box)

    # -- mouse ------------------------------------------------------------
    def _image_pos(self, pos: QPointF) -> QPointF:
        image_rect = self._image_rect()
        if image_rect.isEmpty():
            return QPointF()
        return QPointF(
            (pos.x() - image_rect.x()) / image_rect.width(),
            (pos.y() - image_rect.y()) / image_rect.height(),
        )

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.LeftButton:
            return
        point = event.position()
        corner = self._corner_at(point)
        if corner is not None:
            self._drag = {"kind": "resize", "corner": corner, "crop": list(self.crop)}
        elif self._crop_rect().contains(point):
            self._drag = {"kind": "move", "start": self._image_pos(point),
                          "crop": list(self.crop)}
        else:
            return
        self.update()

    def mouseMoveEvent(self, event) -> None:
        point = event.position()
        if self._drag is None:
            corner = self._corner_at(point)
            self._hover_corner = corner
            if corner in ("tl", "br"):
                self.setCursor(Qt.SizeFDiagCursor)
            elif corner in ("tr", "bl"):
                self.setCursor(Qt.SizeBDiagCursor)
            elif corner in ("t", "b"):
                self.setCursor(Qt.SizeVerCursor)
            elif corner in ("l", "r"):
                self.setCursor(Qt.SizeHorCursor)
            elif self._crop_rect().contains(point):
                self.setCursor(Qt.OpenHandCursor)
            else:
                self.unsetCursor()
            self.update()
            return

        self.setCursor(Qt.ClosedHandCursor)
        pos = self._image_pos(point)
        pos.setX(max(0.0, min(1.0, pos.x())))
        pos.setY(max(0.0, min(1.0, pos.y())))
        crop = self._drag["crop"]
        if self._drag["kind"] == "move":
            start = self._drag["start"]
            w, h = crop[2], crop[3]
            x = max(0.0, min(1.0 - w, crop[0] + pos.x() - start.x()))
            y = max(0.0, min(1.0 - h, crop[1] + pos.y() - start.y()))
            self.crop = [x, y, w, h]
        else:
            self.crop = self._resized_crop(crop, self._drag["corner"], pos)
        self.changed.emit()
        self.update()

    def _resized_crop(
        self, crop: list[float], corner: str, pos: QPointF
    ) -> list[float]:
        x, y, w, h = crop
        if corner in ("t", "b", "l", "r"):
            if corner == "t":
                bottom = y + h
                ny = max(0.0, min(bottom - MIN_FRACTION, pos.y()))
                nh = bottom - ny
                nx, nw = x, w
            elif corner == "b":
                nh = max(MIN_FRACTION, min(1.0 - y, pos.y() - y))
                nx, ny, nw = x, y, w
            elif corner == "l":
                right = x + w
                nx = max(0.0, min(right - MIN_FRACTION, pos.x()))
                nw = right - nx
                ny, nh = y, h
            else:  # "r"
                nw = max(MIN_FRACTION, min(1.0 - x, pos.x() - x))
                nx, ny, nh = x, y, h
            if self.ratio > 0:
                image_ratio = self.image.width() / max(1, self.image.height())
                target = self.ratio / image_ratio
                if corner in ("t", "b"):
                    cx = nx + nw / 2.0
                    nw = min(1.0, nh * target)
                    nh = nw / max(1e-6, target)
                    if corner == "t":
                        ny = (y + h) - nh
                    nx = max(0.0, min(1.0 - nw, cx - nw / 2.0))
                else:
                    cy = ny + nh / 2.0
                    nh = min(1.0, nw / max(1e-6, target))
                    nw = nh * target
                    if corner == "l":
                        nx = (x + w) - nw
                    ny = max(0.0, min(1.0 - nh, cy - nh / 2.0))
            return _clamp_crop([nx, ny, nw, nh])

        anchor_x = x + w if corner in ("tl", "bl") else x
        anchor_y = y + h if corner in ("tl", "tr") else y
        new_w = abs(pos.x() - anchor_x)
        new_h = abs(pos.y() - anchor_y)

        if self.ratio > 0:
            image_ratio = self.image.width() / max(1, self.image.height())
            target = self.ratio / image_ratio  # normalized w/h
            if abs(new_w) >= abs(new_h) * target:
                new_h = new_w / target
            else:
                new_w = new_h * target

        new_w = max(MIN_FRACTION, new_w)
        new_h = max(MIN_FRACTION, new_h)

        # Fit within image bounds from the fixed anchor.
        if corner in ("tl", "bl"):
            new_w = min(new_w, anchor_x)
            x = anchor_x - new_w
        else:
            new_w = min(new_w, 1.0 - anchor_x)
            x = anchor_x
        if corner in ("tl", "tr"):
            new_h = min(new_h, anchor_y)
            y = anchor_y - new_h
        else:
            new_h = min(new_h, 1.0 - anchor_y)
            y = anchor_y

        if self.ratio > 0:
            image_ratio = self.image.width() / max(1, self.image.height())
            target = self.ratio / image_ratio
            # Re-apply ratio after the boundary clamp.
            if new_w / max(1e-6, new_h) > target:
                new_w = new_h * target
                x = anchor_x - new_w if corner in ("tl", "bl") else anchor_x
            else:
                new_h = new_w / target
                y = anchor_y - new_h if corner in ("tl", "tr") else anchor_y

        return _clamp_crop([x, y, new_w, new_h])

    def mouseReleaseEvent(self, event) -> None:
        self._drag = None
        self.unsetCursor()
        self.update()

    def leaveEvent(self, event) -> None:
        self._hover_corner = None
        self.unsetCursor()
        self.update()
        super().leaveEvent(event)


class CropDialog(QDialog):
    def __init__(self, image: QImage, crop: list[float] | None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("裁剪图片")
        avail_w, avail_h = theme.available_size(self)
        min_w = min(760, max(560, avail_w - 60))
        min_h = min(560, max(420, avail_h - 100))
        self.setMinimumSize(min_w, min_h)
        self.resize(
            max(min_w, min(980, avail_w - 80)),
            max(min_h, min(720, avail_h - 100)),
        )
        self._result: list[float] | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("裁剪")
        title.setObjectName("AppTitle")
        header.addWidget(title)
        hint = QLabel("拖动裁剪框或四角；原图不会被修改")
        hint.setObjectName("Hint")
        header.addWidget(hint)
        header.addStretch(1)
        self.ratio_combo = QComboBox()
        self.ratio_combo.addItem("自由比例", 0.0)
        self.ratio_combo.addItem("原始比例", image.width() / max(1, image.height()))
        self.ratio_combo.addItem("1 : 1", 1.0)
        self.ratio_combo.addItem("4 : 3", 4 / 3)
        self.ratio_combo.addItem("16 : 9", 16 / 9)
        header.addWidget(QLabel("比例"))
        header.addWidget(self.ratio_combo)
        root.addLayout(header)

        self.view = CropView(image, crop, self)
        root.addWidget(self.view, 1)

        info_row = QHBoxLayout()
        self.info = QLabel("")
        self.info.setObjectName("Hint")
        info_row.addWidget(self.info)
        info_row.addStretch(1)
        root.addLayout(info_row)

        buttons = QHBoxLayout()
        reset = make_button("重置原图", ghost=True)
        auto = make_button("自动裁白边", ghost=True)
        cancel = make_button("取消")
        apply_btn = make_button("应用裁剪", primary=True)
        buttons.addWidget(reset)
        buttons.addWidget(auto)
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(apply_btn)
        root.addLayout(buttons)

        reset.clicked.connect(lambda: self.view.set_crop([0, 0, 1, 1]))
        auto.clicked.connect(self.view.auto_trim)
        cancel.clicked.connect(self.reject)
        apply_btn.clicked.connect(self._apply)
        self.ratio_combo.currentIndexChanged.connect(
            lambda: self.view.set_ratio(float(self.ratio_combo.currentData() or 0.0))
        )
        self.view.changed.connect(self._update_info)
        self._update_info()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._update_info()

    def _update_info(self) -> None:
        w, h = self.view.crop_pixels()
        ratio = f"{w / h:.2f} : 1"
        self.info.setText(
            f"裁剪 {w} × {h} px · {ratio}　原图 "
            f"{self.view.image.width()} × {self.view.image.height()} px"
        )

    def _apply(self) -> None:
        self._result = self.view.crop_value()
        self.accept()

    def crop(self) -> list[float] | None:
        return self._result
