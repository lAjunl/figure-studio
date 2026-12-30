"""Graphic arrow annotations: paths, move/resize/rotate, colors, save/load."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(str(ROOT))

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QFont, QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import exporter, project_io, theme  # noqa: E402
from app.graphic_arrows import SHAPE_LABELS, build_shape_path, shape_icon  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from smoke_test import make_samples  # noqa: E402


def drag(view, start: QPointF, end: QPoint) -> None:
    vp = view.viewport()
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, start.toPoint())
    local_end = QPointF(end)
    event = QMouseEvent(
        QEvent.MouseMove, local_end, local_end, Qt.NoButton, Qt.LeftButton, Qt.NoModifier
    )
    QApplication.sendEvent(vp, event)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, end)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    font = QFont(theme.ui_font_family())
    font.setPointSizeF(10)
    app.setFont(font)
    app.setStyleSheet(theme.stylesheet())

    for kind in SHAPE_LABELS:
        path = build_shape_path(kind, 30.0, 18.0)
        assert not path.isEmpty(), kind
        bounds = path.boundingRect()
        assert bounds.width() > 2 and bounds.height() > 2, (kind, bounds)
        assert not shape_icon(kind, 40).isNull()

    win = MainWindow()
    win.resize(1440, 920)
    win.show()
    app.processEvents()
    win._add_paths(make_samples()[:2])
    app.processEvents()
    win.auto_compose()
    app.processEvents()

    win.add_graphic_arrow("block")
    win.add_graphic_arrow("curved")
    app.processEvents()
    assert len(win.project.shapes) == 2
    assert len(win.scene.shape_items) == 2
    block = win.project.shapes[0]
    curved = win.project.shapes[1]
    block.x, block.y = 20.0, 8.0
    curved.x, curved.y = 70.0, 8.0
    win._resync()
    app.processEvents()
    assert win.scene.shape_items[block.id].zValue() > win.scene.panel_items[win.project.panels[0].id].zValue()

    # Hover feedback: each handle must change the viewport cursor.
    win._select_scene_shape(block.id)
    app.processEvents()
    item = win.scene.shape_items[block.id]
    expected = {
        "tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor,
        "tr": Qt.SizeBDiagCursor, "bl": Qt.SizeBDiagCursor,
        "rotate": Qt.CrossCursor,
    }
    for handle, cursor in expected.items():
        point = win.view._shape_handles_view(item)[handle]
        event = QMouseEvent(
            QEvent.MouseMove, point, point, Qt.NoButton, Qt.NoButton, Qt.NoModifier
        )
        QApplication.sendEvent(win.view.viewport(), event)
        app.processEvents()
        assert win.view._hover_handle == f"shape:{handle}", win.view._hover_handle
        assert win.view.viewport().cursor().shape() == cursor, (
            handle, win.view.viewport().cursor().shape()
        )

    # Move.
    win._select_scene_shape(block.id)
    app.processEvents()
    item = win.scene.shape_items[block.id]
    start = QPointF(win.view.mapFromScene(item.mapToScene(QPointF(block.w / 2, block.h / 2))))
    before = (block.x, block.y)
    drag(win.view, start, QPoint(start.x() + 24, start.y() + 10))
    app.processEvents()
    assert (block.x, block.y) != before
    assert win._undo_stack

    # Resize from the bottom-right handle.
    win._select_scene_shape(block.id)
    app.processEvents()
    item = win.scene.shape_items[block.id]
    before_size = (block.w, block.h)
    corner = win.view._shape_handles_view(item)["br"]
    drag(win.view, corner, QPoint(int(corner.x() + 30), int(corner.y() + 15)))
    app.processEvents()
    assert (block.w, block.h) != before_size, (block.w, block.h)

    # Rotate.
    win._select_scene_shape(block.id)
    app.processEvents()
    item = win.scene.shape_items[block.id]
    handle = win.view._shape_handles_view(item)["rotate"]
    drag(win.view, handle, QPoint(int(handle.x() + 26), int(handle.y() + 18)))
    app.processEvents()
    assert abs(block.rotation) > 1.0, block.rotation

    # Inspector properties.
    win._select_scene_shape(block.id)
    app.processEvents()
    win.inspector.shape_kind.setCurrentIndex(
        win.inspector.shape_kind.findData("cycle")
    )
    win.inspector.shape_w.setValue(40.0)
    win.inspector.shape_h.setValue(22.0)
    win.inspector.shape_fill_enabled.setChecked(False)
    win.inspector.shape_border.setColor("#CC2200")
    win.inspector.shape_border_width.setValue(2.0)
    win.inspector.shape_border_style.setCurrentIndex(
        win.inspector.shape_border_style.findData("dashed")
    )
    win.inspector.shape_rotation.setValue(30.0)
    win.inspector.shape_on_top.setChecked(False)
    win.inspector.shape_label.setText("Sample")
    win.inspector.shape_label_place.setCurrentIndex(
        win.inspector.shape_label_place.findData("below")
    )
    win.inspector.shape_label_size.setValue(11.0)
    win.inspector.shape_label_auto.setChecked(True)
    app.processEvents()
    assert block.kind == "cycle"
    assert abs(block.w - 40.0) < 1e-6 and abs(block.h - 22.0) < 1e-6
    assert not block.fill_enabled
    assert block.border_color == "#CC2200"
    assert abs(block.border_width_pt - 2.0) < 1e-6
    assert block.border_style == "dashed"
    assert abs(block.rotation - 30.0) < 1e-6
    assert not block.on_top
    assert block.label == "Sample"
    assert block.label_placement == "below"
    assert abs(block.label_font_size_pt - 11.0) < 1e-6
    assert win.scene.shape_items[block.id].zValue() < win.scene.panel_items[win.project.panels[0].id].zValue()

    win.inspector.shape_on_top.setChecked(True)
    win.inspector.shape_fill_enabled.setChecked(True)
    win.inspector.shape_fill.setColor("#2266CC")
    win.inspector.shape_fill.colorChanged.emit("#2266CC")
    app.processEvents()
    assert block.fill_enabled and block.fill_color == "#2266CC"
    win.grab().save(str(ROOT / "scratch" / "graphic_arrows.png"))

    # Save/load.
    path = ROOT / "scratch" / "graphic_arrow_test.figureproj"
    assert win._write_project(path)
    loaded = project_io.load_project(path)
    assert len(loaded.shapes) == 2
    loaded_block = next(s for s in loaded.shapes if s.id == block.id)
    assert loaded_block.kind == "cycle"
    assert abs(loaded_block.rotation - block.rotation) < 1e-6
    assert loaded_block.fill_color == "#2266CC"
    assert loaded_block.label == "Sample"
    assert loaded_block.label_placement == "below"
    assert loaded_block.border_style == "dashed"

    exporter.export_png(win.scene, ROOT / "scratch" / "graphic_arrows_export.png", dpi=160)

    # Delete.
    win._remove_shape(curved.id)
    app.processEvents()
    assert all(s.id != curved.id for s in win.project.shapes)

    print("graphic arrow ok; shapes", len(win.project.shapes))
    win._dirty = False
    win.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
