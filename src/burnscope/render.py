"""render.py — analysis.json -> self-contained HTML.

Pure HTML/CSS stacked bars styled as a flamegraph (no JS deps, no SVG lib, no network refs).
`render` does a single run; `compare` stacks two runs with a computed delta banner. Implemented in S8.
"""
from pathlib import Path


def render(out_dir: Path) -> None:
    raise NotImplementedError("render.render — implemented in S8")


def compare(dir_a: Path, dir_b: Path, out_path: Path) -> None:
    raise NotImplementedError("render.compare — implemented in S8")
