"""Tests for 1.5.0 scientific features: scalebar, ROI callout, arrow waypoints,
convert-to-manual, allow-overlap inset panels, and high-res preview proxy cache."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.chdir(str(ROOT))
os.environ.setdefault("FIGURESTUDIO_NO_AUTOSAVE", "1")

from PySide6.QtGui import QColor, QFont, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import exporter, project_io, theme  # noqa: E402
from app.graphic_arrows import SHAPE_LABELS, build_shape_path, shape_icon  # noqa: E402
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

    # 1. Scale bar registration, icon, ticks vs flat geometry
    assert "scalebar" in SHAPE_LABELS
    assert not shape_icon("scalebar", 40).isNull()
    p_ticks = build_shape_path("scalebar", 22.0, 5.0, ticks=True)
    p_flat = build_shape_path("scalebar", 22.0, 5.0, ticks=False)
    assert p_ticks.boundingRect().height() > p_flat.boundingRect().height() * 1.3

    win = MainWindow()
    win.resize(1440, 920)
    win.show()
    pump(app)
    win._add_paths(make_samples()[:3])
    pump(app)
    win.auto_compose()
    pump(app)

    win.add_graphic_arrow("scalebar")
    pump(app)
    sb = win.project.shapes[-1]
    assert sb.kind == "scalebar" and sb.label == "50 μm" and sb.scalebar_ticks is True
    assert win.inspector.shape_ticks_row.isVisible()
    win.inspector.shape_scalebar_ticks.setChecked(False)
    pump(app)
    assert win.project.shapes[-1].scalebar_ticks is False
    print("scalebar ok")

    # 2. Arrow manual waypoints + curve rounding + reset to auto route
    p0, p1 = win.project.panels[:2]
    win._create_arrow(p0.id, p1.id, "auto", "auto")
    pump(app)
    arrow = win.project.arrows[-1]
    win._on_arrow_waypoint_added(arrow.id, 0, 55.0, 12.0)
    pump(app)
    assert win.project.arrows[-1].waypoints == [[55.0, 12.0]]
    arrow_item = win._arrow_item(arrow.id)
    assert any(abs(pt.x() - 55.0) < 0.05 and abs(pt.y() - 12.0) < 0.05 for pt in arrow_item._base_points)
    win._on_arrow_waypoint_moved(arrow.id, 0, 62.5, 18.5)
    pump(app)
    assert win.project.arrows[-1].waypoints == [[62.5, 18.5]]
    assert win.inspector.arrow_reset_wp_btn.isEnabled()
    win._on_arrow_waypoint_removed(arrow.id, -1)
    pump(app)
    assert win.project.arrows[-1].waypoints == []
    win._undo()
    pump(app)
    assert win.project.arrows[-1].waypoints == [[62.5, 18.5]]
    print("arrow waypoints ok")

    # 3. Zoom-in ROI Callout connector
    p1, p2 = win.project.panels[1], win.project.panels[2]
    win._create_arrow(p1.id, p2.id, "auto", "auto")
    pump(app)
    callout = win.project.arrows[-1]
    win.inspector.arrow_style.setCurrentIndex(win.inspector.arrow_style.findData("callout"))
    pump(app)
    assert win.project.arrows[-1].style == "callout"
    c_item = win._arrow_item(callout.id)
    assert c_item.zValue() == 24
    assert not c_item._roi_scene_rect.isEmpty()
    win._on_arrow_roi_changed(callout.id, 0.2, 0.25, 0.35, 0.4)
    pump(app)
    assert win.project.arrows[-1].roi_rect == [0.2, 0.25, 0.35, 0.4]
    win._undo()
    pump(app)
    assert win.project.arrows[-1].roi_rect == [0.35, 0.35, 0.3, 0.3]
    print("roi callout ok")

    # 4. Convert to manual layout + allow_overlap inset panels
    auto_rects_before = [(round(r.x, 2), round(r.y, 2), round(r.w, 2), round(r.h, 2)) for r in win._rects]
    assert win.convert_to_manual_layout()
    pump(app)
    assert win.project.layout.mode == "manual"
    manual_rects_after = [tuple(p.manual_rect) for p in win.project.panels]
    assert auto_rects_before == manual_rects_after, (auto_rects_before, manual_rects_after)

    win.inspector.allow_overlap.setChecked(True)
    pump(app)
    assert win.project.layout.allow_overlap is True
    # Move panel 2 inside panel 0 as an inset without pushing panel 0 down!
    p0_y_before = win.project.panels[0].manual_rect[1]
    r0 = win.project.panels[0].manual_rect
    inset_x, inset_y = r0[0] + 4.0, r0[1] + 4.0
    win._on_manual_edit(win.project.panels[2].id, inset_x, inset_y, 22.0, 16.0)
    pump(app)
    assert abs(win.project.panels[0].manual_rect[1] - p0_y_before) < 0.01
    assert abs(win.project.panels[2].manual_rect[0] - inset_x) < 0.01
    assert abs(win.project.panels[2].manual_rect[1] - inset_y) < 0.01
    print("convert to manual and allow_overlap inset ok")

    # 5. High-res preview proxy cache vs full-res export
    big = QImage(2800, 2100, QImage.Format_RGB32)
    big.fill(QColor("#225588"))
    pid0 = win.project.panels[0].id
    win.images[pid0] = big
    win._resync()
    pump(app)
    p_item0 = win.scene.panel_items[pid0]
    proxy = p_item0._active_image()
    assert max(proxy.width(), proxy.height()) == 1600, (proxy.width(), proxy.height())
    win.scene.exporting = True
    try:
        full = p_item0._active_image()
        assert full.width() == 2800 and full.height() == 2100
    finally:
        win.scene.exporting = False
    rendered = exporter.render_image(win.scene, dpi=150)
    assert not rendered.isNull()
    print("high-res preview proxy cache ok")

    # 6. Persistence & legacy compatibility
    proj_path = ROOT / "scratch" / "advanced_150_test.figureproj"
    assert win._write_project(proj_path)
    loaded = project_io.load_project(proj_path)
    assert loaded.layout.allow_overlap is True
    assert any(s.kind == "scalebar" and s.scalebar_ticks is False for s in loaded.shapes)
    assert any(a.waypoints == [[62.5, 18.5]] for a in loaded.arrows)
    assert any(a.style == "callout" for a in loaded.arrows)

    legacy = Project.from_dict({"panels": [], "arrows": [{"label": "x"}], "shapes": [{"kind": "rect"}]})
    assert legacy.layout.allow_overlap is False
    assert legacy.arrows[0].waypoints == []
    assert legacy.shapes[0].scalebar_ticks is True
    print("persistence and legacy compatibility ok")

    win._dirty = False
    win.close()
    print("advanced 1.5.0 ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
