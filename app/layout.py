"""Panel layout: smart equal-height rows (DP), grid, and a draft stack."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .content import content_capable, panel_weight, resolve_kind
from .models import LayoutSettings, Panel


@dataclass
class Rect:
    x: float
    y: float
    w: float
    h: float
    fit: str = "fill"      # fill | contain | cover


def _row_height(aspects: list[float], width: float, gap: float) -> float:
    total = sum(aspects)
    if total <= 0:
        return 0.0
    return (width - gap * (len(aspects) - 1)) / total


def _row_cost(h: float, target: float, count: int, settings: LayoutSettings) -> float:
    if h <= 0:
        return 1e9
    cost = math.log(max(h, 1e-6) / max(target, 1e-6)) ** 2
    if h < settings.min_row_height_mm:
        cost += 6.0 + 10.0 * ((settings.min_row_height_mm - h) / settings.min_row_height_mm) ** 2
    if h > settings.max_row_height_mm:
        cost += 6.0 + 10.0 * ((h - settings.max_row_height_mm) / settings.max_row_height_mm) ** 2
    # Mildly prefer rows with more than one panel when the height is otherwise equal.
    cost *= 1.0 + 0.01 * max(0, count - 1)
    return cost


def _smart_block(aspects: list[float], settings: LayoutSettings) -> list[tuple[int, int, float]]:
    """Return (start, end_exclusive, row_height) for one unbroken block."""
    n = len(aspects)
    width = settings.canvas_width_mm
    gap = settings.gap_mm
    if n == 0 or width <= 0:
        return []

    target_per_row = max(1, math.ceil(math.sqrt(n)))
    target_per_row = min(target_per_row, settings.max_per_row, n)
    mean_aspect = sum(aspects) / n
    target_height = width / max(1e-6, target_per_row * mean_aspect)

    inf = 1e18
    best = [inf] * (n + 1)
    prev = [-1] * (n + 1)
    best[0] = 0.0

    for end in range(1, n + 1):
        for start in range(end - 1, -1, -1):
            count = end - start
            if count > settings.max_per_row:
                break
            h = _row_height(aspects[start:end], width, gap)
            cost = _row_cost(h, target_height, count, settings)
            total = best[start] + cost
            if total < best[end]:
                best[end] = total
                prev[end] = start

    rows: list[tuple[int, int, float]] = []
    cur = n
    while cur > 0:
        start = prev[cur]
        if start < 0:
            start = 0
        h = _row_height(aspects[start:cur], width, gap)
        rows.append((start, cur, h))
        cur = start
    rows.reverse()
    return rows


def _smart_layout(panels: list[Panel], settings: LayoutSettings) -> list[Rect]:
    width = settings.canvas_width_mm
    gap = settings.gap_mm
    aspects = [max(0.05, p.aspect) for p in panels]

    # Forced row breaks split the problem into independent blocks.
    blocks: list[tuple[int, int]] = []
    start = 0
    for i, panel in enumerate(panels):
        if i > start and panel.break_before:
            blocks.append((start, i))
            start = i
    blocks.append((start, len(panels)))

    rects: list[Rect] = []
    y = 0.0
    for b_start, b_end in blocks:
        block_aspects = aspects[b_start:b_end]
        rows = _smart_block(block_aspects, settings)
        for r_start, r_end, h in rows:
            row_aspects = block_aspects[r_start:r_end]
            x = 0.0
            for k, r in enumerate(row_aspects):
                w = h * r
                rects.append(Rect(x, y, w, h, "fill"))
                if k < len(row_aspects) - 1:
                    x += w + gap
            y += h + gap
    if rects:
        # remove trailing gap
        y -= gap
    return rects


def _grid_layout(panels: list[Panel], settings: LayoutSettings) -> list[Rect]:
    n = len(panels)
    if n == 0:
        return []
    width = settings.canvas_width_mm
    gap = settings.gap_mm
    cols = max(1, settings.grid_cols)
    rows = max(1, settings.grid_rows)
    if rows * cols < n:
        rows = math.ceil(n / cols)
    cell_w = (width - gap * (cols - 1)) / cols
    mean_aspect = sum(max(0.05, p.aspect) for p in panels) / n
    if settings.grid_cell_height_mm > 0:
        cell_h = settings.grid_cell_height_mm
    else:
        cell_h = cell_w / max(0.2, mean_aspect)
    cell_h = max(15.0, min(cell_h, 260.0))

    rects: list[Rect] = []
    y = 0.0
    for row in range(rows):
        count = min(cols, n - row * cols)
        if count <= 0:
            break
        row_width = count * cell_w + gap * (count - 1)
        x = (width - row_width) / 2.0
        for _ in range(count):
            rects.append(Rect(x, y, cell_w, cell_h, settings.grid_fit))
            x += cell_w + gap
        y += cell_h + gap
    return rects


def _layout_height(rects: list[Rect]) -> float:
    if not rects:
        return 0.0
    return max(r.y + r.h for r in rects)


def effective_mode(panels: list[Panel], settings: LayoutSettings) -> str:
    """Resolve ``auto``: content-aware mosaic, else a one-page horizontal layout."""
    if settings.mode in ("smart", "vertical", "grid", "stack", "content", "manual"):
        return settings.mode
    if not panels:
        return "smart"

    limit = max(100.0, min(400.0, settings.auto_max_height_mm))
    if content_capable(panels):
        content = _content_layout(panels, settings)
        if content is not None and _layout_height(content) <= limit:
            return "content"

    smart = _smart_layout(panels, settings)
    vertical = _vertical_layout(panels, settings)
    smart_h = _layout_height(smart)
    vertical_h = _layout_height(vertical)
    min_w = min((r.w for r in smart), default=0.0)

    smart_fits = smart_h <= limit
    vertical_fits = vertical_h <= limit

    if smart_fits and min_w >= 28.0:
        return "smart"
    if smart_fits and not vertical_fits:
        return "smart"
    if vertical_fits and not smart_fits:
        return "vertical"
    if smart_fits and vertical_fits:
        # Both fit the page: horizontal unless a panel became unreadably narrow.
        return "vertical" if min_w < 28.0 else "smart"
    return "smart" if smart_h <= vertical_h else "vertical"


def _vertical_layout(panels: list[Panel], settings: LayoutSettings) -> list[Rect]:
    width = settings.canvas_width_mm
    gap = settings.gap_mm
    max_h = max(20.0, min(300.0, settings.vertical_max_height_mm))
    rects: list[Rect] = []
    y = 0.0
    for panel in panels:
        aspect = max(0.05, panel.aspect)
        w = min(width, max_h * aspect)
        h = w / aspect
        x = (width - w) / 2.0
        rects.append(Rect(x, y, w, h, "fill"))
        y += h + gap
    return rects


def _row_band(
    panels: list[Panel],
    indices: list[int],
    y: float,
    settings: LayoutSettings,
    rects: list[Rect | None],
) -> float:
    """Place a group side by side at one common height, filling the width."""
    if not indices:
        return 0.0
    width = settings.canvas_width_mm
    gap = settings.gap_mm
    available = width - gap * (len(indices) - 1)
    total_aspect = sum(max(0.05, panels[i].aspect) for i in indices)
    band_height = available / max(1e-6, total_aspect)
    x = 0.0
    for index in indices:
        panel_width = band_height * max(0.05, panels[index].aspect)
        rects[index] = Rect(x, y, panel_width, band_height, "fill")
        x += panel_width + gap
    return band_height


def _content_parts(panels: list[Panel]) -> tuple[list[int], list[int]] | None:
    n = len(panels)
    if n < 3:
        return None
    kinds = [resolve_kind(p) for p in panels]
    schematics = [i for i, kind in enumerate(kinds) if kind == "schematic"]
    others = [i for i, kind in enumerate(kinds) if kind != "schematic"]
    if not schematics or not others:
        return None
    hero_schematic = schematics[0]
    # A 3:1+ illustration is normally a banner and works better in the
    # horizontal flow layout; keep the hero treatment for more compact art.
    if panels[hero_schematic].aspect >= 3.0:
        return None
    hero_chart = max(others, key=lambda i: panel_weight(panels[i]))
    hero = [hero_chart, hero_schematic]
    rest = [i for i in range(n) if i not in hero]
    return hero, rest


def content_order(panels: list[Panel]) -> list[Panel]:
    """Reading order implied by the content-aware layout."""
    parts = _content_parts(panels)
    if parts is None:
        return list(panels)
    hero, rest = parts
    return [panels[i] for i in hero + rest]


def _content_layout(panels: list[Panel], settings: LayoutSettings) -> list[Rect] | None:
    """Hero band (largest chart + first schematic) then chart rows."""
    parts = _content_parts(panels)
    if parts is None:
        return None
    n = len(panels)
    hero, rest = parts

    rects: list[Rect | None] = [None] * n
    gap = settings.gap_mm
    y = 0.0
    band_height = _row_band(panels, hero, y, settings, rects)
    y += band_height + gap

    max_per_row = max(1, settings.max_per_row)
    count = len(rest)
    rows = max(1, math.ceil(count / max_per_row))
    base = count // rows
    extra = count % rows
    pos = 0
    for row in range(rows):
        size = base + (1 if row < extra else 0)
        chunk = rest[pos:pos + size]
        pos += size
        if not chunk:
            continue
        band_height = _row_band(panels, chunk, y, settings, rects)
        y += band_height + gap

    if any(r is None for r in rects):
        return None
    return [r for r in rects if r is not None]


def _manual_layout(panels: list[Panel], settings: LayoutSettings) -> list[Rect]:
    width = settings.canvas_width_mm
    gap = settings.gap_mm
    rects: list[Rect] = []
    lowest = 0.0
    for panel in panels:
        aspect = max(0.05, panel.aspect)
        if panel.manual_rect and len(panel.manual_rect) == 4:
            x, y, w, h = (float(v) for v in panel.manual_rect)
        else:
            w = width
            h = w / aspect
            x = 0.0
            y = lowest + gap if rects else 0.0
        w = max(5.0, min(w, width))
        x = max(0.0, min(x, width - w))
        y = max(0.0, y)
        h = max(5.0, h)
        if abs(w / h - aspect) < 0.02:
            fit = "fill"
        else:
            fit = panel.fit_mode if panel.fit_mode in ("contain", "cover") else "contain"
        rects.append(Rect(x, y, w, h, fit))
        lowest = max(lowest, y + h)
    return rects


def _stack_layout(panels: list[Panel], settings: LayoutSettings) -> list[Rect]:
    width = settings.canvas_width_mm
    gap = settings.gap_mm
    rects: list[Rect] = []
    y = 0.0
    for panel in panels:
        aspect = max(0.05, panel.aspect)
        h = min(72.0, width / aspect)
        w = h * aspect
        x = max(0.0, (width - w) / 2.0)
        rects.append(Rect(x, y, w, h, "fill"))
        y += h + gap
    return rects


def layout_panels(panels: list[Panel], settings: LayoutSettings) -> list[Rect]:
    if not panels:
        return []
    mode = effective_mode(panels, settings)
    if mode == "grid":
        return _grid_layout(panels, settings)
    if mode == "vertical":
        return _vertical_layout(panels, settings)
    if mode == "stack":
        return _stack_layout(panels, settings)
    if mode == "content":
        content = _content_layout(panels, settings)
        return content if content is not None else _smart_layout(panels, settings)
    if mode == "manual":
        return _manual_layout(panels, settings)
    return _smart_layout(panels, settings)


def content_size(rects: list[Rect], margin: float) -> tuple[float, float]:
    if not rects:
        return 0.0, 0.0
    right = max(r.x + r.w for r in rects) + margin * 2
    bottom = max(r.y + r.h for r in rects) + margin * 2
    return right, bottom
