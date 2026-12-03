"""Verify arrow labels with editable font and box border."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(str(ROOT))

from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import exporter, theme  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from smoke_test import make_samples  # noqa: E402

CAPTIONS = [
    "First treatment condition.",
    "Second treatment condition.",
    "Third treatment condition.",
]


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
    win.inspector.gap_row.setValue(12.0, emit=True)
    win.inspector.vertical_row.setValue(85.0, emit=True)
    win.auto_compose()
    app.processEvents()

    win.project.border.enabled = True
    win.project.border.padding_mm = 0.5
    win._resync()

    win._add_arrow(win.project.panels[0].id, win.project.panels[1].id)
    app.processEvents()

    ins = win.inspector
    ins.arrow_label.setText("×2")
    ins.arrow_label_size.setValue(9.0)
    ins.arrow_label_bold.setChecked(True)
    ins.arrow_label_color.setColor("#0071E3")
    ins.arrow_label_bg.setColor("#FFFFFF")
    ins.arrow_label_border_style.setCurrentIndex(2)   # dashed
    ins.arrow_label_border_width.setValue(0.75)
    ins.arrow_label_border_color.setColor("#0071E3")
    ins.arrow_label_dy.setValue(-5.0, emit=True)
    ins.arrow_label_place.setCurrentIndex(
        ins.arrow_label_place.findData("above")
    )
    ins._on_arrow()
    app.processEvents()

    assert win.project.arrows[0].label == "×2"
    assert win.project.arrows[0].label_border_style == "dashed"
    assert abs(win.project.arrows[0].label_offset_y_mm + 5.0) < 0.01
    assert win.project.arrows[0].label_placement == "above"
    ins.arrow_label_place.setCurrentIndex(
        ins.arrow_label_place.findData("below")
    )
    ins._on_arrow()
    app.processEvents()
    assert win.project.arrows[0].label_placement == "below"

    win.grab().save(str(ROOT / "scratch" / "arrow_label_main.png"))
    ins.arrow_text_section.grab().save(str(ROOT / "scratch" / "arrow_label_card.png"))
    exporter.export_png(win.scene, ROOT / "scratch" / "arrow_label.png", dpi=300)
    print("arrow label demo ok")
    win._dirty = False
    win.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
