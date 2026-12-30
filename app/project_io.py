"""Save/load .figureproj files with a copied assets folder."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from .models import Project


def _resolve(path_value: str, base_dir: Path) -> str:
    if not path_value:
        return path_value
    p = Path(path_value)
    if p.is_absolute():
        return str(p)
    return str((base_dir / p).resolve())


def _relative(path_value: str, base_dir: Path) -> str:
    try:
        return Path(path_value).resolve().relative_to(base_dir.resolve()).as_posix()
    except ValueError:
        return Path(path_value).as_posix()


def load_project(file_path: str | Path) -> Project:
    file_path = Path(file_path)
    data = json.loads(file_path.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    base = file_path.parent
    for panel in project.panels:
        panel.path = _resolve(panel.path, base)
    return project


def save_project(project: Project, file_path: str | Path) -> Path:
    file_path = Path(file_path)
    base = file_path.parent
    assets_dir = base / f"{file_path.stem}_assets"
    data = project.to_dict()

    for i, panel in enumerate(project.panels):
        src = Path(panel.path)
        if not src.exists():
            continue
        try:
            inside_assets = src.resolve().is_relative_to(assets_dir.resolve())
        except ValueError:
            inside_assets = False
        if inside_assets:
            data["panels"][i]["path"] = _relative(str(src), base)
            continue

        digest = hashlib.md5(
            f"{src.resolve()}|{src.stat().st_size}|{src.stat().st_mtime}".encode("utf-8")
        ).hexdigest()[:8]
        name = f"{src.stem}_{digest}{src.suffix.lower()}"
        assets_dir.mkdir(parents=True, exist_ok=True)
        dst = assets_dir / name
        if not dst.exists():
            shutil.copy2(src, dst)
        data["panels"][i]["path"] = _relative(str(dst), base)

    tmp = file_path.with_suffix(file_path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(file_path)

    # Prune orphaned files inside this project's own _assets directory.
    if assets_dir.exists() and assets_dir.is_dir():
        referenced: set[Path] = set()
        for entry in data.get("panels", []):
            p = entry.get("path", "")
            if p:
                referenced.add((base / p).resolve() if not Path(p).is_absolute() else Path(p).resolve())
        for child in assets_dir.iterdir():
            if child.is_file() and child.resolve() not in referenced:
                try:
                    child.unlink()
                except OSError:
                    pass
    return file_path
