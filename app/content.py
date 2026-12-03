"""Cheap, general image-content hints used by the layout engine.

The classifier is deliberately conservative: it only needs to tell a
schematic/illustration apart from a chart/plot, so that wide colourful
illustrations can be given their own larger slot.  Everything can be
overridden per panel in the inspector.
"""
from __future__ import annotations

import math

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from .models import Panel

KIND_LABELS = {
    "chart": "图表",
    "schematic": "示意图",
    "photo": "照片",
}


def image_metrics(image: QImage) -> dict[str, float]:
    if image.isNull():
        return {"white": 0.0, "color": 0.0, "dark": 0.0}
    width = min(192, max(1, image.width()))
    scaled = image.scaledToWidth(width, Qt.SmoothTransformation).convertToFormat(
        QImage.Format_RGB888
    )
    w, h = scaled.width(), scaled.height()
    row_bytes = w * 3
    stride = scaled.bytesPerLine()
    data = bytes(scaled.constBits())

    total = white = colorful = nonwhite = dark = 0
    step = 2
    for y in range(0, h, step):
        row = data[y * stride:y * stride + row_bytes]
        for x in range(0, w, step):
            i = x * 3
            r, g, b = row[i], row[i + 1], row[i + 2]
            mn, mx = min(r, g, b), max(r, g, b)
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            total += 1
            if mn > 240:
                white += 1
            else:
                nonwhite += 1
                if mx - mn > 40:
                    colorful += 1
            if lum < 90:
                dark += 1
    return {
        "white": white / max(1, total),
        "color": colorful / max(1, nonwhite),
        "dark": dark / max(1, total),
    }


def analyze_image(image: QImage) -> str:
    m = image_metrics(image)
    if m["white"] < 0.35 and m["color"] > 0.45:
        return "photo"
    # Illustrations have large coloured fields and very little black
    # text/axis ink; charts have axes/labels and therefore more dark pixels.
    if m["dark"] < 0.008 and m["color"] > 0.5:
        return "schematic"
    return "chart"


def resolve_kind(panel: Panel) -> str:
    if panel.content_kind in ("chart", "schematic", "photo"):
        return panel.content_kind
    return panel.detected_kind or "chart"


def panel_weight(panel: Panel) -> float:
    base = math.sqrt(panel.effective_width_px * panel.effective_height_px)
    multiplier = {"schematic": 1.30, "photo": 1.15, "chart": 1.0}[resolve_kind(panel)]
    if panel.layout_weight > 0:
        multiplier *= panel.layout_weight
    return base * multiplier


def width_share_weight(panel: Panel) -> float:
    return math.sqrt(max(1.0, panel_weight(panel)))


def content_capable(panels: list[Panel]) -> bool:
    if len(panels) < 3:
        return False
    kinds = [resolve_kind(p) for p in panels]
    return "schematic" in kinds and any(k != "schematic" for k in kinds)
