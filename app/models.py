"""Data model for Figure Studio.

Everything here is plain data so it can be serialised to JSON and rendered by
the canvas layer.  Coordinates are millimetres throughout.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field, fields, asdict
from typing import Any


# ---------------------------------------------------------------------------
# Label numbering
# ---------------------------------------------------------------------------

def _letters(n: int) -> str:
    """0 -> a, 25 -> z, 26 -> aa ..."""
    n = max(0, n)
    out = ""
    while True:
        out = chr(ord("a") + n % 26) + out
        n = n // 26 - 1
        if n < 0:
            break
    return out


def label_for(index: int, fmt: str = "paren_lower") -> str:
    """Return the panel marker for the zero-based ``index``."""
    letter = _letters(index)
    if fmt == "lower":
        return letter
    if fmt == "upper":
        return letter.upper()
    if fmt == "paren_upper":
        return f"({letter.upper()})"
    if fmt == "number":
        return str(index + 1)
    if fmt == "paren_number":
        return f"({index + 1})"
    return f"({letter})"


LABEL_FORMAT_OPTIONS = [
    ("(a)  小写括号", "paren_lower"),
    ("a  小写", "lower"),
    ("(A)  大写括号", "paren_upper"),
    ("A  大写", "upper"),
    ("(1)  数字括号", "paren_number"),
    ("1  数字", "number"),
]

LABEL_POSITION_OPTIONS = [
    ("图内左上", "inside"),
    ("图内右上", "inside_tr"),
    ("图内左下", "inside_bl"),
    ("图内右下", "inside_br"),
    ("图外上方", "outside"),
    ("图外左侧", "outside_left"),
]


# ---------------------------------------------------------------------------
# Settings groups
# ---------------------------------------------------------------------------

@dataclass
class LabelSettings:
    enabled: bool = True
    font_family: str = "Times New Roman"
    size_pt: float = 9.0
    bold: bool = True
    italic: bool = False
    color: str = "#000000"
    position: str = "inside"          # inside | outside
    offset_x_mm: float = 1.6
    offset_y_mm: float = 1.6
    halo: bool = True
    halo_color: str = "#FFFFFF"
    halo_width_mm: float = 0.35
    fmt: str = "paren_lower"
    bg_enabled: bool = False
    bg_color: str = "#FFFFFF"
    bg_padding_mm: float = 0.7
    bg_radius_mm: float = 0.6


@dataclass
class BorderSettings:
    enabled: bool = False
    color: str = "#000000"
    width_pt: float = 0.75
    dashed: bool = True
    dash_mm: float = 2.0
    gap_mm: float = 1.0
    radius_mm: float = 0.0
    padding_mm: float = 0.0


@dataclass
class LayoutSettings:
    canvas_width_mm: float = 180.0
    margin_mm: float = 0.0
    gap_mm: float = 3.0
    mode: str = "auto"                # auto | smart | vertical | grid | stack
    max_per_row: int = 4
    min_row_height_mm: float = 24.0
    max_row_height_mm: float = 120.0
    vertical_max_height_mm: float = 85.0
    auto_max_height_mm: float = 245.0
    grid_rows: int = 2
    grid_cols: int = 2
    grid_fit: str = "contain"         # contain | cover
    grid_cell_height_mm: float = 0.0  # 0 -> derive from mean aspect
    smart_guides: bool = True         # align/space guides while dragging panels
    allow_overlap: bool = False       # allow inset/overlapping panels in manual mode


@dataclass
class CaptionSettings:
    language: str = "en"
    prefix: str = "Fig. 1."
    title: str = ""
    separator: str = "; "
    trailing_period: bool = True


@dataclass
class ArrowSettings:
    """One connector between two panels (or free points)."""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    from_panel: str = ""
    to_panel: str = ""
    from_side: str = "auto"           # auto | left | right | top | bottom
    to_side: str = "auto"
    from_t: float = 0.5               # 0..1 along the chosen side
    to_t: float = 0.5
    style: str = "straight"           # straight | curve | elbow | callout
    curvature: float = 0.25
    waypoints: list[list[float]] = field(default_factory=list)  # [[x_mm, y_mm], ...] content coords
    roi_rect: list[float] = field(default_factory=lambda: [0.35, 0.35, 0.3, 0.3])  # normalized [x,y,w,h] on from_panel
    avoid_obstacles: bool = True
    line_hop: bool = True
    hop_radius_mm: float = 2.0
    color: str = "#1D1D1F"
    width_pt: float = 1.0
    dashed: bool = False
    head_style: str = "triangle"      # triangle | open | stealth | bar | dot | none
    head_size_mm: float = 2.6
    start_head: bool = False
    label: str = ""
    label_font_family: str = "Times New Roman"
    label_font_size_pt: float = 8.0
    label_color: str = "#000000"
    label_bold: bool = False
    label_italic: bool = False
    label_background: str = "#FFFFFF"
    label_border_color: str = "#000000"
    label_border_width_pt: float = 0.5
    label_border_style: str = "none"   # none | solid | dashed | dotted
    label_padding_mm: float = 0.8
    label_placement: str = "free"      # free | center | above | below | start | end
    label_offset_x_mm: float = 0.0
    label_offset_y_mm: float = -3.5
    label_secondary: str = ""
    label_secondary_placement: str = "below"   # free | center | above | below | start | end
    label_secondary_offset_x_mm: float = 0.0
    label_secondary_offset_y_mm: float = 0.0


@dataclass
class GraphicShape:
    """A free-standing filled arrow annotation (no routing or anchoring)."""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    kind: str = "block"              # block | double | bent | curved | cycle | chevron | taper
    x: float = 0.0                   # content coordinates, mm
    y: float = 0.0
    w: float = 30.0
    h: float = 14.0
    rotation: float = 0.0            # degrees, clockwise
    flip_h: bool = False
    fill_enabled: bool = True
    fill_color: str = "#1D1D1F"
    border_color: str = "#1D1D1F"
    border_width_pt: float = 1.0
    border_style: str = "solid"       # solid | dashed | dotted
    opacity: float = 1.0
    on_top: bool = True
    label: str = ""
    label_font_family: str = "Times New Roman"
    label_placement: str = "inside"   # inside | above | below | left | right | free
    label_offset_x_mm: float = 0.0
    label_offset_y_mm: float = 0.0
    label_font_size_pt: float = 9.0
    label_color: str = "#FFFFFF"
    label_auto_color: bool = True
    label_bold: bool = False
    label_italic: bool = False
    label_background_enabled: bool = False
    label_background: str = "#FFFFFF"
    label_border_style: str = "none"  # none | solid | dashed | dotted
    label_border_color: str = "#000000"
    label_border_width_pt: float = 0.5
    label_padding_mm: float = 0.8
    label_rotate_with_shape: bool = False
    label_align: str = "center"       # left | center | right
    label_wrap: bool = True           # wrap inside shape width
    scalebar_ticks: bool = True       # end-cap ticks for kind == "scalebar"


# ---------------------------------------------------------------------------
# Panels and project
# ---------------------------------------------------------------------------

@dataclass
class Panel:
    path: str = ""
    caption: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    break_before: bool = False
    label_override: str = ""
    width_px: int = 0
    height_px: int = 0
    content_kind: str = "auto"        # auto | chart | schematic | photo
    detected_kind: str = ""
    layout_weight: float = 0.0        # 0 = auto
    show_label: bool = True
    label_position_override: str = "" # "" = follow global LabelSettings.position
    manual_rect: list[float] | None = None   # x, y, w, h in mm
    aspect_locked: bool = True
    fit_mode: str = "contain"         # contain | cover (manual, unlocked)
    crop: list[float] | None = None   # normalized source rect x, y, w, h

    @property
    def crop_rect(self) -> tuple[float, float, float, float]:
        if self.crop and len(self.crop) == 4:
            x, y, w, h = (float(v) for v in self.crop)
            if w > 0 and h > 0:
                return (
                    max(0.0, min(1.0, x)),
                    max(0.0, min(1.0, y)),
                    max(0.001, min(1.0 - x, w)),
                    max(0.001, min(1.0 - y, h)),
                )
        return (0.0, 0.0, 1.0, 1.0)

    @property
    def effective_width_px(self) -> float:
        return max(1.0, self.width_px * self.crop_rect[2])

    @property
    def effective_height_px(self) -> float:
        return max(1.0, self.height_px * self.crop_rect[3])

    @property
    def aspect(self) -> float:
        return self.effective_width_px / self.effective_height_px

    @property
    def has_caption(self) -> bool:
        return bool(self.caption.strip())


@dataclass
class Project:
    panels: list[Panel] = field(default_factory=list)
    arrows: list[ArrowSettings] = field(default_factory=list)
    shapes: list[GraphicShape] = field(default_factory=list)
    layout: LayoutSettings = field(default_factory=LayoutSettings)
    labels: LabelSettings = field(default_factory=LabelSettings)
    border: BorderSettings = field(default_factory=BorderSettings)
    caption: CaptionSettings = field(default_factory=CaptionSettings)
    # UI state: whether the panels have been laid out as a figure.  Persisted so
    # a project with optional (possibly empty) captions reopens composed.
    composed: bool = False

    # -- numbering ---------------------------------------------------------
    def marker(self, index: int) -> str:
        panel = self.panels[index]
        return panel.label_override.strip() or label_for(index, self.labels.fmt)

    def markers(self) -> list[str]:
        return [self.marker(i) for i in range(len(self.panels))]

    @property
    def captions_complete(self) -> bool:
        return bool(self.panels) and all(p.has_caption for p in self.panels)

    def missing_caption_count(self) -> int:
        return sum(1 for p in self.panels if not p.has_caption)

    # -- caption -----------------------------------------------------------
    def caption_text(self) -> str:
        """Build the figure caption from whatever captions were filled in.

        Captions are optional: empty panel captions are skipped, and with no
        title and no filled panel captions the result is an empty string (a
        bare "Fig. 1." prefix is never emitted on its own).
        """
        is_zh = getattr(self.caption, "language", "en") == "zh"
        head = self.caption.prefix.strip()
        title = self.caption.title.strip()
        parts = []
        for i, panel in enumerate(self.panels):
            text = panel.caption.strip()
            if text:
                if text.endswith((".", "。")):
                    text = text[:-1].rstrip()
                parts.append(f"{self.marker(i)} {text}")
        body = self.caption.separator.join(parts)
        if not title and not body:
            return ""
        if is_zh:
            zh_ends = ("。", ".", "？", "?", "！", "!")
            if title:
                if not title.endswith(zh_ends):
                    title += "。"
                head = f"{head} {title}" if head else title
            if head and body:
                out = f"{head}{body}" if head.endswith("。") else f"{head} {body}"
            else:
                out = head or body
            if out and self.caption.trailing_period and not out.endswith(zh_ends):
                out += "。"
            return out
        if title:
            if not title.endswith((".", "?", "!")):
                title += "."
            head = f"{head} {title}" if head else title
        if head and body:
            out = f"{head} {body}"
        else:
            out = head or body
        if out and self.caption.trailing_period and not out.endswith((".", "?", "!")):
            out += "."
        return out

    # -- serialisation -----------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 1,
            "panels": [asdict(p) for p in self.panels],
            "arrows": [asdict(a) for a in self.arrows],
            "shapes": [asdict(s) for s in self.shapes],
            "layout": asdict(self.layout),
            "labels": asdict(self.labels),
            "border": asdict(self.border),
            "caption": asdict(self.caption),
            "composed": bool(self.composed),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        project = cls()
        project.layout = _build(LayoutSettings, data.get("layout", {}))
        project.labels = _build(LabelSettings, data.get("labels", {}))
        project.border = _build(BorderSettings, data.get("border", {}))
        project.caption = _build(CaptionSettings, data.get("caption", {}))
        project.panels = [_build(Panel, d) for d in data.get("panels", [])]
        project.arrows = [_build(ArrowSettings, d) for d in data.get("arrows", [])]
        project.shapes = [_build(GraphicShape, d) for d in data.get("shapes", [])]
        # Older projects predate optional captions and had no composed flag;
        # fall back to the old proxy (all captions filled = composed).
        project.composed = bool(
            data.get("composed", project.captions_complete)
        )
        return project


def _build(cls, data: dict[str, Any]):
    """Build a dataclass tolerating missing/unknown keys."""
    allowed = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in (data or {}).items() if k in allowed})
