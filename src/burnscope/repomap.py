"""repomap.py — orientation fix (fix #2).

Walks the repo (stdlib `ast`) into a compact <=80-line map: file tree + per-.py top-level def/class
names + first docstring line. Delivered by prepending to the task prompt (zero API risk).
Implemented in S9.
"""
from pathlib import Path


def build_repo_map(repo_dir: Path) -> str:
    raise NotImplementedError("repomap.build_repo_map — implemented in S9")
