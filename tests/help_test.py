"""Help/About dialogs: content, navigation, metadata and menu wiring."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(str(ROOT))

from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from app import theme  # noqa: E402
from app.help_dialog import (  # noqa: E402
    HELP_HTML, HELP_SECTIONS, AboutDialog, HelpDialog,
)
from app.main_window import MainWindow  # noqa: E402
from app.version import (  # noqa: E402
    APP_NAME, APP_VERSION, AUTHOR, ISSUES_URL, REPO_URL,
)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    font = QFont(theme.ui_font_family())
    font.setPointSizeF(10)
    app.setFont(font)
    app.setStyleSheet(theme.stylesheet())

    assert len(HELP_SECTIONS) >= 10
    anchors = [a for a, _, _ in HELP_SECTIONS]
    assert len(anchors) == len(set(anchors))
    assert "快速开始" in HELP_HTML and "常见问题" in HELP_HTML
    assert AUTHOR in HELP_HTML and REPO_URL in HELP_HTML
    assert "{issues}" not in HELP_HTML and "{repo}" not in HELP_HTML

    help_dialog = HelpDialog()
    help_dialog.show()
    app.processEvents()
    assert help_dialog.nav.count() == len(HELP_SECTIONS)
    assert help_dialog.browser.toPlainText().strip()
    help_dialog.nav.setCurrentRow(4)
    app.processEvents()
    assert help_dialog.nav.currentRow() == 4
    help_dialog.grab().save(str(ROOT / "scratch" / "help_dialog.png"))

    about = AboutDialog()
    about.show()
    app.processEvents()
    text = " ".join(label.text() for label in about.findChildren(QLabel))
    assert APP_NAME in text
    assert APP_VERSION in text
    assert AUTHOR in text
    assert REPO_URL in text
    about.grab().save(str(ROOT / "scratch" / "about_dialog.png"))

    win = MainWindow()
    win.resize(1440, 920)
    win.show()
    app.processEvents()
    help_menu = next(
        action.menu() for action in win.menuBar().actions()
        if action.text() == "帮助"
    )
    actions = {action.text(): action for action in help_menu.actions()}
    assert "使用帮助" in actions
    assert actions["使用帮助"].shortcut().toString() == "F1"
    assert "GitHub 项目主页" in actions
    assert "报告问题" in actions
    assert "关于 Figure Studio" in actions
    assert ISSUES_URL.endswith("/issues")

    win._dirty = False
    win.close()
    help_dialog.close()
    about.close()
    print("help ok; sections", len(HELP_SECTIONS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
