"""Manual mode: drag, resize, aspect lock, collision push, undo."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(str(ROOT))

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import theme  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from smoke_test import make_samples  # noqa: E402

CAPTIONS = ["First condition.", "Second condition.", "Third condition."]


def overlap(a, b) -> bool:
    return not (
        a[0] + a[2] <= b[0] + 0.01 or b[0] + b[2] <= a[0] + 0.01
        or a[1] + a[3] <= b[1] + 0.01 or b[1] + b[3] <= a[1] + 0.01
    )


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
    win._add_paths(make_samples()[:3])
    app.processEvents()
    for panel, caption in zip(win.project.panels, CAPTIONS):
        panel.caption = caption
    win._refresh_list()
    win._refresh_gate()
    win.inspector.gap_row.setValue(10.0, emit=True)
    win.auto_compose()
    app.processEvents()
    win._add_arrow(win.project.panels[0].id, win.project.panels[1].id)
    app.processEvents()
    arrow_id = win.project.arrows[0].id
    arrow_start = win._arrow_item(arrow_id)._p0

    # Switch to manual; rects are seeded from the current layout.
    win.inspector.mode_control.setCurrentIndex(4, emit=True)
    app.processEvents()
    assert win.project.layout.mode == "manual"
    assert all(p.manual_rect for p in win.project.panels)
    original = {p.id: list(p.manual_rect) for p in win.project.panels}

    first = win.scene.panel_items[win.project.panels[0].id]
    win._select_scene_panel(win.project.panels[0].id)
    app.processEvents()
    win.grab().save(str(ROOT / "scratch" / "manual_handles.png"))

    # Drag the first panel onto its neighbour.
    rect = first.mapRectToScene(first.rect)
    p0 = win.view.mapFromScene(rect.center())
    p1 = QPoint(p0.x() + 140, p0.y() + 30)
    win.view._start_manual_move(first, QPointF(p0))
    win.view._update_manual(QPointF(p1))
    win.view._finish_manual()
    QTest.qWait(260)
    app.processEvents()

    rects = [p.manual_rect for p in win.project.panels]
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            assert not overlap(rects[i], rects[j]), (rects[i], rects[j])
    assert win._undo_stack, "manual edit should push undo"
    assert rects[0] != original[win.project.panels[0].id]
    arrow_item = win._arrow_item(arrow_id)
    assert arrow_item is not None and arrow_item._p0 != arrow_start, "arrow should follow"
    win.grab().save(str(ROOT / "scratch" / "manual_pushed.png"))

    # Undo restores the previous geometry.
    win.view.setFocus()
    QTest.keyClick(win.view, Qt.Key_Z, Qt.ControlModifier)
    QTest.qWait(80)
    app.processEvents()
    assert win.project.panels[0].manual_rect == original[win.project.panels[0].id]

    # Resize locked: aspect must stay the image aspect.
    win._select_scene_panel(win.project.panels[0].id)
    app.processEvents()
    item = win.scene.panel_items[win.project.panels[0].id]
    corner = win.view._corner_points_view(item)["br"]
    before = item.rect.width() / item.rect.height()
    win.view._start_manual_resize(item, "br", corner)
    win.view._update_manual(QPointF(corner.x() + 40, corner.y()))
    win.view._finish_manual()
    QTest.qWait(260)
    app.processEvents()
    item = win.scene.panel_items[win.project.panels[0].id]
    assert abs(item.rect.width() / item.rect.height() - before) < 0.02

    # Unlock aspect: frame may change ratio using contain fit.
    win._select_scene_panel(win.project.panels[0].id)
    app.processEvents()
    win.inspector.panel_aspect_locked.setChecked(False)
    app.processEvents()
    item = win.scene.panel_items[win.project.panels[0].id]
    corner = win.view._corner_points_view(item)["br"]
    win.view._start_manual_resize(item, "br", corner)
    win.view._update_manual(QPointF(corner.x() + 35, corner.y() + 10))
    win.view._finish_manual()
    QTest.qWait(260)
    app.processEvents()
    item = win.scene.panel_items[win.project.panels[0].id]
    assert abs(item.rect.width() / item.rect.height() - before) > 0.01
    win.grab().save(str(ROOT / "scratch" / "manual_unlocked.png"))

    # Manual geometry survives a project round-trip.
    from app import project_io  # noqa: E402
    project_path = ROOT / "scratch" / "manual_layout.figureproj"
    project_io.save_project(win.project, project_path)
    loaded = project_io.load_project(project_path)
    assert loaded.layout.mode == "manual"
    assert all(p.manual_rect for p in loaded.panels)

    print("manual layout test ok; rects", [tuple(round(v, 1) for v in p.manual_rect) for p in win.project.panels])
    win._dirty = False
    win.close()

    # A draft (no auto-compose yet) must still enter manual mode and animate
    # the push; captions are optional, so users can go straight to manual.
    draft = MainWindow()
    draft.resize(1440, 920)
    draft.show()
    app.processEvents()
    draft._add_paths(make_samples()[:3])
    app.processEvents()
    draft.inspector.mode_control.setCurrentIndex(4, emit=True)
    app.processEvents()
    assert draft.composed, "selecting manual should compose the draft"
    assert draft.view.manual_mode

    first = draft.scene.panel_items[draft.project.panels[0].id]
    draft._select_scene_panel(draft.project.panels[0].id)
    app.processEvents()
    calls: list[dict] = []
    original_animate = draft.view.animate_geometry

    def spy(moves, duration=180, done=None):
        calls.append(moves)
        return original_animate(moves, duration, done)

    draft.view.animate_geometry = spy
    rect = first.mapRectToScene(first.rect)
    p0 = draft.view.mapFromScene(rect.center())
    p1 = QPoint(p0.x() + 140, p0.y() + 30)
    draft.view._start_manual_move(first, QPointF(p0))
    draft.view._update_manual(QPointF(p1))
    draft.view._finish_manual()
    assert calls, "manual push should start the geometry animation"
    QTest.qWait(260)
    app.processEvents()
    draft._dirty = False
    draft.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
