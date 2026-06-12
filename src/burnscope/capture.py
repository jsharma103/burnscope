"""capture.py — the ONLY module that touches the SDK.

Runs an agent session against a tmp copy of a repo, locates the on-disk transcript, and parses it
into the trace.jsonl contract (Appendix A). Everything downstream consumes trace.jsonl and never
imports the SDK. Implemented in S4.
"""
from pathlib import Path


def run_session(task_text: str, repo_dir: Path, out_dir: Path, fixes: bool,
                model: str, max_turns: int = 50) -> None:
    raise NotImplementedError("capture.run_session — implemented in S4")
