"""Crop dialog, non-destructive crop, manual frame adjustment, undo."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(str(ROOT))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QPainter  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import project_io, theme  # noqa: E402
from app.crop_dialog import CropDialog  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from smoke_test import make_samples  # noqa: E402


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    theme.ui_font_family()
    font = QFont(theme.ui_font_family())
    font.setPointSizeF(10)
    app.setFont(font)
    app.setStyleSheet(theme.stylesheet())

    # Synthetic image with a white border for auto-trim.
    image = QImage(400, 300, QImage.Format_ARGB32)
    image.fill(QColor("#FFFFFF"))
    painter = QPainter(image)
    painter.fillRect(100, 80, 200, 140, QColor("#222222"))
    painter.end()

    dialog = CropDialog(image, None)
    dialog.show()
    app.processEvents()
    dialog.view.auto_trim()
    app.processEvents()
    crop = dialog.view.crop_value()
    assert crop is not None
    x, y, w, h = crop
    assert 0.18 < x < 0.28, crop
    assert 0.20 < y < 0.30, crop
    assert 0.45 < w < 0.60, crop
    assert 0.42 < h < 0.55, crop
    dialog.view.set_ratio(1.0)
    px_w, px_h = dialog.view.crop_pixels()
    assert abs(px_w / px_h - 1.0) < 0.03, (px_w, px_h)
    dialog.view.set_crop([0.1, 0.1, 0.62, 0.72])
    app.processEvents()
    dialog.grab().save(str(ROOT / "scratch" / "crop_dialog.png"))
    dialog.close()

    # Apply to a panel in auto layout; crop changes effective aspect.
    win = MainWindow()
    win.resize(1440, 920)
    win.show()
    app.processEvents()
    win._add_paths(make_samples()[:3])
    app.processEvents()
    for panel, caption in zip(win.project.panels, ["A.", "B.", "C."]):
        panel.caption = caption
    win._refresh_list()
    win._refresh_gate()
    win.auto_compose()
    app.processEvents()

    panel = win.project.panels[0]
    aspect_before = panel.aspect
    win._apply_crop(panel.id, [0.1, 0.0, 0.5, 1.0])
    app.processEvents()
    assert abs(panel.aspect - aspect_before * 0.5) < 0.01, (panel.aspect, aspect_before)
    item = win.scene.panel_items[panel.id]
    assert item.crop == panel.crop_rect
    win.grab().save(str(ROOT / "scratch" / "crop_applied.png"))

    # Undo restores crop and aspect.
    win._undo()
    app.processEvents()
    panel = win.project.panels[0]
    assert panel.crop is None
    assert abs(panel.aspect - aspect_before) < 0.01

    # Manual mode with aspect locked: frame height follows the cropped aspect.
    win.inspector.mode_control.setCurrentIndex(4, emit=True)
    app.processEvents()
    win._select_scene_panel(panel.id)
    app.processEvents()
    win._apply_crop(panel.id, [0.0, 0.0, 0.5, 1.0])
    QTest.qWait(260)
    app.processEvents()
    assert panel.crop is not None
    expected_height = panel.manual_rect[2] / panel.aspect
    assert abs(panel.manual_rect[3] - expected_height) < 0.2, (
        panel.manual_rect, panel.aspect
    )
    win.grab().save(str(ROOT / "scratch" / "crop_manual.png"))

    # Crop survives a project round-trip.
    path = ROOT / "scratch" / "crop_test.figureproj"
    project_io.save_project(win.project, path)
    loaded = project_io.load_project(path)
    assert loaded.panels[0].crop is not None
    assert abs(loaded.panels[0].aspect - panel.aspect) < 0.01

    print("crop test ok; crop", crop, "aspect", round(panel.aspect, 3))
    win._dirty = False
    win.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
