"""Smart alignment guides for manual panel placement."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.chdir(str(ROOT))

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import exporter, project_io, theme  # noqa: E402
from app.canvas import PX_PER_MM_96  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from smoke_test import make_samples  # noqa: E402


def near(a: float, b: float, eps: float = 0.02) -> bool:
    return abs(a - b) <= eps


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    font = QFont(theme.ui_font_family())
    font.setPointSizeF(10)
    app.setFont(font)
    app.setStyleSheet(theme.stylesheet())

    win = MainWindow()
    win.resize(1440, 920)
    win.show()
    app.processEvents()
    win._add_paths(make_samples()[:3])
    app.processEvents()
    win.auto_compose()
    app.processEvents()
    win.inspector.mode_control.setCurrentIndex(4, emit=True)
    app.processEvents()

    ps = win.project.panels
    ps[0].manual_rect = [0.0, 30.0, 20.0, 15.0]
    ps[1].manual_rect = [50.8, 0.0, 20.0, 15.0]
    ps[2].manual_rect = [100.0, 0.0, 20.0, 15.0]
    win._apply_layout(fit=False)
    app.processEvents()
    view = win.view
    item = win.scene.panel_items[ps[0].id]

    # Fractional edge: 50.4 used to be rounded to 50 by the old 1 mm grid first.
    state = {"snap_x": None, "snap_y": None}
    x, y = view._snap_move(50.4, 30.0, 20.0, 15.0, item, state)
    assert near(x, 50.8), x
    assert near(y, 30.0), y
    assert any(g.axis == "x" and near(g.pos, 50.8) for g in view._align_guides)

    # Center alignment against a wider panel.
    ps[2].manual_rect = [100.0, 0.0, 40.0, 15.0]
    win._apply_layout(fit=False)
    app.processEvents()
    state = {"snap_x": None, "snap_y": None}
    x, y = view._snap_move(110.6, 30.0, 20.0, 15.0, item, state)
    assert near(x, 110.0), x
    center_guides = [
        g for g in view._align_guides if g.axis == "x" and near(g.pos, 120.0)
    ]
    assert center_guides and center_guides[0].kind == "center", view._align_guides

    # Equal spacing: A sits between B and C with two 4.6 mm gaps.
    ps[2].manual_rect = [100.0, 0.0, 20.0, 15.0]
    win._apply_layout(fit=False)
    app.processEvents()
    state = {"snap_x": None, "snap_y": None}
    x, y = view._snap_move(75.3, 0.0, 20.0, 15.0, item, state)
    assert near(x, 75.4), x
    assert len(view._spacing_guides) == 2, view._spacing_guides
    assert all(abs(s.end - s.start - 4.6) < 0.02 for s in view._spacing_guides)
    assert all(s.text == "4.6 mm" for s in view._spacing_guides)

    # Continue the existing gap to the left of B.
    state = {"snap_x": None, "snap_y": None}
    x, _ = view._snap_move(1.9, 0.0, 20.0, 15.0, item, state)
    assert near(x, 1.6), x
    assert len(view._spacing_guides) == 2

    # Canvas center (180 / 2 - 30 / 2 = 75).
    state = {"snap_x": None, "snap_y": None}
    x, _ = view._snap_move(75.4, 30.0, 30.0, 15.0, item, state)
    assert near(x, 75.0), x
    assert any(
        g.axis == "x" and near(g.pos, 90.0) and g.kind == "center"
        for g in view._align_guides
    ), view._align_guides

    # Canvas edges and top.
    state = {"snap_x": None, "snap_y": None}
    x, y = view._snap_move(0.4, 0.6, 20.0, 15.0, item, state)
    assert near(x, 0.0) and near(y, 0.0), (x, y)
    assert any(g.axis == "x" and near(g.pos, 0.0) for g in view._align_guides)

    # Alt bypasses snapping entirely.
    state = {"snap_x": None, "snap_y": None}
    x, y = view._snap_move(
        50.4, 30.0, 20.0, 15.0, item, state, allow_smart=False
    )
    assert near(x, 50.4) and near(y, 30.0), (x, y)
    assert not view._align_guides and not view._spacing_guides

    # Turning smart guides off falls back to the 1 mm grid.
    win.inspector.smart_guides.setChecked(False)
    app.processEvents()
    assert win.project.layout.smart_guides is False
    assert view.smart_guides is False
    state = {"snap_x": None, "snap_y": None}
    x, y = view._snap_move(50.4, 30.0, 20.0, 15.0, item, state)
    assert near(x, 50.0) and near(y, 30.0), (x, y)
    assert not view._align_guides
    win.inspector.smart_guides.setChecked(True)
    app.processEvents()
    assert view.smart_guides is True

    # Resize: moving the left edge snaps to A's right edge.
    ps[1].aspect_locked = False
    bitem = win.scene.panel_items[ps[1].id]
    state = {
        "snap_x": None, "snap_y": None,
        "start_edge_x": 50.8, "start_edge_y": 0.0,
    }
    x, y, w, h = view._snap_resize(20.4, 0.0, 50.4, 15.0, "tl", bitem, state)
    assert near(x, 20.0) and near(w, 50.8), (x, w)
    assert near(y, 0.0) and near(h, 15.0), (y, h)
    assert any(g.axis == "x" and near(g.pos, 20.0) for g in view._align_guides)
    assert not any(g.axis == "y" for g in view._align_guides)

    # Same resize through the real drag entry point.
    win._select_scene_panel(ps[1].id)
    app.processEvents()
    bitem = win.scene.panel_items[ps[1].id]
    start = QPointF(view.mapFromScene(QPointF(
        view.margin_mm + ps[1].manual_rect[0],
        view.margin_mm + ps[1].manual_rect[1],
    )))
    scale = PX_PER_MM_96 * view.zoom()
    end = QPointF(start.x() - 30.4 * scale, start.y())
    view._start_manual_resize(bitem, "tl", start)
    view._update_manual(end)
    assert any(g.axis == "x" and near(g.pos, 20.0) for g in view._align_guides)
    assert near(bitem.pos().x() - view.margin_mm, 20.0, 0.05)
    assert near(bitem.rect.width(), 50.8, 0.05)
    view._cancel_manual()
    app.processEvents()

    # Resize with aspect lock: keep the opposite corner fixed and the ratio.
    ps[1].aspect_locked = True
    ps[1].manual_rect = [50.8, 0.0, 20.0, 20.0 / ps[1].aspect]
    ps[2].manual_rect = [72.8, 0.0, 20.0, 15.0]
    win._apply_layout(fit=False)
    app.processEvents()
    bitem = win.scene.panel_items[ps[1].id]
    state = {
        "snap_x": None, "snap_y": None,
        "start_edge_x": 50.8 + 20.0,
        "start_edge_y": 20.0 / ps[1].aspect,
    }
    raw_w = 21.6
    raw_h = raw_w / ps[1].aspect
    x, y, w, h = view._snap_resize(
        50.8, 0.0, raw_w, raw_h, "br", bitem, state
    )
    assert near(x, 50.8) and near(y, 0.0), (x, y)
    assert near(x + w, 72.8), (x, w)
    assert near(w / h, ps[1].aspect, 0.01), (w, h)
    assert any(g.axis == "x" and near(g.pos, 72.8) for g in view._align_guides)

    # Guides are view-only and clear when the drag ends.
    ps[1].manual_rect = [50.8, 0.0, 20.0, 15.0]
    ps[2].manual_rect = [100.0, 0.0, 20.0, 15.0]
    win._apply_layout(fit=False)
    app.processEvents()
    item = win.scene.panel_items[ps[0].id]
    scene_count = len(win.scene.items())
    start_scene = QPointF(
        view.margin_mm + ps[0].manual_rect[0] + 5.0,
        view.margin_mm + ps[0].manual_rect[1] + 5.0,
    )
    start = QPointF(view.mapFromScene(start_scene))
    scale = PX_PER_MM_96 * view.zoom()
    end = QPointF(
        start.x() + (75.3 - ps[0].manual_rect[0]) * scale,
        start.y() + (0.0 - ps[0].manual_rect[1]) * scale,
    )
    view._start_manual_move(item, start)
    view._update_manual(end)
    assert view._spacing_guides or view._align_guides
    assert len(win.scene.items()) == scene_count, "guides must not enter the scene"
    win.grab().save(str(ROOT / "scratch" / "smart_guides.png"))
    exporter.export_png(win.scene, ROOT / "scratch" / "smart_guides_export.png", dpi=120)
    view._finish_manual()
    app.processEvents()
    assert not view._align_guides and not view._spacing_guides

    # Toggle is persisted.
    win.inspector.smart_guides.setChecked(False)
    app.processEvents()
    path = ROOT / "scratch" / "smart_guides.figureproj"
    assert win._write_project(path)
    loaded = project_io.load_project(path)
    assert loaded.layout.smart_guides is False
    win.inspector.smart_guides.setChecked(True)
    app.processEvents()

    win._dirty = False
    win.close()
    print("smart alignment ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
