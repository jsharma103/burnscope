"""E2E eval — the honest version of the demo claim (PLAN S12).

Per trial: fresh baseline run + fixed run (same task/repo, differing only by the two fixes).
Collect outcome + token + cost + turn metrics, then assert four gates and report the distribution.

  G1 FRESHNESS (hard): in each fixed trace, zero hook denials for a path that had an Edit/Write
                       between the prior-read turn and the deny turn. (Hash-of-current-bytes makes
                       this true by construction; the gate proves it empirically.)
  G2 OUTCOME:          fixed pytest pass count >= baseline pass count across trials.
  G3 SAVINGS:          median token reduction >= 20% (report median + range; target 35-50%).
  G4 RENDER:           every trial's analyses satisfy the render invariants (sums + offline).

Usage:  uv run python evals/run_e2e.py --trials 3
Cost:   ~2 agent runs per trial (~$0.40/trial on sonnet). Nonzero exit if any gate fails.
"""
import argparse
import json
import os
import statistics
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

# allow running as a script from the repo root
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from burnscope import analyze, capture, render  # noqa: E402
from burnscope.render import CAT_ORDER  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _basename(p):
    return os.path.basename(p) if p else p


def check_freshness(events: list[dict]) -> tuple[bool, list]:
    """G1: no deny for a path edited between its prior read and the deny (compared by basename)."""
    edits = defaultdict(list)
    for e in events:
        if e.get("event") == "tool_call" and e.get("tool") in ("Edit", "Write"):
            fp = (e.get("args") or {}).get("file_path")
            if fp:
                edits[_basename(fp)].append(e["turn"])
    violations = []
    for e in events:
        if e.get("event") == "hook_decision" and e.get("decision") == "deny":
            name = _basename(e.get("path"))
            prior, deny = e.get("prior_turn"), e.get("turn_approx")
            for et in edits.get(name, []):
                if prior is not None and deny is not None and prior < et <= deny:
                    violations.append({"path": e.get("path"), "prior": prior, "edit": et, "deny": deny})
    return len(violations) == 0, violations


def check_render(analysis: dict) -> bool:
    """G4: level2 == level1 == total within 2%, no negatives, render produces no http refs."""
    level0 = analysis["level0_total"]
    fp, cy = analysis["flamegraph"]["first_pass"], analysis["flamegraph"]["carry"]
    if level0 <= 0:
        return False
    if abs((fp["total"] + cy["total"]) - level0) > 0.02 * level0:
        return False
    l2 = sum(parent["categories"][c]["value"] for parent in (fp, cy) for c in CAT_ORDER)
    if abs(l2 - level0) > 0.02 * level0:
        return False
    for parent in (fp, cy):
        if parent["total"] < 0 or any(parent["categories"][c]["value"] < 0 for c in CAT_ORDER):
            return False
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / "analysis.json").write_text(json.dumps(analysis))
        out = render.render(Path(td))
        if "http" in out.read_text().lower():
            return False
    return True


def _run_clean(task_text, repo, out_dir, fixes, model, max_retries=2):
    """Run a session, retrying if the agent escaped the sandbox (mutated the source repo)."""
    for attempt in range(max_retries + 1):
        summary = capture.run_session(task_text, repo, out_dir, fixes=fixes, model=model)
        if not summary.get("escaped_to_source"):
            return summary
        print(f"  (retrying {'fixed' if fixes else 'baseline'} — sandbox escape, attempt {attempt + 1})")
    print("  WARNING: still escaping after retries; proceeding with last run.")
    return summary


def run_trials(n: int, model: str, base_out: Path) -> list[dict]:
    task_text = (ROOT / "tasks" / "fix_tests.md").read_text()
    repo = ROOT / "demo_repo"
    trials = []
    for i in range(1, n + 1):
        print(f"\n===== trial {i}/{n} =====")
        bdir, fdir = base_out / f"trial{i}" / "baseline", base_out / f"trial{i}" / "fixed"
        _run_clean(task_text, repo, bdir, fixes=False, model=model)
        _run_clean(task_text, repo, fdir, fixes=True, model=model)
        ba, fa = analyze.analyze(bdir), analyze.analyze(fdir)
        b_tok, f_tok = ba["level0_total"], fa["level0_total"]
        b_cost = ba["headline"]["total_cost_usd"] or 0.0
        f_cost = fa["headline"]["total_cost_usd"] or 0.0
        fixed_events = analyze.load_trace(fdir / "trace.jsonl")
        fresh_ok, fresh_viol = check_freshness(fixed_events)
        trials.append({
            "trial": i,
            "baseline": {"tokens": b_tok, "cost": b_cost, "turns": ba["headline"]["num_turns"],
                          "pytest_passed": ba["headline"]["pytest_passed"]},
            "fixed": {"tokens": f_tok, "cost": f_cost, "turns": fa["headline"]["num_turns"],
                       "pytest_passed": fa["headline"]["pytest_passed"]},
            "token_reduction_pct": round((b_tok - f_tok) / b_tok * 100, 1) if b_tok else 0.0,
            "cost_reduction_pct": round((b_cost - f_cost) / b_cost * 100, 1) if b_cost else 0.0,
            "freshness_ok": fresh_ok, "freshness_violations": fresh_viol,
            "render_ok": check_render(ba) and check_render(fa),
        })
    return trials


def evaluate(trials: list[dict]) -> dict:
    reductions = [t["token_reduction_pct"] for t in trials]
    base_pass = sum(t["baseline"]["pytest_passed"] for t in trials)
    fixed_pass = sum(t["fixed"]["pytest_passed"] for t in trials)
    g1 = all(t["freshness_ok"] for t in trials)
    g2 = fixed_pass >= base_pass
    g3 = statistics.median(reductions) >= 20.0
    g4 = all(t["render_ok"] for t in trials)
    return {
        "gates": {"G1_freshness": g1, "G2_outcome": g2, "G3_savings": g3, "G4_render": g4},
        "passed": g1 and g2 and g3 and g4,
        "median_token_reduction_pct": round(statistics.median(reductions), 1),
        "token_reduction_range": [min(reductions), max(reductions)],
        "baseline_pass_count": base_pass, "fixed_pass_count": fixed_pass, "n_trials": len(trials),
    }


def markdown_table(trials: list[dict], summary: dict) -> str:
    rows = ["| trial | baseline tok | fixed tok | reduction | turns (b→f) | pytest (b/f) |",
            "|------:|------:|------:|------:|:----:|:----:|"]
    for t in trials:
        rows.append(f"| {t['trial']} | {t['baseline']['tokens']:,} | {t['fixed']['tokens']:,} | "
                    f"{t['token_reduction_pct']}% | {t['baseline']['turns']}→{t['fixed']['turns']} | "
                    f"{'✓' if t['baseline']['pytest_passed'] else '✗'}/"
                    f"{'✓' if t['fixed']['pytest_passed'] else '✗'} |")
    g = summary["gates"]
    rows += ["", f"**Median token reduction: {summary['median_token_reduction_pct']}%** "
                 f"(range {summary['token_reduction_range'][0]}–{summary['token_reduction_range'][1]}%)",
             "",
             f"- G1 freshness: {'PASS' if g['G1_freshness'] else 'FAIL'}",
             f"- G2 outcome (fixed pass ≥ baseline pass): {'PASS' if g['G2_outcome'] else 'FAIL'} "
             f"({summary['fixed_pass_count']}/{summary['n_trials']} vs {summary['baseline_pass_count']}/{summary['n_trials']})",
             f"- G3 savings (median ≥ 20%): {'PASS' if g['G3_savings'] else 'FAIL'}",
             f"- G4 render invariants: {'PASS' if g['G4_render'] else 'FAIL'}",
             "", f"**{'ALL GATES PASS' if summary['passed'] else 'GATES FAILED'}**"]
    return "\n".join(rows)


def main():
    ap = argparse.ArgumentParser(description="Burnscope e2e eval gates")
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--model", default="claude-sonnet-4-6")
    ap.add_argument("--out", default="out/e2e")
    args = ap.parse_args()

    base_out = ROOT / args.out
    trials = run_trials(args.trials, args.model, base_out)
    summary = evaluate(trials)
    results = {"summary": summary, "trials": trials, "model": args.model}

    (ROOT / "evals" / "results.json").write_text(json.dumps(results, indent=2))
    md = markdown_table(trials, summary)
    (ROOT / "evals" / "results.md").write_text(md + "\n")
    print("\n" + md)
    sys.exit(0 if summary["passed"] else 1)


if __name__ == "__main__":
    main()
