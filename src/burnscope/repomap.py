"""repomap.py — orientation fix (fix #2).

Walks the repo with stdlib `ast` and produces a compact (<= ~80 line) map: the file tree plus, for
each .py file, its module docstring's first line and its top-level def/class names. Prepending this
to the task prompt means the agent can localize a bug without a grep-and-read spree — pure prompt
text, zero API/tooling risk. Wired in capture.run_session (the --fixes path).
"""
import ast
from pathlib import Path

SKIP_DIRS = {".venv", "__pycache__", ".git", ".pytest_cache", ".mypy_cache", "node_modules"}


def _py_summary(path: Path) -> tuple[str, list[str], list[str]]:
    """Return (docstring first line, top-level def names, top-level class names) for a .py file."""
    try:
        tree = ast.parse(path.read_text())
    except (OSError, SyntaxError):
        return "", [], []
    doc = (ast.get_docstring(tree) or "").strip().splitlines()
    first = doc[0] if doc else ""
    funcs, classes = [], []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funcs.append(node.name)
        elif isinstance(node, ast.ClassDef):
            classes.append(node.name)
    return first, funcs, classes


def build_repo_map(repo_dir: Path, max_lines: int = 80) -> str:
    """Build the compact repository map text block."""
    repo_dir = Path(repo_dir)
    lines: list[str] = []
    paths = []
    for p in sorted(repo_dir.rglob("*")):
        if any(part in SKIP_DIRS or part.startswith(".") and part not in (".",) for part in p.relative_to(repo_dir).parts):
            continue
        if p.is_file():
            paths.append(p)

    for p in paths:
        rel = p.relative_to(repo_dir).as_posix()
        if p.suffix == ".py":
            first, funcs, classes = _py_summary(p)
            head = f"- {rel}" + (f" — {first}" if first else "")
            lines.append(head)
            detail = []
            if classes:
                detail.append("class " + ", ".join(classes))
            if funcs:
                detail.append("def " + ", ".join(funcs))
            if detail:
                lines.append("    " + " | ".join(detail))
        else:
            lines.append(f"- {rel}")

    if len(lines) > max_lines:
        kept = lines[: max_lines - 1]
        kept.append(f"... ({len(lines) - (max_lines - 1)} more entries omitted)")
        lines = kept
    return "\n".join(lines)
