"""analyze.py — trace.jsonl -> analysis.json (Appendix B math, implemented exactly).

The flamegraph describes INPUT-side spend:

  Level 0  total input paid (EXACT) = Σ over turns of
           (input_tokens + cache_read_input_tokens + cache_creation_input_tokens)
  Level 1  first_pass (each context item processed once on entry) vs
           carry      (the same items re-processed on every later turn)
  Level 2  task_and_system | orientation | reads_unique | reads_redundant | agent_output

For each context item i that enters at turn t_i with estimated size S_i (Appendix B):
    first_pass(i) = S_i
    carry(i)      = S_i * (T - t_i)        # re-processed on each of the T - t_i later turns
Estimated level-1/2 sums are normalized by a single scale factor so they total the EXACT level-0
number. Output tokens and cost are reported as exact stats ALONGSIDE, never inside the flamegraph.

Honesty notes (see footer + NOTES.md):
  * Totals are exact (API usage). Attribution is proportional (char/4 estimates, normalized).
  * The task_and_system block can't be char-counted (the SDK system prompt is hidden), so its size
    is taken from the measured turn-1 establishment (input+cache_read+cache_creation of turn 1) —
    the only category sized from measured tokens rather than char/4. Reads/orientation/agent_output
    are char/4. Normalization rescales everything to the exact total either way.
  * A re-read is waste ONLY if it is byte-identical to a prior read of the SAME path. Grouping is by
    (file_path, content_sha256); partial reads (offset/limit set) are excluded from grouping.
"""
import json
from collections import defaultdict
from pathlib import Path

CATEGORIES = ["task_and_system", "orientation", "reads_unique", "reads_redundant", "agent_output"]
WORK_CATEGORIES = {"task_and_system", "reads_unique", "agent_output"}
WASTE_CATEGORIES = {"orientation", "reads_redundant"}


def load_trace(path: Path) -> list[dict]:
    return [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]


def _is_partial(args: dict) -> bool:
    return args.get("offset") is not None or args.get("limit") is not None


def build_analysis(events: list[dict]) -> dict:
    """Pure function: trace events -> analysis dict. Exposed for unit tests (S7)."""
    meta = next((e for e in events if e.get("event") == "meta"), {})
    result = next((e for e in events if e.get("event") == "result"), {})
    turns = sorted((e for e in events if e.get("event") == "turn"), key=lambda e: e["turn"])
    tool_calls = {e["id"]: e for e in events if e.get("event") == "tool_call"}
    tool_results = [e for e in events if e.get("event") == "tool_result"]

    T = len(turns)
    if T == 0:
        raise ValueError("trace has no turn events")

    # ---- Level 0: exact total input paid -------------------------------------------------
    def turn_input(u: dict) -> int:
        return int(u.get("input_tokens", 0)) + int(u.get("cache_read_input_tokens", 0)) + \
            int(u.get("cache_creation_input_tokens", 0))

    level0 = sum(turn_input(t["usage"]) for t in turns)

    # ---- Build context items: (category, size S, entry turn t) ---------------------------
    items: list[tuple[str, float, int]] = []

    # task_and_system enters at turn 1; sized from the measured turn-1 establishment.
    items.append(("task_and_system", float(turn_input(turns[0]["usage"])), 1))

    # agent_output: each turn's text + tool_use args re-enter context (char/4 estimate).
    for t in turns:
        items.append(("agent_output", float(t.get("out_est_tokens", 0)), t["turn"]))

    # tool_results: reads (grouped) vs orientation (everything else).
    full_reads: list[dict] = []  # {key, path, sha, t, S}
    for tr in tool_results:
        tc = tool_calls.get(tr.get("tool_use_id"))
        tool = tc.get("tool") if tc else None
        S = float(tr.get("est_tokens", 0))
        t = tr["turn"]
        if tool == "Read":
            args = (tc or {}).get("args", {})
            if _is_partial(args):
                items.append(("reads_unique", S, t))  # partial reads never grouped -> always unique
            else:
                full_reads.append({
                    "key": (args.get("file_path"), tr.get("content_sha256")),
                    "path": args.get("file_path"), "sha": tr.get("content_sha256"), "t": t, "S": S,
                })
        else:
            items.append(("orientation", S, t))

    # Group full reads by (path, sha): earliest is unique, the rest are byte-identical re-reads.
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for fr in full_reads:
        groups[fr["key"]].append(fr)

    redundant_groups = []
    for key, occ in groups.items():
        occ_sorted = sorted(occ, key=lambda x: x["t"])
        for i, fr in enumerate(occ_sorted):
            items.append(("reads_unique" if i == 0 else "reads_redundant", fr["S"], fr["t"]))
        if len(occ_sorted) > 1:
            wasted_raw = sum(fr["S"] + fr["S"] * (T - fr["t"]) for fr in occ_sorted[1:])
            redundant_groups.append({
                "path": key[0], "sha12": (key[1] or "")[:12],
                "turns": [fr["t"] for fr in occ_sorted],
                "n_reads": len(occ_sorted),
                "est_wasted_raw": wasted_raw,
            })

    # ---- First-pass / carry per category (pre-normalization) -----------------------------
    fp = {c: 0.0 for c in CATEGORIES}
    cy = {c: 0.0 for c in CATEGORIES}
    for cat, S, t in items:
        fp[cat] += S
        cy[cat] += S * (T - t)
    fp_total = sum(fp.values())
    cy_total = sum(cy.values())
    raw_total = fp_total + cy_total
    scale = (level0 / raw_total) if raw_total > 0 else 0.0

    def scaled(x: float) -> float:
        return round(x * scale, 1)

    flamegraph = {
        "first_pass": {
            "total_raw": round(fp_total, 2), "total": scaled(fp_total),
            "categories": {c: {"raw": round(fp[c], 2), "value": scaled(fp[c])} for c in CATEGORIES},
        },
        "carry": {
            "total_raw": round(cy_total, 2), "total": scaled(cy_total),
            "categories": {c: {"raw": round(cy[c], 2), "value": scaled(cy[c])} for c in CATEGORIES},
        },
    }

    # redundant groups: scale the wasted estimate; sort biggest-first for the table.
    for g in redundant_groups:
        g["est_wasted"] = scaled(g["est_wasted_raw"])
        g["est_wasted_raw"] = round(g["est_wasted_raw"], 2)
    redundant_groups.sort(key=lambda g: g["est_wasted_raw"], reverse=True)

    redundant_raw = fp["reads_redundant"] + cy["reads_redundant"]
    carry_pct = round(100 * cy_total / raw_total, 1) if raw_total else 0.0
    redundant_pct = round(100 * redundant_raw / raw_total, 1) if raw_total else 0.0

    usage_totals = result.get("usage_totals", {})
    per_turn = [{
        "turn": t["turn"],
        "input_tokens": int(t["usage"].get("input_tokens", 0)),
        "output_tokens": int(t["usage"].get("output_tokens", 0)),
        "cache_read_input_tokens": int(t["usage"].get("cache_read_input_tokens", 0)),
        "cache_creation_input_tokens": int(t["usage"].get("cache_creation_input_tokens", 0)),
        "total_input": turn_input(t["usage"]),
    } for t in turns]

    return {
        "meta": meta,
        "headline": {
            "total_tokens_processed": level0,
            "total_output_tokens": int(usage_totals.get("output_tokens", 0)),
            "total_cost_usd": result.get("total_cost_usd"),
            "num_turns": T,
            "duration_s": result.get("duration_s"),
            "pytest_passed": result.get("pytest_passed"),
            "carry_pct": carry_pct,
            "redundant_pct": redundant_pct,
        },
        "level0_total": level0,
        "scale": scale,
        "flamegraph": flamegraph,
        "redundant_groups": redundant_groups,
        "per_turn": per_turn,
        "usage_totals": usage_totals,
    }


def analyze(out_dir: Path) -> dict:
    """Read out_dir/trace.jsonl, compute analysis, write out_dir/analysis.json."""
    out_dir = Path(out_dir)
    events = load_trace(out_dir / "trace.jsonl")
    analysis = build_analysis(events)
    (out_dir / "analysis.json").write_text(json.dumps(analysis, indent=2))
    h = analysis["headline"]
    print(f"[analyze] {analysis['meta'].get('mode')}: {h['total_tokens_processed']:,} tokens "
          f"({h['carry_pct']}% carry, {h['redundant_pct']}% redundant), "
          f"{h['num_turns']} turns, pytest={h['pytest_passed']} -> analysis.json")
    return analysis
