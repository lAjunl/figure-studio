"""Run every self-contained test script in a fresh process."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = [
    "logic_test.py",
    "smoke_test.py",
    "caption_optional_test.py",
    "left_delete_test.py",
    "arrow_canvas_test.py",
    "arrow_label_demo.py",
    "manual_layout_test.py",
    "smart_alignment_test.py",
    "hover_test.py",
    "crop_test.py",
    "arrow_routing_test.py",
    "graphic_arrow_test.py",
    "help_test.py",
    "regression_101_test.py",
    "annotations_120_test.py",
    "multi_select_130_test.py",
    "refinements_140_test.py",
    "advanced_150_test.py",
    "ui_audit.py",
]


def main() -> int:
    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("FIGURESTUDIO_NO_AUTOSAVE", "1")
    failures: list[str] = []
    for name in TESTS:
        path = ROOT / "tests" / name
        print(f"\n=== {name} ===", flush=True)
        result = subprocess.run([sys.executable, str(path)], cwd=str(ROOT), env=env)
        if result.returncode != 0:
            failures.append(name)
            print(f"!!! {name} failed with {result.returncode}", flush=True)
    print("\n" + "=" * 60)
    if failures:
        print("FAILED:", ", ".join(failures))
        return 1
    print(f"All {len(TESTS)} test scripts passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
