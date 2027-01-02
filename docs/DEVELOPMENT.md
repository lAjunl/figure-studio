# Figure Studio Architecture & Development Guide

> Canonical technical reference for contributors and maintainers (current version: **1.4.0**).
> For end-user instructions, see [USER_GUIDE.md](USER_GUIDE.md).
> For contribution workflow, PR checklist, and commit conventions, see [CONTRIBUTING.md](../CONTRIBUTING.md).

## Table of Contents

- [1. Overview & Design Principles](#1-overview--design-principles)
- [2. Architecture](#2-architecture)
- [3. Repository Layout](#3-repository-layout)
- [4. Coordinates, Rendering & Layering](#4-coordinates-rendering--layering)
- [5. Data Model & Compatibility](#5-data-model--compatibility)
- [6. Layout & Content Classification](#6-layout--content-classification)
- [7. Canvas, Interaction & Smart Alignment](#7-canvas-interaction--smart-alignment)
- [8. Inspector & Selection Model](#8-inspector--selection-model)
- [9. Undo/Redo Architecture](#9-undoredo-architecture)
- [10. Export, Clipboard & Persistence](#10-export-clipboard--persistence)
- [11. Testing & Quality Assurance](#11-testing--quality-assurance)
- [12. Known Limitations](#12-known-limitations)
- [13. Release & Versioning](#13-release--versioning)
- [14. Community Documents](#14-community-documents)

---

## 1. Overview & Design Principles

Figure Studio is a Windows desktop application built with Python and PySide6/Qt for composing submission-ready scientific multi-panel figures.

Core engineering principles:

1. **Millimetre-first coordinates**: Scene units are always millimetres (`float`). Pixel dimensions appear only at image decoding, cropping, and raster export boundaries.
2. **Single source of truth for preview and export**: Preview, clipboard copy, and PNG/TIFF/PDF/SVG export all render the same `QGraphicsScene`. No separate export layout engine is maintained.
3. **Clean export boundary**: Interactive chrome (selection outlines, resize/rotate handles, connector dots, marquee box, alignment guides, and spacing badges) lives exclusively in `FigureView.drawForeground()` and never enters the scene or exported output.
4. **Vector-outlined annotation text**: Panel markers, arrow labels, and shape/textbox text are converted to `QPainterPath` outlines (with CJK font fallbacks via `QFont.setFamilies`) so PDF output does not break across machines without embedded fonts.
5. **Non-destructive editing & backward compatibility**: Original images are never modified. New `.figureproj` fields must provide safe defaults so older projects open cleanly.
6. **General-purpose behavior**: Layout, classification, and snapping rules must stay generic and never hard-code logic for specific filenames or datasets.

## 2. Architecture

```mermaid
flowchart LR
  IO["project_io.py<br/>.figureproj + _assets"] <--> Model["models.py<br/>Project / Panel / Arrow / Shape"]
  Model --> Layout["layout.py + content.py<br/>Auto / Row / Col / Grid / Manual"]
  Model --> Router["arrow_router.py<br/>Orthogonal A* + Waypoints + Callout"]
  Model --> Shapes["graphic_arrows.py<br/>Textbox + Scalebar + 18 Shapes"]
  Layout --> Scene["canvas.py<br/>FigureScene"]
  Router --> Scene
  Shapes --> Scene
  Scene --> View["canvas.py<br/>FigureView (Interactive Overlay)"]
  Scene --> Export["exporter.py<br/>PNG / TIFF / PDF / SVG / Clipboard"]
  Inspector["inspector.py<br/>3-Tab Inspector"] <--> MW["main_window.py<br/>MainWindow & Undo Stack"]
  View <--> MW
  MW --> IO
  MW --> Export
```

## 3. Repository Layout

| Path | Responsibility |
| --- | --- |
| `main.py` | Application entrypoint; accepts an optional `.figureproj` path argument |
| `app/models.py` | Plain dataclasses (`Project`, `Panel`, `LayoutSettings`, `LabelSettings`, `BorderSettings`, `CaptionSettings`, `ArrowSettings`, `GraphicShape`) and JSON serialization |
| `app/layout.py` | Five layout modes (`auto`/`content`, `smart`, `vertical`, `grid`, `manual`) and reading-order helpers |
| `app/content.py` | Heuristic image classifier (`chart` / `schematic` / `photo`) and visual weighting |
| `app/canvas.py` | `PanelItem`, `ArrowItem`, `ArrowLabelItem`, `FigureScene`, `FigureView` (pan/zoom, drag-to-connect, marquee & multi-select, batch drag, smart alignment, overlay chrome) |
| `app/arrow_router.py` | Port selection, obstacle-inflated orthogonal A* routing, rounded curves, crossing detection helpers |
| `app/graphic_arrows.py` | `textbox`, `scalebar` + 18 vector shape builders, `shape_icon()`, CJK-safe `annotation_font()`, multi-line auto-wrapping `text_path()`, and `GraphicShapeItem` |
| `app/inspector.py` | Pinned three-tab right inspector (`排版` / `标注` / `导出`), collapsible cards, contextual detail visibility |
| `app/panel_list.py` | Left thumbnail list, drag reordering, caption status, per-row delete |
| `app/main_window.py` | Main window, menus, dialogs, undo/redo snapshots, clipboard image/shape handling, autosave & crash recovery |
| `app/exporter.py` | `render_image()`, `export_png()`, `export_tiff()`, `export_pdf()`, `export_svg()`, `export_caption_text()` |
| `app/project_io.py` | `.figureproj` load/save, `_assets` copying, orphan asset pruning on save |
| `app/crop_dialog.py` | Non-destructive 8-handle crop editor (corners + edge midpoints) with aspect presets and white-border trim suggestion |
| `app/preview.py` | Read-only preview dialog sharing the live `FigureScene` |
| `app/help_dialog.py` | In-app help (`F1`) and About dialog |
| `app/version.py` | Single source of truth for version, author, and repository URLs |
| `app/theme.py` | Design tokens, QSS stylesheet, SVG/app icons, frozen resource lookup, `available_size()` |
| `app/widgets.py` | Reusable UI components (`Card`, collapsible `Section`, `SegmentedControl`, `ToggleSwitch`, `SliderRow`, `ColorButton`, `MultiLineEdit`) |
| `assets/` | SVG icons, application `.ico` / `.png` |
| `docs/` | `USER_GUIDE.md`, `DEVELOPMENT.md`, documentation screenshots |
| `tests/` | Self-contained test suite (`run_all.py`, 19 scripts using synthetic images) |
| `.github/` | Issue/PR templates, `CODEOWNERS`, Dependabot config, Windows build/release workflow |
| `FigureStudio.spec` | PyInstaller single-file, console-free build specification (includes `version_info.txt`) |

### Local Development & Packaging

Requirements: Python 3.10+, PySide6 6.6+ (tested on Windows 11, Python 3.13, PySide6 6.12, PyInstaller 6.22).

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt

python main.py                                  # Run from source
python main.py path\to\figure.figureproj        # Open a project directly
python -m compileall -q app tests main.py       # Syntax / bytecode check
python -m PyInstaller --noconfirm --clean FigureStudio.spec
```

The built executable is written to `dist\FigureStudio.exe` (~47 MB, one-file, no console). On Windows, `start_silent.vbs` launches the app via `pythonw.exe` without a terminal window.

## 4. Coordinates, Rendering & Layering

- `QGraphicsScene` uses **1 scene unit = 1 mm**. View zooming transforms only `QGraphicsView`.
- Layout algorithms return **content coordinates** (`Rect(x, y, w, h)`). `FigureScene.sync(..., margin)` offsets placed items by `margin_mm`.
- `Panel.manual_rect` and `GraphicShape.x/y` are stored in content coordinates; `PanelItem.pos()` and `GraphicShapeItem.pos()` include `margin_mm`.
- Export crops tightly to `scene.content_rect()` computed from each item's exact `_export_extent()` (omitting selection halos, hit-test padding, and empty frameless textbox slack), clearing selection temporarily and restoring it afterward.
- High-resolution images (`max(width, height) > 1800 px`) use a cached `1600 px` smooth proxy `QImage` during interactive viewport painting (`scene.exporting == False`), switching back to the full-resolution source image whenever `exporter.py` renders (`scene.exporting == True`).

Z-order stack:

| Layer | `zValue` | Purpose |
| --- | --- | --- |
| Shape (behind) | `5` | `GraphicShapeItem` when `on_top=False` |
| Arrow line | `10` | `ArrowItem` routed behind panels so worst-case lines never obscure images |
| Image panel | `20` | `PanelItem` (image, optional border, Times New Roman marker + optional badge) |
| ROI Callout | `24` | `ArrowItem` when `style == "callout"` (ROI frame on source panel + tangent lines) |
| Shape / Textbox / Scalebar | `25` | `GraphicShapeItem` when `on_top=True` (default) |
| Arrow label | `26` | `ArrowLabelItem` (always legible above panels) |
| Interactive overlays | View layer | Handles, waypoints, ROI grips, connector dots, marquee box, alignment guides (`drawForeground`) |

## 5. Data Model & Compatibility

All models live in `app/models.py`. `Project.to_dict()` / `from_dict()` uses `_build()`, which ignores unknown keys and supplies dataclass defaults for missing keys.

- **`Panel`**: `path`, `caption` (optional), `id`, `width_px`/`height_px`, `break_before`, `label_override`, `show_label`, `label_position_override` (`""` = follow global), `content_kind` (`auto` | `chart` | `schematic` | `photo`), `detected_kind`, `manual_rect` (`[x, y, w, h]` mm), `aspect_locked`, `fit_mode` (`contain` | `cover`), `crop` (normalized `[x, y, w, h]`). `aspect` uses effective cropped pixel dimensions.
- **`LabelSettings`**: Times New Roman marker format, 6 positions (`inside`, `inside_tr`, `inside_bl`, `inside_br`, `outside`, `outside_left`), offsets, halo stroke, and optional rounded background badge (`bg_enabled`, `bg_color`, `bg_padding_mm`, `bg_radius_mm`).
- **`LayoutSettings`**: `canvas_width_mm` (max 210 mm, default 180 mm), `margin_mm`, `gap_mm`, `mode` (`auto` | `smart` | `vertical` | `grid` | `manual`), `max_per_row`, `auto_max_height_mm`, `vertical_max_height_mm`, `grid_rows`, `grid_cols`, `grid_fit`, `smart_guides` (default `True`), `allow_overlap` (default `False`, enables inset panels in manual mode).
- **`ArrowSettings`**: `from_panel`/`to_panel`, `from_side`/`to_side` (`auto` | `left` | `right` | `top` | `bottom`), `from_t`/`to_t` (0–1), `style` (`straight` | `curve` | `elbow` | `callout`), `curvature`, `waypoints` (`[[x_mm, y_mm], ...]` in content coordinates), `roi_rect` (normalized `[x, y, w, h]` on `from_panel` for `callout`), `avoid_obstacles`, `line_hop`, `hop_radius_mm`, line & head styling, **primary label** (`label`, `label_placement`, `label_offset_x_mm`, `label_offset_y_mm`), **secondary label** (`label_secondary`, `label_secondary_placement` default `"below"`, `label_secondary_offset_x_mm`, `label_secondary_offset_y_mm`), and shared typography/box style.
- **`GraphicShape`**: `kind` (`textbox`, `scalebar` + 18 vector shapes), `scalebar_ticks` (default `True`), `x`/`y`/`w`/`h` (content mm), `rotation`, `flip_h`, `fill_enabled`/`fill_color`, border styling, `opacity`, `on_top`, `label`, `label_font_family`, `label_placement`, `label_offset_x_mm`/`y_mm`, `label_align` (`left` | `center` | `right`, default `"center"`), `label_wrap` (default `True`), typography, auto-contrast color, background, border, and `label_rotate_with_shape`.
- **`CaptionSettings`**: `language` (`"en"` for `Fig. 1.` / `"; "` / `"."` or `"zh"` for `图 1` / `"；"` / `"。"`), `prefix`, `title`, `separator`, `trailing_period`.
- **`Project.composed`**: persisted boolean so projects with optional/empty captions reopen composed. Legacy files without `composed` fall back to `captions_complete`.

Caption rules (`Project.caption_text()`):
- Empty panel captions are optional and never block composition, preview, or export.
- Empty panels are skipped while preserving original marker indices (e.g., `(a)` and `(c)`).
- A bare prefix (e.g., `"Fig. 1."`) is never emitted when both title and all panel captions are empty.

## 6. Layout & Content Classification

- `effective_mode()` resolves `auto` into `content`, `smart`, or `vertical`.
- `content`: active when at least one schematic and one chart exist (excluding wide banners with aspect ratio ≥ 3:1). Pairs the largest chart with the schematic in a hero top row and arranges remaining charts in equal-height rows.
- `smart`: equal-height row layout honoring `max_per_row` and `break_before`.
- `vertical`: one centered panel per row capped by `vertical_max_height_mm` (default 85 mm).
- `grid`: fixed `grid_rows × grid_cols` with `contain` or `cover`.
- `manual`: uses `panel.manual_rect`; new panels without rectangles are placed below existing content. Entering `manual` from a draft promotes the project to `composed=True`.
- `content.py`: downsamples images to inspect white background ratio, chroma, and dark ink density; classifies conservatively (`dark < 0.008` and `color > 0.5` → schematic) and allows per-panel override.

## 7. Canvas, Interaction & Smart Alignment

### Arrow Routing, Waypoints, ROI Callouts & Crossing Hops

- `app/arrow_router.py` evaluates side/position candidates, inflates obstacle panel rects by at least 1.8 mm, scores cheap straight/L/Z routes, and runs orthogonal A* on the top 6 candidates.
- When `ArrowSettings.waypoints` is non-empty, `ArrowItem` routes through `[p0, *waypoints, p1]` (rounding corners when `style == "curve"`), with draggable diamond handles and right-click add/remove/reset actions.
- When `ArrowSettings.style == "callout"`, `ArrowItem` draws a draggable/resizable normalized `roi_rect` frame on `from_panel` (`z=24`) and connects two relative-quadrant tangent lines to `to_panel`.
- `FigureScene.resolve_crossings()` detects inter-arrow intersections and inserts semicircular hops (`hop_radius_mm`, default 2.0 mm) into the later arrow's `QPainterPath`, so PNG/TIFF/PDF/SVG exports match the canvas.

### Text Rendering & Direct Canvas Editing

- `graphic_arrows.text_path` supports manual `\n` line breaks, optional width-constrained wrapping (`_wrap_line`: word-aware for ASCII, character-level for CJK), horizontal alignment (`left` / `center` / `right`), and configurable line spacing.
- Shared by `GraphicShapeItem` (shapes, `textbox`, `scalebar`) and `ArrowItem` (primary and secondary labels).
- Double-clicking an arrow label (`_edit_arrow_label`) or any shape/textbox/scalebar (`_edit_shape_label`) opens an inline canvas editor; dragging an arrow label or external shape label updates `offset_x_mm`/`offset_y_mm` directly via non-mutating preview overrides and a single undo commit on release.

### Smart Alignment Guides

- Controlled by `LayoutSettings.smart_guides` (default `True`); hold `Alt` during drag/resize to bypass temporarily.
- **Panels (manual mode)**: `_snap_move` / `_snap_resize` snap to other panels' edges/centers, equal spacing gaps (priority 0), object edges (priority 1), and canvas edges/centerline (priority 2) within a screen-scaled threshold (0.8–2.5 mm, 2× hysteresis), rejecting candidates that would overlap other panels.
- **Shapes & textboxes**: `_snap_shape_move` snaps shape-to-shape and shape-to-canvas only (deliberately ignoring image panel edges so flowchart annotations are not pulled off course).
- Guides are stored solely on `FigureView` and cleared on finish, cancel, mode switch, or toggle off.

### Multi-Select, Marquee & Batch Operations

- **Marquee select**: Left-drag on empty canvas space draws a translucent blue selection box (`Esc` cancels). Selects intersecting shapes/textboxes, or panels in manual mode when no shapes intersect.
- **Toggle select**: `Ctrl`/`Shift` + click adds or removes an item from the current selection.
- **Batch move & delete**: Dragging any selected shape moves all selected shapes in lockstep (`shapesBatchMoved`); pressing `Delete` removes all selected shapes/arrows (`batchDeleteRequested`). Each commits as one undo step.
- **Align & distribute**: Available via the canvas right-click menu and **编辑 → 排列对齐** for ≥ 2 shapes or ≥ 2 panels in manual mode (`left`, `hcenter`, `right`, `top`, `vcenter`, `bottom`, and `dist_h`/`dist_v` for ≥ 3 items).
- **Copy / Paste / Duplicate**: `Ctrl+C` copies selected shapes, `Ctrl+V` pastes clipboard images or copied shapes (preserving normal text paste inside text inputs), and `Ctrl+D` duplicates selected shapes offset by +4 mm.

### Manual Panel Collisions, Overlap Insets & Navigation

- Dragging or resizing a panel in `manual` mode triggers a top-down cascade (`_resolve_manual_collisions`) pushing overlapping panels downward by `gap_mm`, animated over 180 ms (`OutCubic`), unless `LayoutSettings.allow_overlap` is enabled (for picture-in-picture inset panels).
- `MainWindow.convert_to_manual_layout()` snapshots current automatic rectangles into `manual_rect` and switches to `manual` in one undoable step.
- Canvas navigation supports Middle-mouse drag and `Space + Left-drag` panning, `Ctrl + Wheel` zoom, `Shift + Wheel` horizontal scroll, and arrow-key nudging (`1 mm`, `Shift` `5 mm`, `Alt` `0.2 mm`, coalesced undo).

## 8. Inspector & Selection Model

`Inspector` (`app/inspector.py`) uses a pinned top `SegmentedControl` with three tabs:

| Tab | Sections |
| --- | --- |
| `排版` | `布局`, `单图设置`, `序号` (collapsible), `虚线边框` (collapsible, collapsed by default) |
| `标注` | `文本框与形状` (quick `添加文本框` button + gallery + contextual properties), `箭头` (add/select + contextual properties), `箭头文字` (visible only when an arrow is selected; primary & secondary multi-line labels + shared style) |
| `导出` | `图注`, `导出` (journal width/DPI presets, PNG / TIFF / PDF, copy image to clipboard) |

- Selection on canvas switches to the owning tab, expands the card if collapsed, and scrolls it into view via `_reveal_section()`. Programmatic `_resync()` never steals scroll position.
- Narrow windows (`width < 1150 px`) automatically switch the toolbar into compact mode; `theme.available_size()` sizes main window and dialogs to fit high-DPI laptops.

## 9. Undo/Redo Architecture

- Snapshots (`MainWindow._snapshot_state()`) capture the full `Project.to_dict()`, `composed` flag, and image/thumbnail reference maps (capped at 50 entries).
- Inspector edits emit `settingsWillChange` **before** mutating the model; `MainWindow` records the snapshot and coalesces consecutive edits on the same object/section within 0.8 seconds (`_push_undo(..., tag, coalesce=True)`).
- Covered operations: layout, labels, borders, captions, panels, crops, manual geometry, arrows, shapes, textboxes, batch move/align/distribute/paste/delete, and image import/delete/reorder.
- New/open/save/export clear or bypass the undo stack.

## 10. Export, Clipboard & Persistence

- **PNG & TIFF**: rendered via `exporter.render_image()` at selected DPI (300 / 600 dpi) with optional transparent background and embedded DPI metadata.
- **PDF & SVG**: vector output via `QPdfWriter` and `QSvgGenerator` sized directly to `scene.content_rect()`.
- **Journal presets**: single column (85 mm), 1.5 column (120 mm), and double column (180 mm) paired with 300 or 600 dpi.
- **Clipboard**: copy composed image directly, paste clipboard images (`Ctrl+V`, stored under `%LOCALAPPDATA%\FigureStudio\pasted\`), copy formatted caption (`Ctrl+Shift+C`).
- **Project files**: atomic write (`.tmp` replace) of `.figureproj` JSON plus copied `<stem>_assets/`. On save, orphaned files inside that project's own `_assets/` directory are pruned automatically.
- **Autosave & crash recovery**: dirty projects with panels are backed up every 30 s to `%LOCALAPPDATA%\FigureStudio\autosave.figureproj`. Normal save or clean exit removes the backup; launching after an unclean exit prompts to recover. Set `FIGURESTUDIO_NO_AUTOSAVE=1` to disable autosave in automated runs.
- **Project open**: `Ctrl+O` or drag-and-drop `.figureproj` onto the window.

## 11. Testing & Quality Assurance

Run all checks before opening a PR or tagging a release:

```bash
python -m compileall -q app tests main.py
python tests/run_all.py
```

`tests/run_all.py` runs **19 self-contained scripts** in fresh processes using synthetic images (`FIGURESTUDIO_NO_AUTOSAVE=1`), writing transient screenshots and sample projects to the git-ignored `scratch/` directory:

| Script | Coverage |
| --- | --- |
| `logic_test.py` | Layout math, caption generation, content classification |
| `smoke_test.py` | End-to-end import, compose, preview, PNG/PDF export, `.figureproj` save/load |
| `caption_optional_test.py` | Optional/partial/title-only captions, empty clipboard safety, `composed` round-trip |
| `left_delete_test.py` | Panel list deletion flows |
| `arrow_canvas_test.py` | Connector dots, drag-to-connect, inline label edit, delete, undo/redo |
| `arrow_label_demo.py` | Arrow label placement, borders, offsets, rendering |
| `manual_layout_test.py` | Manual drag, downward collision push, aspect lock/unlock resize, arrow following |
| `smart_alignment_test.py` | Panel edge/center/spacing/canvas snapping, `Alt` bypass, hysteresis, export isolation |
| `hover_test.py` | Handle hit testing, cursors, hover hints |
| `crop_test.py` | Non-destructive crop, white-border trim, aspect recomputation, undo, round-trip |
| `arrow_routing_test.py` | Port selection, obstacle avoidance, z-order, anchor drag, crossing hops |
| `graphic_arrow_test.py` | Shape paths/icons, move/resize/rotate, styling, layering, export, round-trip |
| `help_test.py` | Help sections, anchors, metadata links, `F1`, About dialog |
| `regression_101_test.py` | Full-snapshot undo, coalescing, CJK fallback fonts, auto-reveal, small-screen sizing |
| `annotations_120_test.py` | Dual arrow labels, multi-line/CJK wrap, `textbox`, 3-tab inspector, shape smart alignment, TIFF export, orphan `_assets` cleanup, journal presets |
| `multi_select_130_test.py` | Marquee select, batch move, align/distribute, copy/paste/duplicate, batch delete & undo |
| `refinements_140_test.py` | Tight `_export_extent`, inline multi-line shape edit, direct label drag, arrow-key nudge, canvas pan, 8-handle crop, SVG export, Chinese caption template, 6 label positions & badge |
| `advanced_150_test.py` | `scalebar`, ROI `callout`, arrow manual `waypoints`, convert-to-manual, `allow_overlap` inset panels, high-res preview proxy cache |
| `ui_audit.py` | Visual regression screenshots |

## 12. Known Limitations

- Dragging a panel in `auto` / `smart` / `vertical` / `grid` mode swaps panel order rather than automatically switching to `manual` (use the one-click `转为手动微调` button to freeze positions into manual mode).
- When `allow_overlap` is off, manual panel collisions resolve via downward cascade only, and deleting a panel in manual mode does not automatically refill gaps.
- Each shape/textbox holds one multi-line text block (use standalone `textbox` items when multiple independent labels are needed around a single shape).
- Distributed Windows executables are currently unsigned (SmartScreen may prompt on first run).

## 13. Release & Versioning

Figure Studio follows [Semantic Versioning](https://semver.org/):
- **patch**: bug fixes and compatibility improvements.
- **minor**: backward-compatible user features.
- **major**: breaking `.figureproj` schema or behavioral changes.

Release checklist:

1. Verify `python -m compileall -q app tests main.py` and `python tests/run_all.py` pass with zero warnings.
2. Bump version in `app/version.py`, `version_info.txt`, `CITATION.cff`, `docs/USER_GUIDE.md`, and `CHANGELOG.md`.
3. Update `README.md`, `README.en.md`, `docs/USER_GUIDE.md`, `docs/DEVELOPMENT.md`, and `app/help_dialog.py` if user-facing behavior changed.
4. Commit and push to `main`, then create and push an annotated tag:
   ```bash
   git tag -a vX.Y.Z -m "Figure Studio X.Y.Z"
   git push origin vX.Y.Z
   ```
5. Wait for `.github/workflows/build-windows.yml` to pass (runs checks, tests, PyInstaller build, artifact upload, and draft/publish Release).
6. Attach `FigureStudio.exe.sha256` from the Release asset digest and finalize user-facing release notes.

## 14. Community Documents

| File | Purpose |
| --- | --- |
| [README.md](../README.md) / [README.en.md](../README.en.md) | Project overview, downloads, quick start, and screenshots |
| [LICENSE](../LICENSE) | MIT License |
| [CONTRIBUTING.md](../CONTRIBUTING.md) | Setup, conventions, tests, and PR guidelines |
| [CODE_OF_CONDUCT.md](../CODE_OF_CONDUCT.md) | Contributor Covenant 2.1 |
| [SECURITY.md](../SECURITY.md) | Supported versions and private vulnerability reporting |
| [SUPPORT.md](../SUPPORT.md) | Usage questions and support scope |
| [CITATION.cff](../CITATION.cff) | Citation metadata |
| [CHANGELOG.md](../CHANGELOG.md) | Keep a Changelog release history |
