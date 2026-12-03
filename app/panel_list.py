"""Left-hand panel list with thumbnails, caption status and drag reordering."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QListWidget, QListWidgetItem, QMenu, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
)

from . import theme
from .models import Panel

ROLE_ID = Qt.UserRole
ROLE_MARKER = Qt.UserRole + 1
ROLE_STATUS = Qt.UserRole + 2
ROLE_DIMS = Qt.UserRole + 3
ROLE_THUMB = Qt.UserRole + 4
TRASH_SIZE = 18.0


def trash_rect_for(row_rect: QRectF) -> QRectF:
    inner = row_rect.adjusted(2, 2, -2, -2)
    return QRectF(inner.right() - 8 - TRASH_SIZE, inner.bottom() - 8 - TRASH_SIZE,
                  TRASH_SIZE, TRASH_SIZE)


def make_thumbnail(image: QImage, size: int = 52) -> QPixmap:
    if image.isNull():
        pix = QPixmap(size, size)
        pix.fill(QColor("#F0F0F2"))
        return pix
    scaled = image.scaled(
        size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
    )
    x = max(0, (scaled.width() - size) // 2)
    y = max(0, (scaled.height() - size) // 2)
    return QPixmap.fromImage(scaled.copy(x, y, size, size))


class PanelDelegate(QStyledItemDelegate):
    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:
        return QSize(240, 76)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)

        rect = QRectF(option.rect).adjusted(2, 2, -2, -2)
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)

        if selected:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#E8F1FC"))
            painter.drawRoundedRect(rect, 9, 9)
        elif hover:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#F7F7F9"))
            painter.drawRoundedRect(rect, 9, 9)

        thumb_rect = QRectF(rect.x() + 8, rect.y() + 10, 54, 54)
        path = QPainterPath()
        path.addRoundedRect(thumb_rect, 7, 7)
        painter.save()
        painter.setClipPath(path)
        pix: QPixmap = index.data(ROLE_THUMB)
        if pix is not None and not pix.isNull():
            painter.drawPixmap(thumb_rect.toRect(), pix)
        else:
            painter.fillRect(thumb_rect, QColor("#F0F0F2"))
        painter.restore()
        painter.setPen(QPen(QColor(0, 0, 0, 22), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(thumb_rect, 7, 7)

        text_x = thumb_rect.right() + 12
        marker = str(index.data(ROLE_MARKER) or "")
        badge_w = 0.0
        badge_font = QFont("Times New Roman")
        badge_font.setPointSizeF(9.0)
        badge_font.setBold(True)
        badge_fm = QFontMetrics(badge_font)
        if marker:
            badge_w = max(26.0, badge_fm.horizontalAdvance(marker) + 12.0)
        text_w = rect.right() - text_x - 12 - (badge_w + 8 if marker else 0)

        name_font = QFont(theme.ui_font_family())
        name_font.setPointSizeF(9.4)
        name_font.setWeight(QFont.DemiBold)
        painter.setFont(name_font)
        painter.setPen(QColor(theme.TEXT))
        metrics = QFontMetrics(name_font)
        name = metrics.elidedText(str(index.data(Qt.DisplayRole) or ""), Qt.ElideMiddle, int(text_w))
        painter.drawText(QRectF(text_x, rect.y() + 11, text_w, 18), Qt.AlignLeft | Qt.AlignVCenter, name)

        has_caption = bool(index.data(ROLE_STATUS))
        dot_color = QColor(theme.GREEN if has_caption else theme.TEXT_3)
        painter.setPen(Qt.NoPen)
        painter.setBrush(dot_color)
        painter.drawEllipse(QRectF(text_x, rect.y() + 38, 6, 6))

        status_font = QFont(theme.ui_font_family())
        status_font.setPointSizeF(8.3)
        painter.setFont(status_font)
        painter.setPen(QColor(theme.TEXT_2))
        status = "已填图注" if has_caption else "未填图注（可选）"
        painter.drawText(QRectF(text_x + 11, rect.y() + 32, text_w - 11, 16), Qt.AlignLeft | Qt.AlignVCenter, status)

        dims = str(index.data(ROLE_DIMS) or "")
        if dims:
            painter.setFont(status_font)
            painter.setPen(QColor(theme.TEXT_3))
            painter.drawText(QRectF(text_x, rect.y() + 49, text_w, 15), Qt.AlignLeft | Qt.AlignVCenter, dims)

        if marker:
            painter.setFont(badge_font)
            badge = QRectF(rect.right() - badge_w - 8, rect.y() + 9, badge_w, 20)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#F1F1F4"))
            painter.drawRoundedRect(badge, 6, 6)
            painter.setPen(QColor(theme.TEXT_2))
            painter.drawText(badge, Qt.AlignCenter, marker)

        if selected or hover:
            trash = trash_rect_for(QRectF(option.rect))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#FFF0EF"))
            painter.drawRoundedRect(trash, 5, 5)
            icon = theme.icon("trash").pixmap(QSize(14, 14))
            target = QRectF(
                trash.center().x() - 7, trash.center().y() - 7, 14, 14
            )
            painter.drawPixmap(target.toRect(), icon)

        painter.restore()


class PanelList(QListWidget):
    orderChanged = Signal(list)
    panelSelected = Signal(str)
    deleteRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setItemDelegate(PanelDelegate(self))
        self.setDragDropMode(QListWidget.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(False)
        self.setSelectionMode(QListWidget.SingleSelection)
        self.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.setSpacing(1)
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.model().rowsMoved.connect(self._on_rows_moved)
        self.itemSelectionChanged.connect(self._on_selection)

    def refresh(self, panels: list[Panel], thumbs: dict[str, QPixmap], markers: list[str], selected_id: str | None = None) -> None:
        self.blockSignals(True)
        self.clear()
        for panel, marker in zip(panels, markers):
            item = QListWidgetItem(Path(panel.path).name)
            item.setData(ROLE_ID, panel.id)
            item.setData(ROLE_MARKER, marker)
            item.setData(ROLE_STATUS, panel.has_caption)
            dims = f"{panel.width_px} × {panel.height_px} px" if panel.width_px else ""
            item.setData(ROLE_DIMS, dims)
            item.setData(ROLE_THUMB, thumbs.get(panel.id))
            item.setSizeHint(QSize(240, 76))
            item.setFlags(item.flags() | Qt.ItemIsDragEnabled)
            self.addItem(item)
        self.blockSignals(False)
        if selected_id:
            self.select_panel(selected_id)

    def update_status(self, panel_id: str, has_caption: bool) -> None:
        for i in range(self.count()):
            item = self.item(i)
            if item.data(ROLE_ID) == panel_id:
                item.setData(ROLE_STATUS, has_caption)
                self.viewport().update()
                break

    def update_markers(self, markers: list[str]) -> None:
        for i in range(min(self.count(), len(markers))):
            self.item(i).setData(ROLE_MARKER, markers[i])
        self.viewport().update()

    def select_panel(self, panel_id: str) -> None:
        for i in range(self.count()):
            item = self.item(i)
            if item.data(ROLE_ID) == panel_id:
                self.setCurrentItem(item)
                self.scrollToItem(item)
                break

    def ids(self) -> list[str]:
        return [self.item(i).data(ROLE_ID) for i in range(self.count())]

    def _on_rows_moved(self, *_args) -> None:
        self.orderChanged.emit(self.ids())

    def _on_selection(self) -> None:
        items = self.selectedItems()
        if items:
            self.panelSelected.emit(items[0].data(ROLE_ID))

    def _trash_hit(self, item: QListWidgetItem, point) -> bool:
        row = QRectF(self.visualItemRect(item))
        return trash_rect_for(row).contains(QPointF(point))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            item = self.itemAt(event.position().toPoint())
            if item is not None and self._trash_hit(item, event.position()):
                self.deleteRequested.emit(item.data(ROLE_ID))
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        item = self.itemAt(event.position().toPoint())
        if item is not None and self._trash_hit(item, event.position()):
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(event)

    def contextMenuEvent(self, event) -> None:
        item = self.itemAt(event.pos())
        if item is None:
            return
        menu = QMenu(self)
        action = menu.addAction("移除图片")
        action.triggered.connect(
            lambda: self.deleteRequested.emit(item.data(ROLE_ID))
        )
        menu.exec(event.globalPos())
