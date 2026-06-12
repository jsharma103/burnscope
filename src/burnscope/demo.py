"""demo.py — the one-command full story.

Runs a baseline session, then a fixed session (same task + repo, differing only by the two fixes),
analyzes + renders each, and builds the before/after compare report. Prints the report path.

Run from the repo root (the task file and demo_repo are resolved relative to the current directory).
A live run takes minutes — for the rehearsed demo, open the committed out/golden/report.html instead.
"""
from pathlib import Path

from burnscope import analyze, capture, render


def run_demo(model: str, task: str = "tasks/fix_tests.md", repo: str = "demo_repo",
             out: str = "out/demo") -> Path:
    out_dir = Path(out)
    task_text = Path(task).read_text()
    repo_dir = Path(repo)

    print("[demo] 1/3 baseline run ...")
    capture.run_session(task_text, repo_dir, out_dir / "baseline", fixes=False, model=model)
    analyze.analyze(out_dir / "baseline")
    render.render(out_dir / "baseline")

    print("[demo] 2/3 fixed run (repo map + dedup hook) ...")
    capture.run_session(task_text, repo_dir, out_dir / "fixed", fixes=True, model=model)
    analyze.analyze(out_dir / "fixed")
    render.render(out_dir / "fixed")

    print("[demo] 3/3 compare ...")
    report = render.compare(out_dir / "baseline", out_dir / "fixed", out_dir / "report.html")
    print(f"\n[demo] full before/after report -> {report}")
    return report
