"""Captions are optional: compose/export without them; partial captions skip gaps."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(str(ROOT))

from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import project_io, theme  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.models import Panel, Project  # noqa: E402
from app.preview import PreviewDialog  # noqa: E402
from smoke_test import make_samples  # noqa: E402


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
    app.processEvents()
    win._add_paths(make_samples()[:3])
    app.processEvents()

    # No captions at all: auto-compose and export are allowed, caption is empty.
    assert win.auto_btn.isEnabled()
    assert not win.preview_btn.isEnabled()
    assert not win.export_btn.isEnabled()
    assert win.inspector.png_btn.isEnabled() is False
    win.auto_compose()
    app.processEvents()
    assert win.composed
    assert win.preview_btn.isEnabled()
    assert win.export_btn.isEnabled()
    assert win.inspector.png_btn.isEnabled()
    assert win.project.caption_text() == ""
    assert "没有图注" in win.inspector.caption_preview.placeholderText()

    markers = win.project.markers()

    # Partial captions: only filled panels are emitted; empty ones are gaps.
    win.project.panels[0].caption = "First part."
    win.project.panels[2].caption = "Third part"
    win._refresh_caption()
    text = win.project.caption_text()
    assert f"Fig. 1. {markers[0]} First part" in text, text
    assert f"{markers[2]} Third part" in text, text
    assert markers[1] not in text, text

    # Title-only: a caption is generated from the title, without a bare prefix.
    win.project.panels[0].caption = ""
    win.project.panels[2].caption = ""
    win.project.caption.title = "Overview of the membrane"
    win._refresh_caption()
    assert win.project.caption_text() == "Fig. 1. Overview of the membrane."

    # Prefix alone is not a caption.
    win.project.caption.title = ""
    win._refresh_caption()
    assert win.project.caption_text() == ""
    assert not win.inspector.caption_copy_btn.isEnabled()

    # Copying an empty caption must not overwrite the clipboard.
    clipboard = QApplication.clipboard()
    clipboard.setText("sentinel")
    clipboard_ok = clipboard.text() == "sentinel"
    if clipboard_ok:
        win.copy_caption()
        assert clipboard.text() == "sentinel"

    win.project.panels[0].caption = "First part"
    win._refresh_caption()
    assert win.inspector.caption_copy_btn.isEnabled()
    if clipboard_ok:
        win.copy_caption()
        copied = clipboard.text()
        if "First part" not in copied:
            # Some Windows clipboard managers intermittently reject long or
            # spaced text; verify whether the platform clipboard itself failed
            # before treating this as a copy_caption defect.
            expected = win.project.caption_text()
            clipboard.setText(expected)
            if clipboard.text() == expected:
                raise AssertionError("copy_caption did not update clipboard")
            print("clipboard unavailable for caption text; copy check skipped")

    # Preview shows a placeholder and disables copy when there is no caption.
    dialog = PreviewDialog(win.scene, "", "test", win)
    assert "没有图注" in dialog.caption_edit.placeholderText()
    assert not dialog.copy_btn.isEnabled()
    dialog.close()
    dialog = PreviewDialog(win.scene, win.project.caption_text(), "test", win)
    assert dialog.copy_btn.isEnabled()
    dialog.close()

    # Composed state survives a project round-trip even with empty captions.
    win.project.panels[0].caption = ""
    win._refresh_caption()
    path = ROOT / "scratch" / "caption_optional.figureproj"
    assert win._write_project(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["composed"] is True
    loaded = project_io.load_project(path)
    assert loaded.composed is True

    win2 = MainWindow()
    win2.resize(1200, 800)
    win2.show()
    app.processEvents()
    assert win2.load_project_file(path)
    app.processEvents()
    assert win2.composed
    assert win2.preview_btn.isEnabled()
    assert win2.project.caption_text() == ""

    # Legacy files without the field fall back to "all captions filled".
    old = Project(panels=[Panel(caption="Done.")]).to_dict()
    old.pop("composed")
    assert Project.from_dict(old).composed is True
    old = Project(panels=[Panel(caption="")]).to_dict()
    old.pop("composed")
    assert Project.from_dict(old).composed is False

    win.grab().save(str(ROOT / "scratch" / "caption_optional.png"))
    print("optional caption ok; caption empty, partial markers", markers)

    win._dirty = False
    win2._dirty = False
    win.close()
    win2.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
