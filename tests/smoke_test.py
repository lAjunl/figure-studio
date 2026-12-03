"""Headless-ish smoke test: build a demo figure, screenshot it, export it."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import exporter, project_io, theme  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.models import ArrowSettings  # noqa: E402
from app.preview import PreviewDialog  # noqa: E402

SCRATCH = ROOT / "scratch"
SAMPLES = SCRATCH / "samples"

CAPTIONS = [
    "Surface morphology of the composite membrane.",
    "Water contact angle after plasma treatment.",
    "Flux and rejection as a function of operating pressure.",
    "Long-term stability over 120 h of continuous operation.",
    "Schematic of the proposed separation mechanism.",
]


def sample_specs():
    return [
        ((1600, 1200), "#DCEBFA", "#2F6FB0", "A"),
        ((1200, 1600), "#E4F2E2", "#3E7B45", "B"),
        ((2000, 900), "#FBE9DC", "#B06A2F", "C"),
        ((1000, 1000), "#EDE4F7", "#6B4FA0", "D"),
        ((1500, 1100), "#E0F2F1", "#2A7C77", "E"),
    ]


def make_samples() -> list[str]:
    SAMPLES.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, ((w, h), bg, fg, letter) in enumerate(sample_specs()):
        path = SAMPLES / f"panel_{letter}.png"
        if not path.exists():
            img = Image.new("RGB", (w, h), bg)
            draw = ImageDraw.Draw(img)
            # fake axes
            draw.line([(w * 0.14, h * 0.12), (w * 0.14, h * 0.82)], fill=fg, width=max(3, w // 220))
            draw.line([(w * 0.14, h * 0.82), (w * 0.88, h * 0.82)], fill=fg, width=max(3, w // 220))
            for k in range(4):
                x = w * (0.30 + 0.16 * k)
                top = h * (0.60 - 0.09 * k)
                draw.rectangle([x - w * 0.035, top, x + w * 0.035, h * 0.82], fill=fg)
            font = ImageFont.load_default(size=int(min(w, h) * 0.16))
            draw.text((w * 0.20, h * 0.18), letter, fill=fg, font=font)
            img.save(path)
        paths.append(str(path))
    return paths


def main() -> int:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    paths = make_samples()

    app = QApplication(sys.argv)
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

    win._add_paths(paths)
    app.processEvents()
    assert len(win.project.panels) == 5, len(win.project.panels)

    for panel, caption in zip(win.project.panels, CAPTIONS):
        panel.caption = caption
    win._refresh_list()
    win._refresh_gate()
    win._refresh_caption()
    assert win.auto_btn.isEnabled(), "auto compose should be available with captions"

    win.inspector.gap_row.setValue(8.0, emit=True)
    win.auto_compose()
    app.processEvents()
    assert win.composed

    # Show dashed borders, an arrow, and select a panel for the screenshot.
    win.project.border.enabled = True
    win.project.border.padding_mm = 0.4
    win.project.arrows.append(
        ArrowSettings(
            from_panel=win.project.panels[1].id,
            to_panel=win.project.panels[3].id,
            style="curve",
            curvature=0.18,
        )
    )
    win.inspector.refresh_arrows(win.project)
    win._resync()
    win._select_scene_panel(win.project.panels[1].id)
    app.processEvents()

    shot = SCRATCH / "main.png"
    win.grab().save(str(shot))
    print("screenshot:", shot)

    # Preview dialog screenshot.
    dialog = PreviewDialog(win.scene, win.project.caption_text(), "预览检查", win)
    dialog.resize(1180, 850)
    dialog.show()
    app.processEvents()
    dialog.view.fit_window()
    app.processEvents()
    preview_shot = SCRATCH / "preview.png"
    dialog.grab().save(str(preview_shot))
    print("preview:", preview_shot)
    dialog.close()

    # Exports.
    png_path = SCRATCH / "figure.png"
    pdf_path = SCRATCH / "figure.pdf"
    exporter.export_png(win.scene, png_path, dpi=300)
    exporter.export_pdf(win.scene, pdf_path, dpi=300)
    print("png bytes:", png_path.stat().st_size)
    print("pdf bytes:", pdf_path.stat().st_size)
    assert png_path.stat().st_size > 20000
    assert pdf_path.stat().st_size > 5000

    # Project round-trip.
    proj_path = SCRATCH / "demo.figureproj"
    project_io.save_project(win.project, proj_path)
    loaded = project_io.load_project(proj_path)
    assert len(loaded.panels) == 5
    assert len(loaded.arrows) == 1
    assert loaded.caption_text().startswith("Fig. 1.")
    print("caption:", loaded.caption_text())
    print("project assets:", len(list((SCRATCH / "demo_assets").glob("*"))))

    # Size report.
    rect = win.scene.content_rect()
    print(f"figure size: {rect.width():.1f} x {rect.height():.1f} mm")
    print(f"panels: {[round(p.w,1) for p in win._rects]} widths")
    print(f"heights: {[round(p.h,1) for p in win._rects]}")

    win._dirty = False
    win.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
