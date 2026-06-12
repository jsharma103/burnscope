"""hooks.py — PreToolUse dedup hook for Read (fix #1).

The hook hashes the file's CURRENT bytes at read time. If those bytes are byte-identical to a file
the agent already read this session, the read is DENIED with a reason the model obeys — the content
is already in its context. Because we hash CURRENT bytes every time, ANY edit (by the agent or
anyone) changes the hash and the read goes straight through: that is the freshness guarantee
(eval gate G1). Partial reads (offset/limit) and unreadable paths are always allowed and never
recorded.

State is keyed on sha256(file_bytes) -> {path, turn} (raw-file-bytes hash space — deliberately
SEPARATE from the analyzer's formatted-tool-result hash space; the two are never compared).
"""
import hashlib
import json
import os
from pathlib import Path

DENY_TEMPLATE = (
    "Redundant read blocked: {path} is byte-identical to your earlier read (sha {sha12}). "
    "The file has not changed — use the copy already in your context. Do not retry this read."
)


def _assistant_turns(transcript_path: str) -> int:
    """Best-effort current turn = count of distinct assistant message.ids so far in the transcript."""
    try:
        ids = []
        for line in Path(transcript_path).read_text().splitlines():
            if not line.strip():
                continue
            e = json.loads(line)
            if e.get("type") == "assistant" and not e.get("isSidechain"):
                mid = e.get("message", {}).get("id")
                if mid and mid not in ids:
                    ids.append(mid)
        return len(ids)
    except OSError:
        return 0


def make_dedup_hook(out_dir: Path, cwd: Path):
    """Build the PreToolUse Read dedup hook. Closure holds per-session state + a log writer."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "hook_log.jsonl"
    seen: dict[str, dict] = {}        # sha256(file_bytes) -> {"path": str, "turn": int}
    state = {"calls": 0}              # fallback turn counter when no transcript is available

    def log(turn, path, sha12, decision, prior_turn, reason):
        rec = {"turn_approx": turn, "path": path, "sha12": sha12,
               "decision": decision, "prior_turn": prior_turn, "reason": reason}
        with log_path.open("a") as f:
            f.write(json.dumps(rec) + "\n")

    async def hook(input_data, tool_use_id, context):
        state["calls"] += 1
        tool_input = input_data.get("tool_input", {}) or {}
        file_path = tool_input.get("file_path")
        offset, limit = tool_input.get("offset"), tool_input.get("limit")

        transcript = input_data.get("transcript_path")
        turn = _assistant_turns(transcript) if transcript else 0
        if not turn:
            turn = state["calls"]

        # Partial reads are never deduped (the model asked for a slice, not the whole file).
        if offset is not None or limit is not None:
            log(turn, file_path, None, "allow", None, "partial")
            return {}

        base_cwd = input_data.get("cwd") or str(cwd)
        path = file_path if (file_path and os.path.isabs(file_path)) else os.path.join(base_cwd, file_path or "")

        try:
            data = Path(path).read_bytes()
        except OSError:
            log(turn, file_path, None, "allow", None, "unreadable")  # never record an unreadable path
            return {}

        sha = hashlib.sha256(data).hexdigest()
        if sha in seen:
            prior = seen[sha]
            log(turn, file_path, sha[:12], "deny", prior["turn"], "byte-identical")
            return {"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": DENY_TEMPLATE.format(path=file_path, sha12=sha[:12]),
            }}

        seen[sha] = {"path": file_path, "turn": turn}
        log(turn, file_path, sha[:12], "allow", None, "first-read")
        return {}

    return hook
