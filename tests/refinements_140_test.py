"""Tests for 1.4.0 refinements: tight export bounds, SVG, ZH caption, label positions,
inline shape edit, label drag, arrow-key nudge, canvas pan, and 8-handle crop."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.chdir(str(ROOT))
os.environ.setdefault("FIGURESTUDIO_NO_AUTOSAVE", "1")

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import exporter, project_io, theme  # noqa: E402
from app.crop_dialog import CropDialog  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.preview import PreviewDialog  # noqa: E402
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
    win._add_paths(make_samples()[:2])
    pump(app)
    win.auto_compose()
    pump(app)

    # 1. Tight _export_extent: frameless textbox near right edge should not
    # pad content_rect by its full 36 mm empty box + 1 mm selection slack.
    base_rect = win.scene.content_rect()
    win.add_graphic_arrow("textbox")
    pump(app)
    tb = win.project.shapes[-1]
    tb.w = 60.0
    tb.h = 20.0
    tb.x = base_rect.right() - 25.0  # box right extends +35 mm past figure!
    tb.y = 5.0
    tb.label = "A"                   # tiny centered 3 mm glyph
    win._resync()
    pump(app)
    tight_rect = win.scene.content_rect()
    assert tight_rect.right() < tb.x + tb.w - 15.0, (tight_rect, tb.x + tb.w)

    # Arrow _export_extent omits the 3+ mm selection slack
    p0, p1 = win.project.panels[:2]
    win._create_arrow(p0.id, p1.id, "top", "top")
    pump(app)
    arrow = win.project.arrows[-1]
    arrow_item = win._arrow_item(arrow.id)
    assert arrow_item._export_extent().height() + 2.5 < arrow_item.boundingRect().height()
    print("tight export extent ok")

    # 2. Double-click inline multiline editing on shape/textbox
    win._edit_shape_label(tb.id)
    pump(app)
    assert win._inline_editor is not None
    win._inline_editor.setText("Line 1\nLine 2")
    win._inline_editor.committed.emit()
    pump(app)
    assert win.project.shapes[-1].label == "Line 1\nLine 2"
    win._undo()
    pump(app)
    assert win.project.shapes[-1].label == "A"
    print("inline shape multiline edit ok")

    # 3. Direct dragging of arrow labels (primary & secondary) and external shape label
    tb = win.project.shapes[-1]
    tb.label_placement = "below"
    win._resync()
    pump(app)
    win._on_shape_label_offset(tb.id, 4.5, 2.5)
    pump(app)
    assert abs(win.project.shapes[-1].label_offset_x_mm - 4.5) < 0.01
    win._undo()
    pump(app)
    assert abs(win.project.shapes[-1].label_offset_x_mm) < 0.01

    arrow = win.project.arrows[-1]
    arrow.label = "Top"
    arrow.label_secondary = "Bottom"
    win._resync()
    pump(app)
    win._on_arrow_label_offset(arrow.id, True, 3.2, 1.8)
    pump(app)
    assert abs(win.project.arrows[-1].label_secondary_offset_x_mm - 3.2) < 0.01
    win._undo()
    pump(app)
    assert abs(win.project.arrows[-1].label_secondary_offset_x_mm) < 0.01
    print("direct label offset drag and undo ok")

    # 4. Arrow-key nudge coalesces consecutive steps into 1 undo entry
    tb = win.project.shapes[-1]
    win._select_scene_shape(tb.id)
    pump(app)
    orig_x = tb.x
    for _ in range(4):
        win._on_nudge(1.0, 0.0)
    win._on_nudge(0.2, 0.0)
    pump(app)
    assert abs(win.project.shapes[-1].x - (orig_x + 4.2)) < 0.01
    win._undo()
    pump(app)
    assert abs(win.project.shapes[-1].x - orig_x) < 0.01
    print("arrow-key nudge and coalescing ok")

    # 5. Canvas pan (Middle button / Space + Left drag)
    win.view.set_zoom(3.0)
    pump(app)
    hbar_before = win.view.horizontalScrollBar().value()
    win.view._start_pan(QPointF(200, 200))
    win.view._update_pan(QPointF(140, 160))
    win.view._finish_pan()
    pump(app)
    if win.view.horizontalScrollBar().maximum() > 0:
        assert win.view.horizontalScrollBar().value() != hbar_before
    win.view.fit_width()
    pump(app)
    print("canvas panning ok")

    # 6. Crop dialog 8 handles (4 corners + 4 edge midpoints)
    crop_dlg = CropDialog(win.images[p0.id], None)
    handles = crop_dlg.view._corner_points()
    assert set(handles.keys()) == {"tl", "tr", "bl", "br", "t", "b", "l", "r"}
    resized_top = crop_dlg.view._resized_crop([0.1, 0.1, 0.8, 0.8], "t", QPointF(0.5, 0.25))
    assert abs(resized_top[0] - 0.1) < 1e-6 and abs(resized_top[2] - 0.8) < 1e-6
    assert abs(resized_top[1] - 0.25) < 1e-6 and abs(resized_top[3] - 0.65) < 1e-6
    crop_dlg.close()
    print("crop 8-handle resize ok")

    # 7. SVG vector export & PreviewDialog buttons
    svg_path = ROOT / "scratch" / "refinements_140_export.svg"
    w_mm, h_mm = exporter.export_svg(win.scene, svg_path)
    assert svg_path.exists() and svg_path.stat().st_size > 1000
    assert "<svg" in svg_path.read_text(encoding="utf-8", errors="ignore")[:600]
    assert w_mm > 20 and h_mm > 20
    preview = PreviewDialog(win.scene, "Caption", "Info")
    preview.close()
    print("svg export and preview ok")

    # 8. Chinese caption template switching (re-fetch panels after undo snapshots)
    p0, p1 = win.project.panels[:2]
    p0.caption = "表面形貌"
    p1.caption = "接触角测试。"
    ins = win.inspector
    ins.caption_lang.setCurrentIndex(1, emit=True)
    ins.caption_title.setText("复合膜表征结果")
    pump(app)
    zh_cap = win.project.caption_text()
    assert zh_cap == "图 1 复合膜表征结果。(a) 表面形貌；(b) 接触角测试。", zh_cap
    ins.caption_title.setText("")
    pump(app)
    assert win.project.caption_text() == "图 1 (a) 表面形貌；(b) 接触角测试。"
    print("chinese caption template ok")

    # 9. Multi-position panel markers + badge background + per-panel override
    p_item = win.scene.panel_items[p0.id]
    lpath = p_item._label_path()
    origins = {}
    for pos in ("inside", "inside_tr", "inside_bl", "inside_br", "outside", "outside_left"):
        win.project.labels.position = pos
        origins[pos] = (round(p_item._label_origin(lpath).x(), 2), round(p_item._label_origin(lpath).y(), 2))
    assert len(set(origins.values())) == 6, origins
    win.project.labels.position = "inside"
    win.project.labels.bg_enabled = True
    win.project.labels.bg_color = "#112233"
    p1.label_position_override = "inside_br"
    win._resync()
    pump(app)

    proj_path = ROOT / "scratch" / "refinements_140_test.figureproj"
    assert win._write_project(proj_path)
    loaded = project_io.load_project(proj_path)
    assert loaded.caption.language == "zh"
    assert loaded.labels.bg_enabled is True
    assert loaded.labels.bg_color == "#112233"
    assert loaded.panels[1].label_position_override == "inside_br"
    print("label positions, badge, and persistence ok")

    win._dirty = False
    win.close()
    print("refinements 1.4.0 ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
