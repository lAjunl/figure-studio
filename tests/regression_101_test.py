"""Regression coverage for the 1.0.1 student-usability fixes."""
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

from app import theme  # noqa: E402
from app.crop_dialog import CropDialog  # noqa: E402
from app.graphic_arrows import text_path  # noqa: E402
from app.help_dialog import AboutDialog, HelpDialog  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.models import Project  # noqa: E402
from app.preview import PreviewDialog  # noqa: E402
from smoke_test import make_samples  # noqa: E402


def pump(app: QApplication, times: int = 3) -> None:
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
    win.resize(1400, 900)
    win.show()
    pump(app)
    win._add_paths(make_samples()[:3])
    pump(app)
    win.auto_compose()
    pump(app)

    # --- 1. Shape property edit is undoable and does not delete the shape ---
    win.add_graphic_arrow("round_rect")
    pump(app)
    shape = win.project.shapes[-1]
    shape.label = "Old"
    win._resync()
    pump(app)
    count = len(win.project.shapes)
    win.inspector.shape_label.setText("New")
    pump(app)
    assert shape.label == "New"
    win._undo()
    pump(app)
    assert len(win.project.shapes) == count, "undo should keep the shape"
    assert win.project.shapes[-1].label == "Old", win.project.shapes[-1].label
    win._undo()
    pump(app)
    assert len(win.project.shapes) == count - 1, "second undo removes the shape"
    print("undo shape property ok")

    # --- 2. Arrow property edit is undoable; second undo removes the arrow ---
    p0, p1 = win.project.panels[:2]
    win._create_arrow(p0.id, p1.id, "auto", "auto")
    pump(app)
    arrow = win.project.arrows[-1]
    old_color = arrow.color
    win.inspector.arrow_color.setColor("#CC0000")
    win.inspector.arrow_color.colorChanged.emit("#CC0000")
    pump(app)
    assert arrow.color == "#CC0000"
    win._undo()
    pump(app)
    assert len(win.project.arrows) == 1 and win.project.arrows[0].color == old_color
    win._undo()
    pump(app)
    assert not win.project.arrows
    print("undo arrow property ok")

    # --- 3. Caption, border and panel caption undo ---
    win.inspector.caption_prefix.setText("Figure 9.")
    pump(app)
    assert win.project.caption.prefix == "Figure 9."
    win._undo()
    pump(app)
    assert win.project.caption.prefix == "Fig. 1."

    win.inspector.border_enabled.setChecked(True)
    pump(app)
    assert win.project.border.enabled
    win._undo()
    pump(app)
    assert not win.project.border.enabled

    win.project.panels[0].caption = "Old caption"
    win._refresh_list()
    win._select_scene_panel(win.project.panels[0].id)
    pump(app)
    win.inspector.panel_caption.setPlainText("New caption")
    pump(app)
    assert win.project.panels[0].caption == "New caption"
    win._undo()
    pump(app)
    assert win.project.panels[0].caption == "Old caption"
    print("undo caption/border/panel ok")

    # --- 4. Annotation fonts and Chinese text ---
    for family in ("Times New Roman", "Arial", "Microsoft YaHei", "SimHei", "SimSun"):
        path = text_path("中文标注 ABC 123", 10, False, False, family)
        assert not path.isEmpty() and path.boundingRect().width() > 5, family

    win.add_graphic_arrow("rect")
    pump(app)
    shape = win.project.shapes[-1]
    shape.label = "步骤 1"
    shape.label_font_family = "Microsoft YaHei"
    win._resync()
    pump(app)
    shape_item = win.scene.shape_items[shape.id]
    assert shape_item._has_label and not shape_item._label_path.isEmpty()
    assert shape_item._label_path.boundingRect().width() > 1.0

    win._create_arrow(p0.id, p1.id, "auto", "auto")
    pump(app)
    arrow = win.project.arrows[-1]
    arrow.label = "流向"
    arrow.label_font_family = "Microsoft YaHei"
    win._resync()
    pump(app)
    arrow_item = next(i for i in win.scene.arrow_items if i.settings.id == arrow.id)
    assert arrow_item._has_label and not arrow_item._label_path.isEmpty()

    loaded = Project.from_dict(win.project.to_dict())
    loaded_shape = next(s for s in loaded.shapes if s.id == shape.id)
    loaded_arrow = next(a for a in loaded.arrows if a.id == arrow.id)
    assert loaded_shape.label_font_family == "Microsoft YaHei"
    assert loaded_arrow.label_font_family == "Microsoft YaHei"
    old_project = Project.from_dict({
        "panels": [],
        "shapes": [{"kind": "rect", "label": "Legacy"}],
        "arrows": [{"label": "Legacy"}],
    })
    assert old_project.shapes[0].label_font_family == "Times New Roman"
    assert old_project.arrows[0].label_font_family == "Times New Roman"
    print("annotation font and Chinese label ok")

    # --- 5. Selecting an object reveals its inspector card ---
    def assert_revealed(widget, label):
        widget_top = widget.mapTo(
            win.inspector.widget(), widget.rect().topLeft()
        ).y()
        actual = win.inspector.verticalScrollBar().value()
        assert actual - 2 <= widget_top <= actual + 120, (
            label, widget_top, actual
        )

    win.inspector.verticalScrollBar().setValue(0)
    win._select_scene_shape(shape.id)
    pump(app, 5)
    assert_revealed(win.inspector.shape_kind, "shape")

    win.inspector.verticalScrollBar().setValue(0)
    win._select_scene_panel(p0.id)
    pump(app, 5)
    assert_revealed(win.inspector.panel_section, "panel")

    win.inspector.verticalScrollBar().setValue(0)
    win._select_scene_arrow(arrow.id)
    pump(app, 5)
    assert_revealed(win.inspector.arrow_section, "arrow")
    print("inspector auto reveal ok")

    # --- 6. Dialogs and main window fit a small/high-DPI screen ---
    original_available = theme.available_size
    theme.available_size = lambda *args: (1093, 614)
    small_windows = []
    try:
        small = MainWindow()
        small_windows.append(small)
        help_dialog = HelpDialog()
        about = AboutDialog()
        preview = PreviewDialog(small.scene, "", "")
        crop = CropDialog(win.images[p0.id], None)
        small_windows.extend([help_dialog, about, preview, crop])
        pump(app)
        assert small.width() <= 1093 and small.height() <= 614, (small.width(), small.height())
        assert small.undo_btn.text() == "↶"
        assert small.fit_btn.text() == "适应"
        assert not small.zoom_label.isVisible()
        assert help_dialog.width() <= 1093 and help_dialog.height() <= 614
        assert about.width() <= 1093 and about.height() <= 614
        assert preview.width() <= 1093 and preview.height() <= 614
        assert crop.width() <= 1093 and crop.height() <= 614
        assert small.minimumHeight() <= 614
    finally:
        theme.available_size = original_available
        for window in small_windows:
            if hasattr(window, "_dirty"):
                window._dirty = False
            window.close()
    print("small-screen sizing ok")

    win._dirty = False
    win.close()
    print("regression 1.0.1 ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
