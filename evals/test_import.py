"""Import-path evals (post-S13 usability: `burnscope import`):
  (a) importing the committed golden transcript yields a trace.jsonl that passes the
      Appendix-A validator, with mode "imported" and null cost/pytest (not derivable)
  (b) analysis.json is produced with a nonzero exact total
  (c) flame.html renders fully offline (zero http refs) and the stats header tolerates
      the nulls ("n/a", never a fake $0 / failing badge)
  (d) regression guard: the refactored run-path parser (`parse_transcript`) still
      reproduces the committed golden trace.jsonl BYTE-FOR-BYTE from the same transcript
  (e) session-id resolution: zero glob matches and ambiguous matches error clearly
"""
import hashlib
import json
from pathlib import Path

import pytest

from burnscope import cli
from burnscope.capture import import_session, parse_transcript, validate_trace

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "out" / "golden" / "baseline"


def _events(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def test_import_golden_transcript_end_to_end(tmp_path):
    out_dir = tmp_path / "imported"
    rc = cli.main(["import", str(GOLDEN / "transcript.jsonl"), "--out", str(out_dir)])
    assert rc == 0

    # transcript copied alongside the artifacts
    assert (out_dir / "transcript.jsonl").read_bytes() == (GOLDEN / "transcript.jsonl").read_bytes()

    # trace.jsonl passes the Appendix-A validator
    assert validate_trace(out_dir / "trace.jsonl") == []
    events = _events(out_dir / "trace.jsonl")
    meta, result = events[0], events[-1]
    assert meta["mode"] == "imported"
    assert meta["model"].startswith("claude-")  # read from the transcript, not "unknown"
    assert result["total_cost_usd"] is None     # transcript lines carry usage, never cost
    assert result["pytest_passed"] is None      # no run -> no ground-truth outcome

    # minimal summary.json: derivable fields only, nulls for the rest
    summary = json.loads((out_dir / "summary.json").read_text())
    assert summary["mode"] == "imported"
    assert summary["num_turns"] > 0
    assert summary["pytest_passed"] is None and summary["total_cost_usd"] is None
    assert sum(summary["usage_totals"].values()) > 0

    # analysis.json produced with a nonzero exact total
    analysis = json.loads((out_dir / "analysis.json").read_text())
    assert analysis["level0_total"] > 0
    assert analysis["headline"]["total_tokens_processed"] > 0

    # flame.html: fully offline + None-tolerant stats header
    html = (out_dir / "flame.html").read_text()
    assert "http" not in html.lower()
    assert "pytest n/a" in html
    assert "$0.0000" not in html and "pytest failing" not in html


def test_run_path_parser_byte_identical_after_refactor(tmp_path):
    """Feed parse_transcript the exact run-path inputs recorded in the committed golden trace
    and require byte-identical output — proves the refactor left the run path unchanged."""
    committed = (GOLDEN / "trace.jsonl").read_bytes()
    events = _events(GOLDEN / "trace.jsonl")
    meta, result = events[0], events[-1]
    task_text = (ROOT / "tasks" / "fix_tests.md").read_text()
    assert hashlib.sha256(task_text.encode()).hexdigest()[:12] == meta["task_sha12"]

    out = tmp_path / "trace.jsonl"
    parse_transcript(
        transcript_path=GOLDEN / "transcript.jsonl",
        trace_path=out,
        mode=meta["mode"],
        model=meta["model"],
        task_text=task_text,
        repo_name=meta["repo"],
        hook_log=tmp_path / "hook_log.jsonl",  # absent, exactly like the golden baseline run
        total_cost_usd=result["total_cost_usd"],
        pytest_passed=result["pytest_passed"],
        duration_s=result["duration_s"],
    )
    assert out.read_bytes() == committed


def test_import_session_id_glob_resolution(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))  # hermetic ~/.claude/projects
    proj = tmp_path / ".claude" / "projects"
    (proj / "proj-a").mkdir(parents=True)
    (proj / "proj-b").mkdir(parents=True)

    # zero matches (and not an existing file) -> clear error
    with pytest.raises(FileNotFoundError):
        import_session("deadbeef-0000", tmp_path / "out0")

    # exactly one match -> resolves and imports
    src = (GOLDEN / "transcript.jsonl").read_bytes()
    (proj / "proj-a" / "deadbeef-0000.jsonl").write_bytes(src)
    summary = import_session("deadbeef-0000", tmp_path / "out1")
    assert summary["mode"] == "imported" and summary["num_turns"] > 0

    # multiple matches -> clear error listing the candidates
    (proj / "proj-b" / "deadbeef-0000.jsonl").write_bytes(src)
    with pytest.raises(ValueError, match="matches 2 transcripts"):
        import_session("deadbeef-0000", tmp_path / "out2")
