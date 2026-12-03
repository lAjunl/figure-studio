"""Canvas arrow UX: connector dots, drag-to-connect, click, inline text."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(str(ROOT))

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import exporter, theme  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from smoke_test import make_samples  # noqa: E402

CAPTIONS = ["First condition.", "Second condition.", "Third condition."]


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
    win.inspector.gap_row.setValue(14.0, emit=True)
    win.auto_compose()
    app.processEvents()

    first = win.scene.panel_items[win.project.panels[0].id]
    second = win.scene.panel_items[win.project.panels[1].id]
    third = win.scene.panel_items[win.project.panels[2].id]

    # Selected panel shows connector dots.
    win._select_scene_panel(win.project.panels[0].id)
    app.processEvents()
    win.grab().save(str(ROOT / "scratch" / "arrow_dots.png"))

    # Drag from the right dot of panel 1 to the left dot of panel 2.
    source = win.view._side_points_view(first)["right"]
    target = win.view._side_points_view(second)["left"]
    win.view._start_connector(first, "right", source)
    win.view._update_connector(target)
    app.processEvents()
    win.grab().save(str(ROOT / "scratch" / "arrow_preview.png"))
    win.view._finish_connector(target)
    app.processEvents()

    assert len(win.project.arrows) == 1, len(win.project.arrows)
    arrow = win.project.arrows[0]
    assert arrow.from_side == "right" and arrow.to_side == "left"
    assert win._selected_arrow_id == arrow.id

    # Click the arrow line to select it.
    item = win._arrow_item(arrow.id)
    midpoint = item._path.pointAtPercent(0.25)
    view_point = win.view.mapFromScene(midpoint)
    QTest.mouseClick(
        win.view.viewport(), Qt.LeftButton, Qt.NoModifier, view_point
    )
    app.processEvents()
    assert win._selected_arrow_id == arrow.id
    assert win.inspector.arrow_select.currentData() == arrow.id
    win.grab().save(str(ROOT / "scratch" / "arrow_selected.png"))

    # Double-click to edit the label; type and commit.
    win._edit_arrow_label(arrow.id)
    app.processEvents()
    assert win._inline_editor is not None
    win.grab().save(str(ROOT / "scratch" / "arrow_inline_edit.png"))
    win._inline_editor.setText("×2")
    QTest.keyClick(win._inline_editor, Qt.Key_Return)
    app.processEvents()
    assert win.project.arrows[0].label == "×2", win.project.arrows[0].label
    assert win._inline_editor is None
    win.grab().save(str(ROOT / "scratch" / "arrow_labeled.png"))

    # Delete key removes the selected arrow; Ctrl+Z restores it.
    win.view.setFocus()
    QTest.keyClick(win.view, Qt.Key_Delete)
    app.processEvents()
    assert len(win.project.arrows) == 0
    QTest.keyClick(win.view, Qt.Key_Z, Qt.ControlModifier)
    app.processEvents()
    assert len(win.project.arrows) == 1
    assert win.project.arrows[0].label == "×2"
    QTest.keyClick(win.view, Qt.Key_Z, Qt.ControlModifier | Qt.ShiftModifier)
    app.processEvents()
    assert len(win.project.arrows) == 0

    exporter.export_png(
        win.scene, ROOT / "scratch" / "arrow_canvas_figure.png", dpi=200
    )
    print("arrow canvas test ok")
    win._dirty = False
    win.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
