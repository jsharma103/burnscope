"""Import-path evals (post-S13 usability: `burnscope import`):
  (a) importing a transcript yields a trace.jsonl that passes the Appendix-A validator,
      with mode "imported" and null cost/pytest (not derivable)
  (b) analysis.json is produced with a nonzero exact total
  (c) flame.html renders fully offline (zero http refs) and the stats header tolerates
      the nulls ("n/a", never a fake $0 / failing badge)
  (d) regression guard: the run-path parser (`parse_transcript`) still reproduces a
      committed expected trace.jsonl BYTE-FOR-BYTE from the same transcript
  (e) session-id resolution: zero glob matches and ambiguous matches error clearly

These tests run against a small SYNTHETIC, PII-free transcript fixture committed under
``evals/synthetic/`` — handcrafted to exercise the parser realistically (a split-line
turn sharing one message.id, a skipped sidechain, a byte-identical re-read for redundant
grouping, a non-Read orientation tool). No real session data is involved.
"""
import json
from pathlib import Path

import pytest

from burnscope import cli
from burnscope.capture import import_session, parse_transcript, validate_trace

ROOT = Path(__file__).resolve().parents[1]
SYNTH = ROOT / "evals" / "synthetic"
TRANSCRIPT = SYNTH / "sample_transcript.jsonl"
EXPECTED_TRACE = SYNTH / "expected_trace.jsonl"

# The first user-text line of the synthetic transcript. ``import`` derives task_text from it,
# and the byte-identical guard hashes it into the meta's task_sha12 — keep them in lockstep.
TASK_TEXT = "Add a docstring to the greet function in greet.py and confirm the repo layout."


def _events(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def test_import_golden_transcript_end_to_end(tmp_path):
    out_dir = tmp_path / "imported"
    rc = cli.main(["import", str(TRANSCRIPT), "--out", str(out_dir)])
    assert rc == 0

    # transcript copied alongside the artifacts
    assert (out_dir / "transcript.jsonl").read_bytes() == TRANSCRIPT.read_bytes()

    # trace.jsonl passes the Appendix-A validator
    assert validate_trace(out_dir / "trace.jsonl") == []
    events = _events(out_dir / "trace.jsonl")
    meta, result = events[0], events[-1]
    assert meta["mode"] == "imported"
    assert meta["model"].startswith("claude-")  # read from the transcript, not "unknown"
    assert result["total_cost_usd"] is None     # transcript lines carry usage, never cost
    assert result["pytest_passed"] is None       # no run -> no ground-truth outcome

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
    """Feed parse_transcript the synthetic transcript with the exact params recorded in the
    committed expected trace and require byte-identical output — proves the parser output is
    stable (the run-path contract is unchanged by any refactor)."""
    import hashlib

    committed = EXPECTED_TRACE.read_bytes()
    events = _events(EXPECTED_TRACE)
    meta, result = events[0], events[-1]
    # the committed expected trace's meta was produced from TASK_TEXT — guard that link
    assert hashlib.sha256(TASK_TEXT.encode()).hexdigest()[:12] == meta["task_sha12"]

    out = tmp_path / "trace.jsonl"
    parse_transcript(
        transcript_path=TRANSCRIPT,
        trace_path=out,
        mode=meta["mode"],
        model=meta["model"],
        task_text=TASK_TEXT,
        repo_name=meta["repo"],
        hook_log=tmp_path / "hook_log.jsonl",  # absent, exactly like an import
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
    src = TRANSCRIPT.read_bytes()
    (proj / "proj-a" / "deadbeef-0000.jsonl").write_bytes(src)
    summary = import_session("deadbeef-0000", tmp_path / "out1")
    assert summary["mode"] == "imported" and summary["num_turns"] > 0

    # multiple matches -> clear error listing the candidates
    (proj / "proj-b" / "deadbeef-0000.jsonl").write_bytes(src)
    with pytest.raises(ValueError, match="matches 2 transcripts"):
        import_session("deadbeef-0000", tmp_path / "out2")
