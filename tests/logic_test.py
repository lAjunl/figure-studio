"""Logic checks: reorder, swap, arrows, caption title, transparency."""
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
from app.layout import effective_mode, layout_panels  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.models import LayoutSettings, Panel  # noqa: E402
from smoke_test import CAPTIONS, make_samples  # noqa: E402


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    font = QFont(theme.ui_font_family())
    font.setPointSizeF(10)
    app.setFont(font)
    app.setStyleSheet(theme.stylesheet())

    win = MainWindow()
    win.show()
    app.processEvents()
    win._add_paths(make_samples())
    app.processEvents()

    assert win.auto_btn.isEnabled(), "compose must work without captions"
    assert not win.preview_btn.isEnabled(), "preview still needs a composed figure"

    # Typing into the inspector must update the model; captions stay optional.
    win.panel_list.select_panel(win.project.panels[0].id)
    app.processEvents()
    win.inspector.panel_caption.setPlainText(CAPTIONS[0])
    app.processEvents()
    assert win.project.panels[0].caption == CAPTIONS[0]
    assert win.auto_btn.isEnabled()

    for panel, caption in zip(win.project.panels[1:], CAPTIONS[1:]):
        panel.caption = caption
    win._refresh_list()
    win._refresh_gate()
    assert win.auto_btn.isEnabled()
    win.auto_compose()
    app.processEvents()

    # Reorder through the list callback.
    original = [p.id for p in win.project.panels]
    reversed_ids = list(reversed(original))
    win._on_list_order(reversed_ids)
    app.processEvents()
    assert [p.id for p in win.project.panels] == reversed_ids
    markers = [win.scene.panel_items[i].label_text for i in reversed_ids]
    assert markers == ["(a)", "(b)", "(c)", "(d)", "(e)"], markers

    # Canvas swap.
    a, b = win.project.panels[0].id, win.project.panels[3].id
    win._on_canvas_swap(a, b)
    assert win.project.panels[0].id == b and win.project.panels[3].id == a

    # Arrow add/remove through the UI path.
    win._add_arrow(win.project.panels[0].id, win.project.panels[2].id)
    assert len(win.project.arrows) == 1
    win._remove_arrow(win.project.arrows[0].id)
    assert len(win.project.arrows) == 0

    # Caption title punctuation.
    win.project.caption.title = "Why membranes matter?"
    text = win.project.caption_text()
    assert "Why membranes matter? (a)" in text, text
    assert "?." not in text

    # Transparent render has alpha in the area outside the figure.
    padded = win.scene.content_rect().adjusted(-5, -5, 5, 5)
    image = exporter.render_image(win.scene, padded, dpi=150, transparent=True)
    assert image.hasAlphaChannel()
    assert image.pixelColor(0, 0).alpha() == 0

    # Layout-mode regression: wide journal panels fit a page horizontally,
    # so auto must NOT stack them one per row.
    aspects = [4.209, 1.185, 4.131, 2.048, 2.074]
    wide = [Panel(width_px=int(1000 * a), height_px=1000) for a in aspects]
    settings = LayoutSettings(canvas_width_mm=180, gap_mm=4, margin_mm=0)
    assert effective_mode(wide, settings) == "smart"
    smart = layout_panels(wide, settings)
    assert max(r.y + r.h for r in smart) < 140, "auto layout should fit the page"

    settings.mode = "vertical"
    vertical = layout_panels(wide, settings)
    assert abs(vertical[1].w - 100.7) < 0.2, vertical[1].w   # tall panel narrowed
    assert abs(vertical[1].x - 39.7) < 0.2                    # and centred
    assert abs(vertical[0].w - 180.0) < 0.1                   # wide panels full width

    settings.mode = "auto"
    assert effective_mode(wide, settings) == "smart"           # auto is unchanged

    # Fit / compose sanity.
    rect = win.scene.content_rect()
    assert 170 < rect.width() < 215, rect.width()
    print("logic ok; figure", round(rect.width(), 1), "x", round(rect.height(), 1), "mm")

    win._dirty = False
    win.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
