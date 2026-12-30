"""Hover feedback for connector dots and resize handles."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(str(ROOT))

from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QFont, QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import theme  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from smoke_test import make_samples  # noqa: E402


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    theme.ui_font_family()
    font = QFont(theme.ui_font_family())
    font.setPointSizeF(10)
    app.setFont(font)
    app.setStyleSheet(theme.stylesheet())

    win = MainWindow()
    win.resize(1440, 920)
    win.show()
    app.processEvents()
    win._add_paths(make_samples()[:2])
    app.processEvents()
    for panel, caption in zip(win.project.panels, ["One.", "Two."]):
        panel.caption = caption
    win._refresh_list()
    win._refresh_gate()
    win.auto_compose()
    app.processEvents()
    win.inspector.mode_control.setCurrentIndex(4, emit=True)
    app.processEvents()

    win._select_scene_panel(win.project.panels[0].id)
    app.processEvents()
    item = win.scene.panel_items[win.project.panels[0].id]

    def move(point) -> None:
        local = QPointF(point)
        event = QMouseEvent(
            QEvent.MouseMove, local, local, Qt.NoButton, Qt.NoButton, Qt.NoModifier
        )
        QApplication.sendEvent(win.view.viewport(), event)
        app.processEvents()

    dot = win.view._side_points_view(item)["right"].toPoint()
    move(dot)
    assert win.view._hover_handle == "conn:right", win.view._hover_handle
    assert win.view.viewport().cursor().shape() == Qt.PointingHandCursor
    win.grab().save(str(ROOT / "scratch" / "hover_dot.png"))

    corner = win.view._corner_points_view(item)["br"].toPoint()
    move(corner)
    assert win.view._hover_handle == "resize:br", win.view._hover_handle
    assert win.view.viewport().cursor().shape() == Qt.SizeFDiagCursor
    win.grab().save(str(ROOT / "scratch" / "hover_corner.png"))

    center = win.view.mapFromScene(item.mapRectToScene(item.rect).center())
    move(center)
    assert win.view._hover_handle is None
    assert win.view.viewport().cursor().shape() == Qt.OpenHandCursor

    move(center + type(center)(70, 70))
    assert win.view._hover_handle is None

    print("hover test ok")
    win._dirty = False
    win.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
