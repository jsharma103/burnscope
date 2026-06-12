"""Unit evals for the dedup hook (PLAN S9). Drives the hook function directly against a tmp dir.

Case 2 is the FRESHNESS INVARIANT (eval gate G1): a tool that blocks fresh reads would cause bugs
while claiming savings — that is the demo killing itself. If it ever fails, stop and fix it.
"""
import asyncio
from pathlib import Path

from burnscope.hooks import make_dedup_hook


def _read(hook, file_path, *, offset=None, limit=None, cwd="/"):
    tool_input = {"file_path": str(file_path)}
    if offset is not None:
        tool_input["offset"] = offset
    if limit is not None:
        tool_input["limit"] = limit
    inp = {"tool_name": "Read", "tool_input": tool_input, "cwd": cwd}
    return asyncio.run(hook(inp, "tid", None))


def _denied(result) -> bool:
    return result.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"


def _hook(tmp_path):
    return make_dedup_hook(out_dir=tmp_path / "out", cwd=tmp_path)


def test_1_identical_bytes_read_twice_second_denied(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("content A\n")
    hook = _hook(tmp_path)
    assert not _denied(_read(hook, f))   # first read allowed
    assert _denied(_read(hook, f))       # byte-identical re-read DENIED


def test_2_modified_file_allowed_FRESHNESS_G1(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("content A\n")
    hook = _hook(tmp_path)
    assert not _denied(_read(hook, f))   # first read allowed
    f.write_text("content B (edited)\n")  # bytes change
    assert not _denied(_read(hook, f))   # MUST be allowed — fresh content, never blocked


def test_3_modified_back_to_original_denied_again(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("content A\n")
    hook = _hook(tmp_path)
    assert not _denied(_read(hook, f))      # allowed, sha(A) recorded
    f.write_text("content B\n")
    assert not _denied(_read(hook, f))      # allowed, sha(B) recorded (freshness)
    f.write_text("content A\n")             # reverted to original bytes
    assert _denied(_read(hook, f))          # DENIED again — hash-based, not mtime-based


def test_4_partial_read_always_allowed(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("content A\n")
    hook = _hook(tmp_path)
    assert not _denied(_read(hook, f))                       # full read allowed + recorded
    assert not _denied(_read(hook, f, offset=0, limit=5))    # partial read of same file: ALLOWED


def test_5_nonexistent_file_allowed(tmp_path):
    hook = _hook(tmp_path)
    missing = tmp_path / "does_not_exist.py"
    assert not _denied(_read(hook, missing))   # unreadable -> allowed, nothing recorded
    # and a later real file with identical-to-nothing content is unaffected
    f = tmp_path / "real.py"
    f.write_text("x\n")
    assert not _denied(_read(hook, f))
