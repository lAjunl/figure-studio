"""Figure Studio entry point."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from app import theme
from app.main_window import MainWindow
from app.version import APP_NAME, APP_VERSION, AUTHOR


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(AUTHOR)
    app.setStyle("Fusion")

    theme.ui_font_family()
    font = QFont(theme.ui_font_family())
    font.setPointSizeF(10.0)
    app.setFont(font)
    app.setStyleSheet(theme.stylesheet())

    window = MainWindow()
    if len(sys.argv) > 1:
        candidate = Path(sys.argv[1])
        if candidate.suffix.lower() == ".figureproj" and candidate.exists():
            window.load_project_file(candidate)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
