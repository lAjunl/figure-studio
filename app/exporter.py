"""Raster and vector export from the same scene used for preview."""
from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, QSize, QSizeF, Qt
from PySide6.QtGui import QColor, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter
from PySide6.QtSvg import QSvgGenerator

from .canvas import FigureScene

MM_PER_INCH = 25.4


def _dpi_metadata(image: QImage, dpi: int) -> None:
    per_m = int(round(dpi / 0.0254))
    image.setDotsPerMeterX(per_m)
    image.setDotsPerMeterY(per_m)


def render_image(scene: FigureScene, rect: QRectF | None = None, dpi: int = 300, transparent: bool = False) -> QImage:
    if rect is None:
        rect = scene.content_rect()
    width = max(1, int(math.ceil(rect.width() / MM_PER_INCH * dpi)))
    height = max(1, int(math.ceil(rect.height() / MM_PER_INCH * dpi)))
    image = QImage(width, height, QImage.Format_ARGB32)
    image.fill(Qt.transparent if transparent else QColor("#FFFFFF"))
    _dpi_metadata(image, dpi)

    selected = list(scene.selectedItems())
    scene.clearSelection()
    scene.exporting = True
    try:
        painter = QPainter(image)
        painter.setRenderHints(
            QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform
        )
        scene.render(painter, QRectF(0, 0, width, height), rect, Qt.IgnoreAspectRatio)
        painter.end()
    finally:
        scene.exporting = False
        for item in selected:
            item.setSelected(True)
    return image


def export_png(scene: FigureScene, path: str | Path, dpi: int = 300, transparent: bool = False) -> tuple[int, int, float, float]:
    rect = scene.content_rect()
    image = render_image(scene, rect, dpi, transparent)
    ok = image.save(str(path), "PNG")
    if not ok:
        raise IOError(f"无法写入 PNG：{path}")
    return image.width(), image.height(), rect.width(), rect.height()


def export_pdf(scene: FigureScene, path: str | Path, dpi: int = 300) -> tuple[float, float]:
    rect = scene.content_rect()
    selected = list(scene.selectedItems())
    scene.clearSelection()
    scene.exporting = True
    try:
        writer = QPdfWriter(str(path))
        writer.setResolution(dpi)
        writer.setPageSize(QPageSize(QSizeF(rect.width(), rect.height()), QPageSize.Millimeter))
        writer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Millimeter)
        writer.setTitle("Figure")

        painter = QPainter(writer)
        painter.setRenderHints(
            QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform
        )
        target = QRectF(0, 0, writer.width(), writer.height())
        scene.render(painter, target, rect, Qt.IgnoreAspectRatio)
        painter.end()
    finally:
        scene.exporting = False
        for item in selected:
            item.setSelected(True)
    return rect.width(), rect.height()


def export_tiff(
    scene: FigureScene,
    path: str | Path,
    dpi: int = 300,
    transparent: bool = False,
) -> tuple[int, int, float, float]:
    rect = scene.content_rect()
    image = render_image(scene, rect, dpi, transparent)
    ok = image.save(str(path), "TIFF")
    if not ok:
        raise IOError(f"无法写入 TIFF：{path}")
    return image.width(), image.height(), rect.width(), rect.height()


def export_svg(
    scene: FigureScene, path: str | Path, transparent: bool = False
) -> tuple[float, float]:
    rect = scene.content_rect()
    selected = list(scene.selectedItems())
    scene.clearSelection()
    scene.exporting = True
    try:
        dpi = 96
        width_px = max(1, int(math.ceil(rect.width() / MM_PER_INCH * dpi)))
        height_px = max(1, int(math.ceil(rect.height() / MM_PER_INCH * dpi)))

        generator = QSvgGenerator()
        generator.setFileName(str(path))
        generator.setResolution(dpi)
        generator.setSize(QSize(width_px, height_px))
        generator.setViewBox(QRectF(0, 0, width_px, height_px))
        generator.setTitle("Figure")

        painter = QPainter(generator)
        painter.setRenderHints(
            QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform
        )
        target = QRectF(0, 0, width_px, height_px)
        if not transparent:
            painter.fillRect(target, QColor("#FFFFFF"))
        scene.render(painter, target, rect, Qt.IgnoreAspectRatio)
        painter.end()
    finally:
        scene.exporting = False
        for item in selected:
            item.setSelected(True)
    return rect.width(), rect.height()


def export_caption_text(text: str, path: str | Path) -> None:
    Path(path).write_text(text, encoding="utf-8")
