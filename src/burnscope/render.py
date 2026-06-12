"""render.py — analysis.json -> self-contained offline HTML.

Pure HTML/CSS: the flamegraph is percentage-width <div>s styled to read as stacked bars (no JS, no
SVG library, no network references at all — everything renders offline). Two levels deep:
  level 1  first_pass (work done once)  vs  carry (re-processed every later turn)
  level 2  task_and_system | orientation | reads_unique | reads_redundant | agent_output
Waste categories (carry, orientation, reads_redundant) read warm (red/orange); work categories
(task_and_system, reads_unique, agent_output, first_pass) read cool (blue/green). Hover any segment
for its exact token count.
"""
import html
import json
from pathlib import Path

from burnscope.analyze import build_analysis, load_trace

FOOTER = ("Totals exact (API usage fields); attribution proportional "
          "(char-estimate, normalized to the exact total).")

CAT_LABELS = {
    "task_and_system": "task + system",
    "orientation": "orientation",
    "reads_unique": "reads (unique)",
    "reads_redundant": "reads (redundant)",
    "agent_output": "agent output",
}
CAT_CLASS = {
    "task_and_system": "c-task",
    "orientation": "c-orient",
    "reads_unique": "c-runiq",
    "reads_redundant": "c-rdup",
    "agent_output": "c-output",
}
CAT_ORDER = ["task_and_system", "orientation", "reads_unique", "reads_redundant", "agent_output"]

STYLE = """
:root { --ink:#1a1a1a; --muted:#666; --line:#e3e3e3; --bg:#fbfbfa; --card:#fff; }
* { box-sizing:border-box; }
body { margin:0; padding:32px; background:var(--bg); color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; }
h1 { font-size:26px; margin:0 0 2px; letter-spacing:-0.4px; }
h2 { font-size:17px; margin:28px 0 10px; }
.sub { color:var(--muted); margin:0 0 22px; font-size:14px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:12px;
  padding:20px 22px; margin-bottom:20px; }
.stats { display:flex; flex-wrap:wrap; gap:26px; align-items:baseline; }
.stat .n { font-size:24px; font-weight:650; letter-spacing:-0.5px; }
.stat .l { display:block; font-size:11px; text-transform:uppercase; letter-spacing:.6px; color:var(--muted); }
.badge { padding:3px 10px; border-radius:20px; font-size:13px; font-weight:600; }
.pass { background:#e7f5ec; color:#1b7a3d; } .fail { background:#fde8e8; color:#c62828; }
.flame { font-size:12px; }
.row { display:flex; width:100%; height:44px; margin-bottom:4px; border-radius:6px; overflow:hidden; }
.seg { height:100%; display:flex; align-items:center; padding:0 8px; color:#fff; white-space:nowrap;
  overflow:hidden; font-weight:600; border-right:1px solid rgba(255,255,255,.35); min-width:0; }
.seg:last-child { border-right:0; }
.l0 .seg { background:#37474f; }
.fp { background:#2e7d32; } .cy { background:#e65100; }
.c-task { background:#1565c0; } .c-runiq { background:#2e7d32; } .c-output { background:#00838f; }
.c-orient { background:#ef6c00; } .c-rdup { background:#c62828; }
.legend { display:flex; flex-wrap:wrap; gap:14px; font-size:12px; color:var(--muted); margin-top:8px; }
.legend span { display:inline-flex; align-items:center; gap:6px; }
.sw { width:12px; height:12px; border-radius:3px; display:inline-block; }
table { width:100%; border-collapse:collapse; font-size:14px; }
th,td { text-align:left; padding:8px 10px; border-bottom:1px solid var(--line); }
th { font-size:11px; text-transform:uppercase; letter-spacing:.6px; color:var(--muted); }
td.num { text-align:right; font-variant-numeric:tabular-nums; }
.banner { background:#0f2a1a; color:#eafff0; border-radius:14px; padding:26px 28px; margin:8px 0 24px;
  display:flex; gap:38px; flex-wrap:wrap; align-items:center; }
.banner .big { font-size:40px; font-weight:720; letter-spacing:-1px; }
.banner .lab { font-size:12px; text-transform:uppercase; letter-spacing:.8px; opacity:.8; display:block; }
.foot { color:var(--muted); font-size:12px; margin-top:26px; border-top:1px solid var(--line); padding-top:12px; }
.note { color:var(--muted); font-size:13px; }
.rec { border-left:4px solid var(--line); padding:8px 0 8px 14px; margin:12px 0; }
.rec:first-of-type { margin-top:0; }
.rec-fix { border-left-color:#ef6c00; }
.rec-ok { border-left-color:#1b7a3d; }
.rec-head { display:flex; flex-wrap:wrap; align-items:baseline; gap:10px; }
.rec-title { font-weight:650; font-size:15px; }
.rec-fix .rec-title { color:#b35400; } .rec-ok .rec-title { color:#1b7a3d; }
.rec-chip { font-size:12px; font-weight:600; padding:2px 9px; border-radius:20px;
  background:#fff3e6; color:#b35400; }
.rec-detail { color:var(--muted); font-size:13px; margin-top:3px; line-height:1.45; }
"""


def _fmt(n) -> str:
    return f"{n:,.0f}" if isinstance(n, (int, float)) else str(n)


def _doc(title: str, body: str) -> str:
    return (f"<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            f"<title>{html.escape(title)}</title>\n<style>{STYLE}</style>\n</head>\n"
            f"<body>\n{body}\n</body>\n</html>\n")


def _stats_row(a: dict) -> str:
    h = a["headline"]
    cost = h.get("total_cost_usd")
    # None-tolerant: imported sessions have no cost / pytest outcome -> "n/a", never a fake $0.
    cost_str = "n/a" if cost is None else f"${cost:.4f}"
    pp = h.get("pytest_passed")
    if pp is None:
        badge = '<span class="badge" style="background:#ececec;color:#555">pytest n/a</span>'
    elif pp:
        badge = '<span class="badge pass">pytest green</span>'
    else:
        badge = '<span class="badge fail">pytest failing</span>'
    dur = h.get("duration_s") or 0
    return f"""<div class="card"><div class="stats">
      <div class="stat"><span class="n">{_fmt(h['total_tokens_processed'])}</span><span class="l">input tokens processed</span></div>
      <div class="stat"><span class="n">{cost_str}</span><span class="l">cost (exact)</span></div>
      <div class="stat"><span class="n">{h['num_turns']}</span><span class="l">turns</span></div>
      <div class="stat"><span class="n">{_fmt(dur)}s</span><span class="l">duration</span></div>
      <div class="stat"><span class="n">{h['carry_pct']}%</span><span class="l">carry (re-sent)</span></div>
      <div class="stat"><span class="n">{h['redundant_pct']}%</span><span class="l">redundant reads</span></div>
      <div class="stat">{badge}</div>
    </div></div>"""


def _seg(label: str, value: float, level0: int, css: str, exact_note: str = "") -> str:
    pct = (value / level0 * 100) if level0 else 0.0
    pct = max(pct, 0.0)  # never negative
    title = f"{label}: {_fmt(value)} tokens ({pct:.1f}%)"
    if exact_note:
        title += f" — {exact_note}"
    show = f"{label} · {pct:.0f}%" if pct >= 6 else ""
    return f'<div class="seg {css}" style="width:{pct:.3f}%" title="{html.escape(title)}">{html.escape(show)}</div>'


def _flamegraph(a: dict) -> str:
    level0 = a["level0_total"]
    fp = a["flamegraph"]["first_pass"]
    cy = a["flamegraph"]["carry"]
    # level 2: first_pass children then carry children, ordered consistently
    l2 = []
    for parent in (fp, cy):
        for cat in CAT_ORDER:
            v = parent["categories"][cat]["value"]
            if v > 0:
                l2.append(_seg(CAT_LABELS[cat], v, level0, CAT_CLASS[cat]))
    legend = "".join(
        f'<span><i class="sw {CAT_CLASS[c]}"></i>{CAT_LABELS[c]}</span>' for c in CAT_ORDER)
    return f"""<div class="card flame">
      <div class="row l0"><div class="seg" style="width:100%" title="Total input processed: {_fmt(level0)} tokens">total input processed · {_fmt(level0)} tokens</div></div>
      <div class="row">
        {_seg('first pass', fp['total'], level0, 'fp')}
        {_seg('carry (re-processed every turn)', cy['total'], level0, 'cy')}
      </div>
      <div class="row">{''.join(l2)}</div>
      <div class="legend">{legend}
        <span><i class="sw fp"></i>first pass</span><span><i class="sw cy"></i>carry</span></div>
    </div>"""


def _redundant_table(a: dict) -> str:
    groups = a.get("redundant_groups", [])
    if not groups:
        return ('<div class="card note">No byte-identical re-reads detected in this run — '
                'the waste here is <b>carry</b> (context re-sent every turn) and <b>orientation</b> '
                '(exploring to localize the bug). Both shrink when the agent needs fewer turns.</div>')
    rows = "".join(
        f"<tr><td>{html.escape(str(g['path']))}</td><td class=\"num\">{g['n_reads']}×</td>"
        f"<td class=\"num\">{_fmt(g['est_wasted'])}</td>"
        f"<td>turns {', '.join(map(str, g['turns']))}</td></tr>"
        for g in groups)
    return f"""<div class="card"><h2 style="margin-top:0">Provably-redundant reads (byte-identical)</h2>
      <table><thead><tr><th>file</th><th class="num">times paid</th>
        <th class="num">est. wasted tokens</th><th>read on</th></tr></thead>
      <tbody>{rows}</tbody></table></div>"""


def _load_analysis(out_dir: Path) -> dict:
    out_dir = Path(out_dir)
    aj = out_dir / "analysis.json"
    if aj.exists():
        return json.loads(aj.read_text())
    return build_analysis(load_trace(out_dir / "trace.jsonl"))


def recommendations(a: dict) -> list[dict]:
    """analysis dict -> list of concrete next steps. Pure; exposed for tests.

    Each rec: {"id", "severity": "fix"|"ok", "title", "detail", "est_tokens": int}.

    Thresholds are PRINCIPLED (set once, not reverse-engineered per run):
      * repo_map fires when carry dominates a multi-turn session
        (carry_pct >= 60 AND num_turns >= 8) — re-processing a big prefix many
        times is the classic case a front-loaded repo map shrinks by cutting
        wrong-path turns — OR when orientation alone is a meaningful slice of
        all input (orientation_share >= 0.08), i.e. >=8% of every token paid was
        spent exploring to localize the change.
      * dedup_hook fires whenever ANY byte-identical re-read exists — a single
        provably-redundant read is already pure waste worth a freshness-gated hook.
      * if neither fires, the run has no structural waste flagged -> one "ok" item.
    """
    h = a["headline"]
    carry_pct = h["carry_pct"]
    num_turns = h["num_turns"]
    level0 = a["level0_total"]
    fp_orient = a["flamegraph"]["first_pass"]["categories"]["orientation"]["value"]
    cy_orient = a["flamegraph"]["carry"]["categories"]["orientation"]["value"]
    orientation_total = fp_orient + cy_orient
    orientation_share = (orientation_total / level0) if level0 else 0.0
    groups = a.get("redundant_groups", [])

    recs: list[dict] = []

    if (carry_pct >= 60 and num_turns >= 8) or orientation_share >= 0.08:
        share_pct = orientation_share * 100
        recs.append({
            "id": "repo_map",
            "severity": "fix",
            "title": "Prepend a generated repo map",
            "detail": (
                f"Orientation (grep/glob/ls and other non-Read exploration) cost "
                f"≈{_fmt(orientation_total)} tokens ({share_pct:.1f}% of all input), and "
                f"with carry at {carry_pct}% across {num_turns} turns most of that got "
                f"re-processed every turn. A compact repo map front-loads file structure so the "
                f"agent localizes the change in fewer turns."
            ),
            "est_tokens": round(orientation_total),
        })

    if groups:
        total_reads = sum(g["n_reads"] for g in groups)
        est = round(sum(g["est_wasted"] for g in groups))
        recs.append({
            "id": "dedup_hook",
            "severity": "fix",
            "title": "Enable the byte-identical read-dedup hook",
            "detail": (
                f"{len(groups)} file(s) were re-read byte-identically ({total_reads} redundant "
                f"reads), costing ≈{_fmt(est)} tokens. A PreToolUse dedup hook blocks a read "
                f"only when the file's current bytes match one already in context — any edit "
                f"changes the hash, so it never serves stale data."
            ),
            "est_tokens": est,
        })

    if not recs:
        recs.append({
            "id": "clean",
            "severity": "ok",
            "title": "No structural waste flagged",
            "detail": (
                "No structural waste flagged — first-pass work dominates and no "
                "byte-identical re-reads were detected."
            ),
            "est_tokens": 0,
        })

    return recs


def _recommendations_card(a: dict) -> str:
    recs = recommendations(a)
    rows = []
    for r in recs:
        sev = "rec-fix" if r["severity"] == "fix" else "rec-ok"
        chip = ""
        if r["est_tokens"] > 0:
            chip = f'<span class="rec-chip">≈{_fmt(r["est_tokens"])} tokens recoverable</span>'
        rows.append(
            f'<div class="rec {sev}"><div class="rec-head">'
            f'<span class="rec-title">{html.escape(r["title"])}</span>{chip}</div>'
            f'<div class="rec-detail">{html.escape(r["detail"])}</div></div>'
        )
    return (f'<div class="card"><h2 style="margin-top:0">Recommendations</h2>'
            f'{"".join(rows)}</div>')


def compute_deltas(a: dict, b: dict) -> dict:
    """Baseline a -> fixed b deltas. Negative pct == reduction. Exposed for tests."""
    a0, b0 = a["level0_total"], b["level0_total"]
    ac = a["headline"].get("total_cost_usd") or 0.0
    bc = b["headline"].get("total_cost_usd") or 0.0
    return {
        "token_pct": round((b0 - a0) / a0 * 100, 1) if a0 else 0.0,
        "cost_pct": round((bc - ac) / ac * 100, 1) if ac else 0.0,
        "both_green": bool(a["headline"].get("pytest_passed") and b["headline"].get("pytest_passed")),
        "turns_a": a["headline"]["num_turns"], "turns_b": b["headline"]["num_turns"],
    }


def _delta_str(pct: float) -> str:
    # pct<0 is savings -> show as a minus reduction; pct>0 is an increase (+).
    sign = "−" if pct <= 0 else "+"
    return f"{sign}{abs(pct):.0f}%"


def render(out_dir: Path) -> Path:
    """Write out_dir/flame.html for a single run."""
    out_dir = Path(out_dir)
    a = _load_analysis(out_dir)
    mode = a["meta"].get("mode", "run")
    body = (f'<h1>Burnscope — {html.escape(mode)} run</h1>'
            f'<p class="sub">Token flamegraph for a Claude Agent SDK session. pprof for AI agents.</p>'
            f'{_stats_row(a)}<h2>Where the input tokens went</h2>{_flamegraph(a)}'
            f'{_redundant_table(a)}{_recommendations_card(a)}'
            f'<div class="foot">{html.escape(FOOTER)}</div>')
    out = out_dir / "flame.html"
    out.write_text(_doc(f"Burnscope — {mode}", body))
    print(f"[render] {mode}: {out}")
    return out


def compare(dir_a: Path, dir_b: Path, out_path: Path) -> Path:
    """Write a single before/after report with a computed delta banner."""
    a = _load_analysis(Path(dir_a))
    b = _load_analysis(Path(dir_b))
    d = compute_deltas(a, b)
    green = ("tests green in both" if d["both_green"]
             else "WARNING: pytest not green in both runs")
    banner = f"""<div class="banner">
      <div><span class="big">{_delta_str(d['token_pct'])}</span><span class="lab">tokens processed</span></div>
      <div><span class="big">{_delta_str(d['cost_pct'])}</span><span class="lab">cost</span></div>
      <div><span class="big">{d['turns_a']} &rarr; {d['turns_b']}</span><span class="lab">turns</span></div>
      <div><span class="big">{html.escape(green)}</span><span class="lab">same task, outcome verified</span></div>
    </div>"""
    body = (f'<h1>Burnscope — before / after</h1>'
            f'<p class="sub">Same task, same repo. The two runs differ only by Burnscope\'s two '
            f'fixes (byte-identical read dedup + generated repo map).</p>{banner}'
            f'<h2>{html.escape(a["meta"].get("mode","baseline"))} (before)</h2>{_stats_row(a)}{_flamegraph(a)}{_redundant_table(a)}{_recommendations_card(a)}'
            f'<h2>{html.escape(b["meta"].get("mode","fixed"))} (after)</h2>{_stats_row(b)}{_flamegraph(b)}{_redundant_table(b)}{_recommendations_card(b)}'
            f'<div class="foot">{html.escape(FOOTER)}</div>')
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(_doc("Burnscope — before/after", body))
    print(f"[compare] {_delta_str(d['token_pct'])} tokens, {_delta_str(d['cost_pct'])} cost, "
          f"{d['turns_a']}->{d['turns_b']} turns, both_green={d['both_green']} -> {out_path}")
    return out_path
