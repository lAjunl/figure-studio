"""Arrow routing, anchor handles and crossing hops."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(str(ROOT))

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QFont, QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import project_io, theme  # noqa: E402
from app.arrow_router import (  # noqa: E402
    _segment_hits_rect, inflate, nearest_anchor, route_arrow, side_point,
)
from app.main_window import MainWindow  # noqa: E402
from app.models import ArrowSettings  # noqa: E402
from smoke_test import make_samples  # noqa: E402


def check_clear(points, obstacles):
    for a, b in zip(points, points[1:]):
        assert not any(_segment_hits_rect(a, b, rect) for rect in obstacles), (a, b)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    font = QFont(theme.ui_font_family())
    font.setPointSizeF(10)
    app.setFont(font)
    app.setStyleSheet(theme.stylesheet())

    # Port math.
    rect = QRectF(0, 0, 40, 30)
    assert side_point(rect, "right", 0.5) == QPointF(40, 15)
    assert side_point(rect, "bottom", 0.0) == QPointF(0, 30)
    side, t = nearest_anchor(rect, QPointF(39, 3))
    assert side == "right" and 0.05 < t < 0.15, (side, t)

    # A blocking panel forces straight/curve/elbow around it.
    source = QRectF(0, 0, 30, 24)
    target = QRectF(90, 70, 30, 24)
    blocker = inflate(QRectF(42, 28, 30, 28), 2)
    for style in ("straight", "curve", "elbow"):
        route = route_arrow(
            source, target, "auto", 0.5, "auto", 0.5,
            [blocker], style=style,
        )
        check_clear(route.points, [blocker])
        assert route.routed, style

    win = MainWindow()
    win.resize(1440, 920)
    win.show()
    app.processEvents()
    win._add_paths(make_samples()[:4])
    app.processEvents()
    rects = [
        [105, 0, 70, 45],
        [0, 45, 80, 50],
        [20, 115, 155, 45],
        [0, 0, 45, 35],
    ]
    for panel, manual in zip(win.project.panels, rects):
        panel.manual_rect = manual
    win.project.layout.mode = "manual"
    win.composed = True
    win.project.composed = True
    win._apply_layout(fit=True)
    app.processEvents()

    for a, b, style in ((0, 2, "curve"), (1, 2, "elbow"), (3, 2, "straight")):
        win.project.arrows.append(
            ArrowSettings(
                from_panel=win.project.panels[a].id,
                to_panel=win.project.panels[b].id,
                style=style,
            )
        )
    win._resync()
    app.processEvents()

    panel_rects = {
        panel.id: win.scene.panel_items[panel.id].mapRectToScene(
            win.scene.panel_items[panel.id].visual_rect()
        )
        for panel in win.project.panels
    }
    for item in win.scene.arrow_items:
        assert item.zValue() < win.scene.panel_items[item.from_item.panel.id].zValue()
        for a, b in zip(item._base_points, item._base_points[1:]):
            for panel_id, panel_rect in panel_rects.items():
                if panel_id in (item.from_item.panel.id, item.to_item.panel.id):
                    continue
                assert not _segment_hits_rect(a, b, panel_rect), (item.settings.id, panel_id)
    win.grab().save(str(ROOT / "scratch" / "arrow_routing.png"))

    # Anchor handle drag updates the stored side/position and pushes undo.
    arrow = win.project.arrows[0]
    win._select_scene_arrow(arrow.id)
    app.processEvents()
    item = win._arrow_item(arrow.id)
    start = win.view._arrow_anchor_points_view(item)["from"].toPoint()
    end = QPoint(start.x(), start.y() + 20)
    before = (arrow.from_side, arrow.from_t)
    QTest.mousePress(win.view.viewport(), Qt.LeftButton, Qt.NoModifier, start)
    app.processEvents()
    local_end = QPointF(end)
    event = QMouseEvent(
        QEvent.MouseMove, local_end, local_end, Qt.NoButton, Qt.LeftButton, Qt.NoModifier
    )
    QApplication.sendEvent(win.view.viewport(), event)
    app.processEvents()
    QTest.mouseRelease(win.view.viewport(), Qt.LeftButton, Qt.NoModifier, end)
    app.processEvents()
    assert (arrow.from_side, arrow.from_t) != before, (arrow.from_side, arrow.from_t)
    assert arrow.from_side in ("left", "right", "top", "bottom")
    assert win._undo_stack, "anchor edit should be undoable"
    win.grab().save(str(ROOT / "scratch" / "arrow_anchor.png"))

    # Save/load keeps the new port and routing settings.
    path = ROOT / "scratch" / "arrow_routing_test.figureproj"
    assert win._write_project(path)
    loaded = project_io.load_project(path)
    saved = loaded.arrows[0]
    assert saved.from_side == arrow.from_side
    assert abs(saved.from_t - arrow.from_t) < 1e-6
    assert saved.avoid_obstacles and saved.line_hop

    # Crossing lines get a bridge on the later arrow.
    win._dirty = False
    win.close()

    cross = MainWindow()
    cross.resize(1200, 800)
    cross.show()
    app.processEvents()
    cross._add_paths(make_samples()[:4])
    app.processEvents()
    corners = [[0, 0, 50, 35], [110, 0, 50, 35], [0, 95, 50, 35], [110, 95, 50, 35]]
    for panel, manual in zip(cross.project.panels, corners):
        panel.manual_rect = manual
    cross.project.layout.mode = "manual"
    cross.composed = True
    cross.project.composed = True
    cross._apply_layout(fit=True)
    app.processEvents()
    for a, b in ((0, 3), (1, 2)):
        cross.project.arrows.append(
            ArrowSettings(
                from_panel=cross.project.panels[a].id,
                to_panel=cross.project.panels[b].id,
                avoid_obstacles=False,
            )
        )
    cross._resync()
    app.processEvents()
    assert len(cross.scene.arrow_items) == 2
    assert any(item._hop_points for item in cross.scene.arrow_items), "crossing should hop"
    cross.grab().save(str(ROOT / "scratch" / "arrow_hop.png"))
    cross._dirty = False
    cross.close()

    print("arrow routing ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
