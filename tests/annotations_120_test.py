"""Tests for dual arrow labels, multiline wrapping, textbox, and tabbed inspector."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.chdir(str(ROOT))

from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import exporter, project_io, theme  # noqa: E402
from app.graphic_arrows import SHAPE_LABELS, shape_icon, text_path  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.models import Project  # noqa: E402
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

    # 1. Multiline & auto-wrap text_path()
    single = text_path("Hello World", 9.0, False, False, "Times New Roman")
    multi = text_path("Hello\nWorld", 9.0, False, False, "Times New Roman")
    assert multi.boundingRect().height() > single.boundingRect().height() * 1.4, (
        single.boundingRect(), multi.boundingRect()
    )
    wrapped = text_path(
        "This is a long scientific annotation label that should wrap nicely",
        9.0, False, False, "Times New Roman", max_width_mm=24.0, align="center",
    )
    assert wrapped.boundingRect().height() > single.boundingRect().height() * 1.8
    assert wrapped.boundingRect().width() <= 27.0, wrapped.boundingRect().width()

    cjk_wrapped = text_path(
        "这是一段用于测试自动换行功能的中文标注文字",
        9.0, False, False, "Microsoft YaHei", max_width_mm=20.0, align="left",
    )
    assert cjk_wrapped.boundingRect().height() > single.boundingRect().height() * 1.8
    print("multiline and auto-wrap ok")

    # 2. Textbox icon & registration
    assert "textbox" in SHAPE_LABELS
    assert not shape_icon("textbox", 40).isNull()

    win = MainWindow()
    win.resize(1440, 920)
    win.show()
    pump(app)
    win._add_paths(make_samples()[:2])
    pump(app)
    win.auto_compose()
    pump(app)

    # 3. Inspector tabs, collapse & contextual hiding
    ins = win.inspector
    assert ins.tab_bar.currentIndex() == 0
    assert ins.layout_section.isVisible()
    assert not ins.arrow_section.isVisible()
    assert ins.border_section.is_collapsed()
    ins.border_section.set_collapsed(False)
    assert not ins.border_section.is_collapsed()
    ins.set_tab(1)
    pump(app)
    assert ins.shape_section.isVisible()
    assert ins.arrow_section.isVisible()
    assert not ins.arrow_text_section.isVisible()
    assert ins.arrow_empty_hint.isVisible()
    assert all(not r.isVisible() for r in ins.shape_detail_rows)
    assert all(not r.isVisible() for r in ins.arrow_detail_rows)
    print("inspector usability ok")

    # 4. Dual arrow labels (above & below simultaneously) + multiline
    p0, p1 = win.project.panels[:2]
    win._create_arrow(p0.id, p1.id, "right", "left")
    pump(app)
    arrow = win.project.arrows[-1]
    assert ins.tab_bar.currentIndex() == 1
    assert ins.arrow_text_section.isVisible()
    ins.arrow_label.setText("Step 1\n100 nm")
    ins.arrow_label_place.setCurrentIndex(ins.arrow_label_place.findData("above"))
    ins.arrow_label_2.setText("25 °C\n10 min")
    ins.arrow_label_2_place.setCurrentIndex(ins.arrow_label_2_place.findData("below"))
    ins._on_arrow()
    pump(app)
    arrow_item = win._arrow_item(arrow.id)
    assert arrow_item._has_label and arrow_item._has_label2
    assert arrow_item._label_box.center().y() < arrow_item._label2_box.center().y()
    assert not arrow_item._label_path.isEmpty() and not arrow_item._label2_path.isEmpty()
    print("dual arrow labels ok")

    # 5. Standalone textbox shape
    win.add_graphic_arrow("textbox")
    pump(app)
    tb = win.project.shapes[-1]
    assert tb.kind == "textbox"
    assert not tb.fill_enabled
    assert tb.border_width_pt == 0.0
    assert ins.tab_bar.currentIndex() == 1
    assert all(r.isVisible() for r in ins.shape_detail_rows)
    ins.shape_label.setText("第一行说明\n第二行补充 very long English words wrap")
    ins.shape_label_align.setCurrentIndex(ins.shape_label_align.findData("left"))
    ins.shape_label_wrap.setChecked(True)
    pump(app)
    tb_item = win.scene.shape_items[tb.id]
    assert tb_item._has_label and tb_item._label_box.height() > 6.0
    print("textbox ok")

    # 6. Save/load round-trip + legacy compatibility
    proj_path = ROOT / "scratch" / "annotations_120_test.figureproj"
    assert win._write_project(proj_path)
    loaded = project_io.load_project(proj_path)
    la = next(a for a in loaded.arrows if a.id == arrow.id)
    ltb = next(s for s in loaded.shapes if s.id == tb.id)
    assert la.label == "Step 1\n100 nm"
    assert la.label_secondary == "25 °C\n10 min"
    assert la.label_secondary_placement == "below"
    assert ltb.kind == "textbox"
    assert ltb.label_align == "left"
    assert ltb.label_wrap is True

    legacy = Project.from_dict({
        "panels": [],
        "arrows": [{"label": "Old"}],
        "shapes": [{"kind": "rect", "label": "Old"}],
    })
    assert legacy.arrows[0].label_secondary == ""
    assert legacy.shapes[0].label_align == "center"
    assert legacy.shapes[0].label_wrap is True

    win.grab().save(str(ROOT / "scratch" / "annotations_120_ui.png"))
    exporter.export_png(win.scene, ROOT / "scratch" / "annotations_120_export.png", dpi=180)
    tiff_path = ROOT / "scratch" / "annotations_120_export.tiff"
    exporter.export_tiff(win.scene, tiff_path, dpi=180)
    assert tiff_path.exists() and tiff_path.stat().st_size > 1000
    print("persistence and export ok")

    # 7. Shape-to-shape smart alignment (ignores panel edges)
    win.add_graphic_arrow("rect")
    pump(app)
    rect_a = win.project.shapes[-1]
    rect_a.x, rect_a.y, rect_a.w, rect_a.h = 40.0, 20.0, 24.0, 14.0
    win.add_graphic_arrow("rect")
    pump(app)
    rect_b = win.project.shapes[-1]
    rect_b.x, rect_b.y, rect_b.w, rect_b.h = 40.5, 50.0, 24.0, 14.0
    win._resync()
    pump(app)
    state = {"snap_x": None, "snap_y": None}
    sx, sy = win.view._snap_shape_move(
        40.4, 50.0, rect_b.w, rect_b.h, win.scene.shape_items[rect_b.id], state
    )
    assert abs(sx - 40.0) < 0.01, sx
    assert win.view._align_guides
    win.view._clear_snap_guides()
    print("shape smart alignment ok")

    # 8. Orphan _assets cleanup on save
    orphan = proj_path.parent / f"{proj_path.stem}_assets" / "orphan_unused.png"
    orphan.parent.mkdir(parents=True, exist_ok=True)
    orphan.write_bytes(b"unused")
    assert orphan.exists()
    assert win._write_project(proj_path)
    assert not orphan.exists(), "orphan asset should be cleaned up"
    print("asset cleanup ok")

    # 9. Journal preset updates canvas width & DPI
    ins.journal_preset.setCurrentIndex(1)  # 85 mm · 300 dpi
    pump(app)
    assert abs(win.project.layout.canvas_width_mm - 85.0) < 0.01
    assert ins.export_dpi() == 300
    print("journal preset ok")

    win._dirty = False
    win.close()
    print("annotations 1.2.0 ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
