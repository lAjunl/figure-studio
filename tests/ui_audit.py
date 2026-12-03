"""Capture the main UI states for visual QA."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(str(ROOT))

from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import theme  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.models import ArrowSettings  # noqa: E402
from smoke_test import CAPTIONS, make_samples  # noqa: E402

SCRATCH = ROOT / "scratch"


def build_app():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    theme.ui_font_family()
    font = QFont(theme.ui_font_family())
    font.setPointSizeF(10)
    app.setFont(font)
    app.setStyleSheet(theme.stylesheet())
    return app


def main() -> int:
    app = build_app()
    paths = make_samples()

    win = MainWindow()
    win.resize(1440, 920)
    win.show()
    app.processEvents()

    win._add_paths(paths)
    app.processEvents()
    win.grab().save(str(SCRATCH / "state_draft_no_captions.png"))

    for panel, caption in zip(win.project.panels, CAPTIONS):
        panel.caption = caption
    win._refresh_list()
    win._refresh_gate()
    win.inspector.gap_row.setValue(8.0, emit=True)
    win.auto_compose()
    app.processEvents()

    win.project.border.enabled = True
    win.project.border.padding_mm = 0.4
    win.project.arrows.append(
        ArrowSettings(
            from_panel=win.project.panels[1].id,
            to_panel=win.project.panels[3].id,
            style="curve",
        )
    )
    win.inspector.refresh_arrows(win.project)
    win._resync()
    bar = win.inspector.verticalScrollBar()
    bar.setValue(int(bar.maximum() * 0.55))
    app.processEvents()
    win.grab().save(str(SCRATCH / "state_inspector_arrows.png"))
    bar.setValue(100000)
    app.processEvents()
    win.grab().save(str(SCRATCH / "state_inspector_bottom.png"))

    win.inspector.verticalScrollBar().setValue(0)
    win.inspector.mode_control.setCurrentIndex(3, emit=True)
    app.processEvents()
    win.grab().save(str(SCRATCH / "state_grid.png"))
    win._dirty = False
    win.close()

    empty = MainWindow()
    empty.resize(1440, 920)
    empty.show()
    app.processEvents()
    empty.grab().save(str(SCRATCH / "state_empty.png"))
    empty._dirty = False
    empty.close()

    print("audit screenshots written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
