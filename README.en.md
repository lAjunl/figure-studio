<p align="center">
  <img src="assets/figure_studio_icon.png" width="96" alt="Figure Studio icon">
</p>

<h1 align="center">Figure Studio</h1>

<p align="center">
  Turn a folder of research images into a submission-ready multi-panel figure.
</p>

<p align="center">
  <a href="https://github.com/lAjunl/figure-studio/releases/latest"><img src="https://img.shields.io/github/v/release/lAjunl/figure-studio?display_name=release&style=flat-square&color=0071E3" alt="Latest release"></a>
  <a href="https://github.com/lAjunl/figure-studio/actions/workflows/build-windows.yml"><img src="https://github.com/lAjunl/figure-studio/actions/workflows/build-windows.yml/badge.svg" alt="Build"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/lAjunl/figure-studio?style=flat-square" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11-0071E3?style=flat-square&logo=windows" alt="Windows 10/11">
</p>

<p align="center">
  <a href="README.md">中文 README</a> ·
  <a href="https://github.com/lAjunl/figure-studio/releases/latest">Download</a> ·
  <a href="docs/USER_GUIDE.md">User guide (Chinese)</a> ·
  <a href="docs/DEVELOPMENT.md">Technical docs (Chinese)</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

![Figure Studio main window](docs/images/main-window.png)

Figure Studio is a Windows desktop tool for composing scientific multi-panel figures. It imports images, lays them out in equal-height rows based on aspect ratio, adds `(a)(b)` panel labels, optional dashed borders, dual-label & manual-waypoint arrows, zoom-in ROI callouts, microscopy scale bars, standalone text boxes, free-form graphic annotations, and English or Chinese journal-style captions. Figures are exported as PNG, TIFF, vector PDF, or vector SVG. All layout units are millimetres, with a maximum canvas width of 210 mm (A4 width).

## Download

Get the latest `FigureStudio.exe` from [Releases](https://github.com/lAjunl/figure-studio/releases/latest). It is a single-file, console-free Windows executable; Python is not required on the target machine.

- Windows 10 / 11, 64-bit.
- The executable unpacks to a temporary directory on first launch.
- The build is unsigned, so SmartScreen may show “Unknown publisher”. Verify that the file comes from this repository's Releases page before running it.
- Each release also includes `FigureStudio.exe.sha256` for integrity checking.

## Quick start

1. **Import images** with the toolbar button, drag and drop, or `Ctrl+I`. PNG, JPG, TIFF, WebP and BMP are supported.
2. **Add captions (optional)** in the right inspector. Empty panel captions are skipped.
3. **Click Auto compose.** The tool builds equal-height rows, and promotes a chart + schematic pair into a hero band when a schematic is detected.
4. **Fine-tune** canvas width, gaps, labels and borders. Switch to **Manual** to drag and resize panels directly on the canvas.
5. **Preview and export** to PNG or PDF. Save the project with `Ctrl+S` as a `.figureproj` file.

The complete guide is available in Chinese in [docs/USER_GUIDE.md](docs/USER_GUIDE.md), and in-app with `F1`.

## Features

- Five layouts: content-aware auto, horizontal rows, vertical stack, grid, and manual.
- Equal-height rows with aspect-ratio-based widths; “fit on one page” heuristics.
- Manual editing with drag, corner resize, aspect lock, collision push animation, optional **allow-overlap mode for inset panels**, one-click **convert auto layout to manual**, arrow-key nudge (`1 mm` / `5 mm` / `0.2 mm`), and Middle/`Space+Left` canvas panning.
- Smart alignment guides for both panels and shapes/textboxes (`Alt` to bypass).
- Non-destructive 8-handle crop (corners + edge midpoints), auto white-border trim, ratio presets, per-panel content-type override, and high-resolution preview proxy caching (exports always render full native resolution).
- Times New Roman panel labels across **6 positions** (inside 4 corners, outside top, Nature-style outside left), optional **rounded background badge** for dark microscopy images, and per-panel position/text override.
- Arrows with canvas drag-to-connect, arbitrary edge anchors, straight/curve/elbow routing, **zoom-in ROI callout boxes**, obstacle avoidance, **manual intermediate waypoints**, crossing hops, and simultaneous **primary + secondary multi-line labels** (double-click to edit, drag directly to offset).
- Standalone frameless **text box**, **microscopy scale bar** (`scalebar` with toggleable end-cap ticks), and 18 research-oriented graphic shapes with double-click inline multi-line editing, word/character wrapping, alignment, fill, border styles, rotation, flip, opacity, and layering.
- Pinned three-tab right inspector (`Layout` / `Annotate` / `Export`) with collapsible cards and contextual detail hiding.
- Multi-select, marquee box select, `Ctrl`/`Shift`-click toggle, batch drag, batch delete, align/distribute (context menu and Edit → Arrange), and copy/paste/duplicate (`Ctrl+C`, `Ctrl+V`, `Ctrl+D`).
- Clipboard image paste (`Ctrl+V`), copy figure image, `Ctrl+O` and drag-and-drop `.figureproj` opening, periodic autosave & crash recovery, and orphan `_assets` cleanup on save.
- Undo/redo covers inspector properties, captions, borders, layout, image import/delete/reorder; text typing and slider drags are coalesced into one step.
- One-click switch between **English (`Fig. 1.`)** and **Chinese (`图 1`)** caption templates with optional title sentence, separator, and trailing period.
- Tight ink-bounded PNG (selectable dpi, transparent background), TIFF, vector PDF, and **vector SVG** export with journal width/DPI presets (single/1.5/double column, 300/600 dpi).
- `.figureproj` project files with a copied `_assets` image folder.

### Smart alignment

![Smart alignment and equal-spacing guides](docs/images/smart-guides.png)

### Shapes and help

![Graphic shapes](docs/images/shapes.png)

<p>
  <img src="docs/images/help.png" width="49%" alt="In-app help">
  <img src="docs/images/about.png" width="49%" alt="About Figure Studio">
</p>

## Run from source

Requires Python 3.10+ and PySide6.

```bash
git clone https://github.com/lAjunl/figure-studio.git
cd figure-studio
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

On Windows, `start_silent.vbs` launches the app with `pythonw`, without a console window.

### Build the executable

```bash
pip install -r requirements-dev.txt
python -m PyInstaller --noconfirm --clean FigureStudio.spec
```

The output is `dist\FigureStudio.exe`. See `build_exe.bat` for a one-click build.

## Tests

```bash
pip install -r requirements-dev.txt
python tests/run_all.py
```

The tests use synthetic images and do not require private material. Screenshots and sample projects are written to `scratch/`, which is ignored by Git.

## Project structure

```text
app/                    application code
  main_window.py        main window, menus, project lifecycle
  canvas.py             canvas items and interactions
  layout.py             five layout modes and content heuristics
  arrow_router.py       obstacle-avoiding arrow routing
  graphic_arrows.py     shape paths, text, graphics items
  inspector.py          right-hand settings panel
  preview.py            read-only preview dialog
  help_dialog.py        in-app help and about dialogs
  exporter.py           PNG / PDF export
  project_io.py         .figureproj and _assets handling
  theme.py              colors, QSS, icons
assets/                 icons and SVG assets
docs/                   user guide, technical docs, screenshots
tests/                  automated tests and visual checks
.github/                issue/PR templates, CODEOWNERS, Dependabot, CI workflow
main.py                 entry point
FigureStudio.spec       PyInstaller configuration
```

## Design notes

- Scene and layout units are millimetres; export converts physical size and dpi to pixels.
- Panel labels always use Times New Roman; arrow/shape labels can use Times New Roman, Arial, Microsoft YaHei, SimHei or SimSun; UI uses Segoe UI / Microsoft YaHei UI.
- Captions are not burned into the figure; copy or export them separately.
- Arrow lines sit below panels so they never hide image content; arrow labels are drawn above panels.
- Smart guides are painted in the view foreground only: they never enter the scene, exports or project files. Alignment outranks the 1 mm grid, with a screen-pixel threshold and hysteresis.
- Preview and export share the same `QGraphicsScene`, so what you see is what you export.
- Canvas height is content-driven; exports crop to the graphics bounding box.

## Known limitations

- PDF panel labels are vector paths, not selectable text, to keep glyphs consistent across machines.
- Manual collision resolution cascades downward rather than simulating arbitrary physics.
- Smart alignment applies to image panels only; graphic shapes still snap to the 1 mm grid.
- Arrow routing is automatic, has no draggable waypoints, and may pass behind panels in extremely crowded layouts.
- Each arrow and shape supports one single-line text box; text boxes cannot be dragged directly; multi-select/grouping is not implemented.
- TIFF export and Chinese caption templates are not available yet.
- The executable is unsigned.

## Support and documentation

- [User guide](docs/USER_GUIDE.md) (Chinese)
- [Technical documentation](docs/DEVELOPMENT.md) (Chinese)
- [Support guide](SUPPORT.md) (Chinese)
- [Changelog](CHANGELOG.md)
- [Security policy](SECURITY.md)
- [Code of conduct](CODE_OF_CONDUCT.md)

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first. Report security issues privately as described in [SECURITY.md](SECURITY.md). Community standards are in [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Citation

If Figure Studio helps your work, cite it via [CITATION.cff](CITATION.cff). A GitHub star is also appreciated.

## License

[MIT License](LICENSE).

## Author

**lAjunl** · [GitHub](https://github.com/lAjunl)

Repository: <https://github.com/lAjunl/figure-studio>  
Issues: <https://github.com/lAjunl/figure-studio/issues>  
Releases: <https://github.com/lAjunl/figure-studio/releases>
