"""Verify the per-row delete affordance in the left panel list."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(str(ROOT))

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from app import theme  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.panel_list import trash_rect_for  # noqa: E402
from smoke_test import CAPTIONS, make_samples  # noqa: E402


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    theme.ui_font_family()
    font = QFont(theme.ui_font_family())
    font.setPointSizeF(10)
    app.setFont(font)
    app.setStyleSheet(theme.stylesheet())

    win = MainWindow()
    win.show()
    app.processEvents()
    win._add_paths(make_samples()[:3])
    app.processEvents()
    for panel, caption in zip(win.project.panels, CAPTIONS):
        panel.caption = caption
    win._refresh_list()
    win._refresh_gate()
    win.auto_compose()
    app.processEvents()

    target = win.project.panels[1]
    item = next(
        win.panel_list.item(i) for i in range(win.panel_list.count())
        if win.panel_list.item(i).data(Qt.UserRole) == target.id
    )
    row = QRectF(win.panel_list.visualItemRect(item))
    point = trash_rect_for(row).center().toPoint()

    with patch("app.main_window.QMessageBox.question", return_value=QMessageBox.Yes):
        QTest.mouseClick(win.panel_list.viewport(), Qt.LeftButton, Qt.NoModifier, point)
    app.processEvents()

    assert len(win.project.panels) == 2, len(win.project.panels)
    assert target.id not in win.images
    assert target.id not in win.scene.panel_items
    print("left delete ok; remaining", len(win.project.panels))
    win._dirty = False
    win.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
