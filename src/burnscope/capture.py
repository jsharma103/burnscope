"""capture.py — the ONLY module that touches the SDK.

Runs an agent session against a *copy* of a repo in a tmp dir, locates the on-disk session
transcript, and parses it into the trace.jsonl contract (Appendix A). Everything downstream
(analyze/render) consumes trace.jsonl and never imports the SDK — this is the single seam.

Key transcript facts (verified in S0/S1, see NOTES.md):
  * Transcript lives at ~/.claude/projects/*/<session_id>.jsonl. The dir name is a lossy mangling
    of cwd, so we GLOB by the unique session_id rather than reconstruct the path.
  * One API turn spans MULTIPLE assistant JSONL lines sharing the same message.id (e.g. a thinking
    line + a tool_use line), and those lines carry identical usage. Turn = unique message.id in
    order of first appearance; usage is taken ONCE per id; content blocks are unioned.
  * Sidechain entries (isSidechain=true) are skipped.
"""
import asyncio
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

# NOTE: claude_agent_sdk is imported lazily inside the live-run path (run_session / _drive),
# NOT at module scope. This keeps `import burnscope.capture` (and therefore `burnscope import`
# / analyze / render / compare) SDK-free — the SDK is only needed for live `run`/`demo`.

# Whitelist: localization + edit + shell. Excludes Task/subagents and web tools on purpose
# (keeps runs cheap, predictable, and sidechain-free — see PLAN S4 step 2).
ALLOWED_TOOLS = ["Read", "Edit", "Write", "Grep", "Glob", "Bash"]
DISALLOWED_TOOLS = ["Task", "WebSearch", "WebFetch"]

_USAGE_KEYS = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)


def est_tokens(content_chars: int) -> int:
    """Token estimate used everywhere for attribution: ceil(chars / 4). Estimates attribute; they
    never replace the measured usage totals."""
    return math.ceil(content_chars / 4)


def _fingerprint(d: Path) -> dict[str, str]:
    """Map of relpath -> sha256(bytes) for every file under d (for escape detection)."""
    fp = {}
    for p in sorted(Path(d).rglob("*")):
        if p.is_file():
            fp[str(p.relative_to(d))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return fp


def _restore_source(repo_dir: Path, pristine: Path) -> None:
    """Restore repo_dir to the pristine snapshot (used only if an agent escaped and mutated it)."""
    shutil.rmtree(repo_dir)
    shutil.copytree(pristine, repo_dir)


# --------------------------------------------------------------------------- run

def run_session(task_text: str, repo_dir: Path, out_dir: Path, fixes: bool,
                model: str, max_turns: int = 50) -> dict:
    """Run one agent session and write raw.jsonl, transcript.jsonl, trace.jsonl, summary.json.

    Returns the summary dict. Never mutates ``repo_dir`` (it is copied to a tmp workdir first).
    """
    from claude_agent_sdk import ClaudeAgentOptions, HookMatcher  # SDK only on the live path

    repo_dir = Path(repo_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    mode = "fixed" if fixes else "baseline"

    # 1. Fresh tmp copy of the repo — the agent only ever touches this.
    work = Path(tempfile.mkdtemp(prefix=f"burnscope_{mode}_"))
    work_repo = work / repo_dir.name
    shutil.copytree(repo_dir, work_repo)

    # Safety net: a pristine snapshot of the SOURCE. An agent with Bash can `find` its way to the
    # real repo and edit it (the tmp copy lives outside $HOME, so a $HOME-wide find misses it and
    # hits the source). We compare against this snapshot afterward and RESTORE if anything changed,
    # guaranteeing repo_dir is never left mutated (the frozen "never mutate demo_repo" invariant).
    pristine_root = Path(tempfile.mkdtemp(prefix="burnscope_pristine_"))
    pristine = pristine_root / repo_dir.name
    shutil.copytree(repo_dir, pristine)
    src_before = _fingerprint(repo_dir)

    try:
        # 2. Optional fixes: prepend the repo map to the task, attach the dedup hook.
        hooks_arg = None
        prompt = task_text
        if fixes:
            from burnscope import hooks, repomap  # local import; only needed on the fixed path

            repo_map = repomap.build_repo_map(work_repo)
            prompt = (f"{task_text}\n\n## Repository map\n"
                      f"(All paths are relative to your current working directory — work there; "
                      f"do not search the wider filesystem.)\n\n{repo_map}\n")
            dedup_hook = hooks.make_dedup_hook(out_dir=out_dir, cwd=work_repo)
            hooks_arg = {"PreToolUse": [HookMatcher(matcher="Read", hooks=[dedup_hook])]}

        options = ClaudeAgentOptions(
            cwd=str(work_repo),
            allowed_tools=ALLOWED_TOOLS,
            disallowed_tools=DISALLOWED_TOOLS,
            permission_mode="bypassPermissions",
            max_turns=max_turns,
            model=model,
            hooks=hooks_arg,
        )

        raw_path = out_dir / "raw.jsonl"
        started = time.time()
        result = asyncio.run(_drive(prompt, options, raw_path))
        wall_s = time.time() - started

        if result is None:
            raise RuntimeError("session produced no ResultMessage — see raw.jsonl")

        session_id = result.session_id

        # 4. Locate + copy the transcript (glob by session_id).
        transcript_src = _find_transcript(session_id)
        transcript_dst = out_dir / "transcript.jsonl"
        shutil.copyfile(transcript_src, transcript_dst)

        # 5. Parse transcript -> trace.jsonl.
        duration_s = (result.duration_ms / 1000.0) if getattr(result, "duration_ms", None) else wall_s
        pytest_passed, pytest_output = _run_pytest(work_repo)  # 6. ground-truth outcome
        (out_dir / "pytest_output.txt").write_text(pytest_output)

        # Escape detection: did the agent mutate the SOURCE during the run?
        escaped = _fingerprint(repo_dir) != src_before
        if escaped:
            print(f"[capture] WARNING: agent escaped the tmp sandbox and mutated the SOURCE repo "
                  f"({repo_dir}); this run is INVALID (its fix landed outside the measured copy).")

        trace_path = out_dir / "trace.jsonl"
        num_turns, usage_totals = parse_transcript(
            transcript_path=transcript_dst,
            trace_path=trace_path,
            mode=mode,
            model=model,
            task_text=task_text,
            repo_name=repo_dir.name,
            hook_log=out_dir / "hook_log.jsonl",
            total_cost_usd=result.total_cost_usd,
            pytest_passed=pytest_passed,
            duration_s=duration_s,
        )

        # 7. summary.json
        summary = {
            "mode": mode,
            "model": model,
            "session_id": session_id,
            "pytest_passed": pytest_passed,
            "escaped_to_source": escaped,
            "total_cost_usd": result.total_cost_usd,
            "num_turns": num_turns,
            "result_num_turns": result.num_turns,
            "duration_s": round(duration_s, 2),
            "usage_totals": usage_totals,
            "fixes": fixes,
            "workdir": str(work_repo),
        }
        (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))

        errors = validate_trace(trace_path)
        if errors:
            raise ValueError("trace.jsonl failed validation:\n  " + "\n  ".join(errors))

        print(f"[capture] {mode}: {num_turns} turns, pytest_passed={pytest_passed}, "
              f"${result.total_cost_usd:.4f}, {duration_s:.0f}s -> {out_dir}")
        return summary
    finally:
        # Always leave the source pristine, then drop the snapshot.
        if _fingerprint(repo_dir) != src_before:
            _restore_source(repo_dir, pristine)
        shutil.rmtree(pristine_root, ignore_errors=True)


async def _drive(prompt: str, options: "ClaudeAgentOptions", raw_path: Path) -> "ResultMessage | None":
    """Stream the session, persisting every message repr to raw.jsonl; return the ResultMessage."""
    from claude_agent_sdk import ResultMessage, query  # SDK only on the live path

    result = None
    with raw_path.open("w") as raw:
        async for msg in query(prompt=prompt, options=options):
            raw.write(json.dumps({"type": type(msg).__name__, "repr": repr(msg)}) + "\n")
            if isinstance(msg, ResultMessage):
                result = msg
    return result


def _find_transcript(session_id: str, retries: int = 10, delay: float = 0.4) -> Path:
    """Glob ~/.claude/projects/*/<session_id>.jsonl, retrying briefly for the flush to land."""
    base = Path.home() / ".claude" / "projects"
    for _ in range(retries):
        hits = list(base.glob(f"*/{session_id}.jsonl")) or list(base.glob(f"**/{session_id}.jsonl"))
        if hits:
            return max(hits, key=lambda p: p.stat().st_mtime)
        time.sleep(delay)
    raise FileNotFoundError(f"transcript for session {session_id} not found under {base}")


def _run_pytest(work_repo: Path) -> tuple[bool, str]:
    """Run pytest in the tmp repo as independent ground truth; returns (passed, captured output)."""
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=str(work_repo),
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0, proc.stdout + proc.stderr


# --------------------------------------------------------------- transcript parse

def _tool_result_text(block: dict) -> str:
    """Extract the formatted text a tool_result sends back to the model (what gets re-processed)."""
    content = block.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for c in content:
            if isinstance(c, dict):
                parts.append(c.get("text", "") if c.get("type") == "text" else json.dumps(c, sort_keys=True))
            else:
                parts.append(str(c))
        return "".join(parts)
    if content is None:
        return ""
    return json.dumps(content, sort_keys=True)


def _assistant_out_chars(blocks: list) -> int:
    """Chars of assistant output that re-enters context: text blocks + tool_use input args.

    Excludes thinking blocks (not re-sent on later turns)."""
    total = 0
    for b in blocks:
        if not isinstance(b, dict):
            continue
        t = b.get("type")
        if t == "text":
            total += len(b.get("text", ""))
        elif t == "tool_use":
            total += len(json.dumps(b.get("input", {}), sort_keys=True))
    return total


def parse_transcript(transcript_path: Path, trace_path: Path, mode: str, model: str,
                     task_text: str = "", repo_name: str = "", hook_log: Path | None = None,
                     total_cost_usd: float | None = None, pytest_passed: bool | None = None,
                     duration_s: float = 0.0) -> tuple[int, dict]:
    """Parse an on-disk session transcript into the Appendix-A trace.jsonl.

    Shared by the live `run` path (which passes the ResultMessage's cost + pytest ground truth)
    and the offline `import` path (which has no run context, so cost/pytest stay None).
    Returns (num_turns, usage_totals)."""
    entries = [json.loads(l) for l in transcript_path.read_text().splitlines() if l.strip()]

    # Pass 1: group assistant lines into turns by message.id (in first-appearance order).
    msgid_to_turn: dict[str, int] = {}
    turns: list[dict] = []  # {turn, usage, blocks:[...]}
    tooluse_turn: dict[str, int] = {}  # tool_use_id -> turn that issued it
    tool_results: dict[str, dict] = {}  # tool_use_id -> tool_result block

    for e in entries:
        if e.get("isSidechain"):
            continue
        typ = e.get("type")
        msg = e.get("message")
        if not isinstance(msg, dict):
            continue
        if typ == "assistant":
            mid = msg.get("id")
            if mid is None:
                continue
            if mid not in msgid_to_turn:
                msgid_to_turn[mid] = len(turns) + 1
                turns.append({"turn": len(turns) + 1, "usage": msg.get("usage") or {}, "blocks": []})
            turn = turns[msgid_to_turn[mid] - 1]
            for b in msg.get("content", []):
                turn["blocks"].append(b)
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    tooluse_turn[b.get("id")] = turn["turn"]
        elif typ == "user":
            for b in msg.get("content", []):
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    tool_results[b.get("tool_use_id")] = b

    num_turns = len(turns)
    usage_totals = {k: 0 for k in _USAGE_KEYS}
    for t in turns:
        for k in _USAGE_KEYS:
            usage_totals[k] += int(t["usage"].get(k) or 0)

    # Pass 2: emit the trace.
    task_sha12 = hashlib.sha256(task_text.encode()).hexdigest()[:12]
    with trace_path.open("w") as out:
        def emit(obj):
            out.write(json.dumps(obj) + "\n")

        emit({"event": "meta", "mode": mode, "model": model, "task_sha12": task_sha12, "repo": repo_name})

        for t in turns:
            usage = {k: int(t["usage"].get(k) or 0) for k in _USAGE_KEYS}
            out_chars = _assistant_out_chars(t["blocks"])
            emit({
                "event": "turn", "turn": t["turn"], "usage": usage,
                "out_chars": out_chars, "out_est_tokens": est_tokens(out_chars),
            })
            # tool_call events for this turn's tool_use blocks
            for b in t["blocks"]:
                if not (isinstance(b, dict) and b.get("type") == "tool_use"):
                    continue
                tool = b.get("name")
                inp = b.get("input") or {}
                if tool == "Read":
                    args = {"file_path": inp.get("file_path"),
                            "offset": inp.get("offset"), "limit": inp.get("limit")}
                else:
                    args = inp
                emit({"event": "tool_call", "turn": t["turn"], "id": b.get("id"), "tool": tool, "args": args})
                # the matching tool_result (attributed to the same turn, per Appendix A)
                res = tool_results.get(b.get("id"))
                if res is not None:
                    text = _tool_result_text(res)
                    emit({
                        "event": "tool_result", "turn": t["turn"], "tool_use_id": b.get("id"),
                        "content_sha256": hashlib.sha256(text.encode()).hexdigest(),
                        "content_chars": len(text), "est_tokens": est_tokens(len(text)),
                    })

        # hook decisions (fixed runs only) — copied through from the hook's own log
        if hook_log is not None and hook_log.exists():
            for line in hook_log.read_text().splitlines():
                if not line.strip():
                    continue
                d = json.loads(line)
                emit({
                    "event": "hook_decision", "turn_approx": d.get("turn_approx"), "tool": "Read",
                    "path": d.get("path"), "decision": d.get("decision"),
                    "prior_turn": d.get("prior_turn"), "sha12": d.get("sha12"),
                })

        emit({
            "event": "result", "total_cost_usd": total_cost_usd, "num_turns": num_turns,
            "pytest_passed": pytest_passed, "duration_s": round(duration_s, 2),
            "usage_totals": usage_totals,
        })

    return num_turns, usage_totals


# --------------------------------------------------------------------------- import

def _transcript_duration_s(entries: list[dict]) -> float:
    """Wall-clock span between the first and last transcript timestamps (0.0 if absent)."""
    stamps = []
    for e in entries:
        t = e.get("timestamp")
        if isinstance(t, str):
            try:
                stamps.append(datetime.fromisoformat(t.replace("Z", "+00:00")))
            except ValueError:
                pass
    return (max(stamps) - min(stamps)).total_seconds() if len(stamps) >= 2 else 0.0


def import_session(source: str, out_dir: Path) -> dict:
    """Profile an EXISTING Claude Code session transcript — no agent run, no API spend.

    ``source`` is either a path to a transcript .jsonl, or a session id globbed under
    ~/.claude/projects/*/<id>.jsonl (the same glob the run path uses). Writes
    transcript.jsonl + trace.jsonl (mode "imported") + a minimal summary.json. Cost and
    pytest outcome are not derivable from a transcript (its lines carry usage, not cost),
    so both are null; usage totals stay exact.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    src = Path(source)
    if src.is_file():
        transcript_src = src
    else:
        base = Path.home() / ".claude" / "projects"
        hits = sorted(base.glob(f"*/{source}.jsonl"))
        if not hits:
            raise FileNotFoundError(
                f"{source!r} is not an existing file and no transcript matches "
                f"{base}/*/{source}.jsonl — pass a session id or a transcript path")
        if len(hits) > 1:
            listing = "\n  ".join(str(h) for h in hits)
            raise ValueError(
                f"session id {source!r} matches {len(hits)} transcripts — "
                f"pass the exact path instead:\n  {listing}")
        transcript_src = hits[0]

    transcript_dst = out_dir / "transcript.jsonl"
    if transcript_src.resolve() != transcript_dst.resolve():
        shutil.copyfile(transcript_src, transcript_dst)

    entries = [json.loads(l) for l in transcript_dst.read_text().splitlines() if l.strip()]
    model = next((e["message"]["model"] for e in entries
                  if e.get("type") == "assistant" and isinstance(e.get("message"), dict)
                  and e["message"].get("model")), "unknown")
    task_text = next((e["message"]["content"] for e in entries
                      if e.get("type") == "user" and isinstance(e.get("message"), dict)
                      and isinstance(e["message"].get("content"), str)), "")
    repo_name = next((Path(e["cwd"]).name for e in entries if e.get("cwd")), "")
    duration_s = _transcript_duration_s(entries)

    trace_path = out_dir / "trace.jsonl"
    num_turns, usage_totals = parse_transcript(
        transcript_path=transcript_dst,
        trace_path=trace_path,
        mode="imported",
        model=model,
        task_text=task_text,
        repo_name=repo_name,
        hook_log=None,            # imports have no hook log
        total_cost_usd=None,      # transcript lines carry usage, never cost
        pytest_passed=None,       # no run -> no ground-truth outcome
        duration_s=duration_s,
    )

    summary = {
        "mode": "imported",
        "model": model,
        "source_transcript": str(transcript_src),
        "pytest_passed": None,
        "total_cost_usd": None,
        "num_turns": num_turns,
        "duration_s": round(duration_s, 2),
        "usage_totals": usage_totals,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))

    errors = validate_trace(trace_path)
    if errors:
        raise ValueError("trace.jsonl failed validation:\n  " + "\n  ".join(errors))

    total_input = (usage_totals["input_tokens"] + usage_totals["cache_read_input_tokens"]
                   + usage_totals["cache_creation_input_tokens"])
    print(f"[capture] imported: {num_turns} turns, model={model}, "
          f"{total_input:,} input tokens -> {out_dir}")
    return summary


# ------------------------------------------------------------------- validator

def validate_trace(trace_path: Path) -> list[str]:
    """Tiny Appendix-A validator. Returns a list of human-readable errors ([] == valid)."""
    errors: list[str] = []
    events = []
    for i, line in enumerate(trace_path.read_text().splitlines()):
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError as exc:
            errors.append(f"line {i}: invalid JSON ({exc})")
    if not events:
        return ["trace is empty"]

    if events[0].get("event") != "meta":
        errors.append("first event must be 'meta'")
    if events[-1].get("event") != "result":
        errors.append("last event must be 'result'")

    seen_turns, tool_call_ids = set(), set()
    for e in events:
        ev = e.get("event")
        if ev == "turn":
            if not isinstance(e.get("turn"), int):
                errors.append("turn event missing int 'turn'")
            for k in _USAGE_KEYS:
                if k not in e.get("usage", {}):
                    errors.append(f"turn {e.get('turn')} usage missing '{k}'")
            seen_turns.add(e.get("turn"))
        elif ev == "tool_call":
            if e.get("id") is None:
                errors.append(f"tool_call (turn {e.get('turn')}) missing 'id'")
            tool_call_ids.add(e.get("id"))
            if e.get("tool") == "Read":
                for k in ("file_path", "offset", "limit"):
                    if k not in e.get("args", {}):
                        errors.append(f"Read tool_call {e.get('id')} args missing '{k}'")
        elif ev == "tool_result":
            for k in ("content_sha256", "content_chars", "est_tokens", "tool_use_id"):
                if k not in e:
                    errors.append(f"tool_result missing '{k}'")
            if e.get("tool_use_id") not in tool_call_ids:
                errors.append(f"tool_result references unknown tool_use_id {e.get('tool_use_id')}")
        elif ev in ("meta", "hook_decision", "result"):
            pass
        else:
            errors.append(f"unknown event type: {ev!r}")

    if not seen_turns:
        errors.append("no turn events found")
    elif sorted(seen_turns) != list(range(1, max(seen_turns) + 1)):
        errors.append(f"turn indices not contiguous 1..N: {sorted(seen_turns)}")
    return errors
