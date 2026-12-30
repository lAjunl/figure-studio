"""Tests for multi-select, marquee, batch move, align/distribute, copy/paste/delete."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.chdir(str(ROOT))
os.environ.setdefault("FIGURESTUDIO_NO_AUTOSAVE", "1")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QFont, QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import theme  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from smoke_test import make_samples  # noqa: E402


def pump(app: QApplication, times: int = 4) -> None:
    for _ in range(times):
        app.processEvents()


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
    pump(app)
    win._add_paths(make_samples()[:3])
    pump(app)
    win.auto_compose()
    pump(app)

    # Create 3 shapes spread out
    for x, y in ((10.0, 10.0), (45.0, 22.0), (95.0, 40.0)):
        win.add_graphic_arrow("rect")
        s = win.project.shapes[-1]
        s.x, s.y, s.w, s.h = x, y, 20.0, 12.0
    win._resync()
    pump(app)
    s0, s1, s2 = win.project.shapes[:3]

    # 1. Select all 3 via scene and verify batch align left
    win._sync_selection = True
    win.scene.clearSelection()
    for s in (s0, s1, s2):
        win.scene.shape_items[s.id].setSelected(True)
    win._sync_selection = False
    assert win.align_or_distribute_selected("left")
    pump(app)
    assert abs(s0.x - 10.0) < 0.01 and abs(s1.x - 10.0) < 0.01 and abs(s2.x - 10.0) < 0.01
    win._undo()
    pump(app)
    s0, s1, s2 = win.project.shapes[:3]
    assert abs(s1.x - 45.0) < 0.01 and abs(s2.x - 95.0) < 0.01
    print("align left and undo ok")

    # 2. Align top & horizontal distribute
    win._sync_selection = True
    win.scene.clearSelection()
    for s in (s0, s1, s2):
        win.scene.shape_items[s.id].setSelected(True)
    win._sync_selection = False
    assert win.align_or_distribute_selected("top")
    assert abs(s0.y - 10.0) < 0.01 and abs(s1.y - 10.0) < 0.01 and abs(s2.y - 10.0) < 0.01
    assert win.align_or_distribute_selected("dist_h")
    # Span is 10..115 (105 mm), total widths = 60 mm, gap = 22.5 mm each
    assert abs((s1.x - (s0.x + s0.w)) - 22.5) < 0.05
    assert abs((s2.x - (s1.x + s1.w)) - 22.5) < 0.05
    print("align top and distribute ok")

    # 3. Batch move in one undo step
    win._on_shapes_batch_moved([
        (s0.id, s0.x + 5.0, s0.y + 8.0),
        (s1.id, s1.x + 5.0, s1.y + 8.0),
        (s2.id, s2.x + 5.0, s2.y + 8.0),
    ])
    pump(app)
    assert abs(s0.y - 18.0) < 0.01 and abs(s2.y - 18.0) < 0.01
    win._undo()
    pump(app)
    s0, s1, s2 = win.project.shapes[:3]
    assert abs(s0.y - 10.0) < 0.01 and abs(s2.y - 10.0) < 0.01
    print("batch move and undo ok")

    # 4. Copy / paste / duplicate shapes
    win._sync_selection = True
    win.scene.clearSelection()
    win.scene.shape_items[s0.id].setSelected(True)
    win.scene.shape_items[s1.id].setSelected(True)
    win._sync_selection = False
    assert win.copy_selected_shapes() == 2
    assert win.paste_shapes(offset_mm=4.0)
    pump(app)
    assert len(win.project.shapes) == 5
    new_ids = [s.id for s in win.project.shapes[3:]]
    assert s0.id not in new_ids and s1.id not in new_ids
    assert win.duplicate_selected_shapes()
    pump(app)
    assert len(win.project.shapes) == 7
    print("copy/paste/duplicate ok")

    # 5. Batch delete in one undo step
    del_ids = [s.id for s in win.project.shapes[3:]]
    win._remove_batch(del_ids, [])
    pump(app)
    assert len(win.project.shapes) == 3
    win._undo()
    pump(app)
    assert len(win.project.shapes) == 7
    print("batch delete and undo ok")

    # 6. Marquee selection on empty canvas area
    win._remove_batch([s.id for s in win.project.shapes[3:]], [])
    pump(app)
    s0, s1, s2 = win.project.shapes[:3]
    s0.x, s0.y = 5.0, 5.0
    s1.x, s1.y = 35.0, 5.0
    win._resync()
    pump(app)
    win.scene.clearSelection()
    item0 = win.scene.shape_items[s0.id]
    item1 = win.scene.shape_items[s1.id]
    p_start = win.view.mapFromScene(item0.mapToScene(QPointF(-2, -2)))
    p_end = win.view.mapFromScene(item1.mapToScene(QPointF(22, 14)))
    win.view._marquee_start = QPointF(p_start)
    win.view._marquee_rect = QPointF(p_start) and None
    # Simulate mouse move + release
    move_ev = QMouseEvent(
        QEvent.MouseMove, QPointF(p_end), QPointF(p_end),
        Qt.NoButton, Qt.LeftButton, Qt.NoModifier,
    )
    rel_ev = QMouseEvent(
        QEvent.MouseButtonRelease, QPointF(p_end), QPointF(p_end),
        Qt.LeftButton, Qt.NoButton, Qt.NoModifier,
    )
    QApplication.sendEvent(win.view.viewport(), move_ev)
    QApplication.sendEvent(win.view.viewport(), rel_ev)
    pump(app)
    selected_ids = {i.settings.id for i in win.scene.selectedItems() if hasattr(i, "settings")}
    assert s0.id in selected_ids and s1.id in selected_ids, selected_ids
    print("marquee selection ok")

    win._dirty = False
    win.close()
    print("multi select 1.3.0 ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
