"""Render invariants (PLAN S8 DONE WHEN):
  (a) level-2 sums == level-1 sums == exact total, within 2%
  (b) no negative segment widths
  (c) rendered HTML has zero http/https references (fully offline)
  (d) compare of a directory against itself shows 0% deltas
"""
import json
import re
from pathlib import Path

from burnscope.analyze import build_analysis, load_trace
from burnscope.render import CAT_ORDER, compare, compute_deltas, render

GOLDEN = Path(__file__).resolve().parents[1] / "out" / "golden" / "baseline"


def _analysis():
    return build_analysis(load_trace(GOLDEN / "trace.jsonl"))


def test_level2_equals_level1_equals_total_within_2pct():
    a = _analysis()
    level0 = a["level0_total"]
    fp, cy = a["flamegraph"]["first_pass"], a["flamegraph"]["carry"]
    # level 1 sums to total
    assert abs((fp["total"] + cy["total"]) - level0) <= 0.02 * level0
    # level 2 (all category values across both parents) sums to total
    l2 = sum(parent["categories"][c]["value"] for parent in (fp, cy) for c in CAT_ORDER)
    assert abs(l2 - level0) <= 0.02 * level0
    # and level-2 within each parent sums to that parent's level-1 total
    for parent in (fp, cy):
        cat_sum = sum(parent["categories"][c]["value"] for c in CAT_ORDER)
        assert abs(cat_sum - parent["total"]) <= 0.02 * level0


def test_no_negative_widths():
    a = _analysis()
    for parent in (a["flamegraph"]["first_pass"], a["flamegraph"]["carry"]):
        assert parent["total"] >= 0
        for c in CAT_ORDER:
            assert parent["categories"][c]["value"] >= 0
            assert parent["categories"][c]["raw"] >= 0


def test_rendered_html_has_no_negative_widths():
    out = render(GOLDEN)
    widths = [float(w) for w in re.findall(r"width:([0-9.]+)%", out.read_text())]
    assert widths and all(w >= 0 for w in widths)


def test_offline_no_http_references(tmp_path):
    out = render(GOLDEN)
    txt = out.read_text().lower()
    assert "http" not in txt
    # also the compare report
    rep = compare(GOLDEN, GOLDEN, tmp_path / "report.html")
    assert "http" not in rep.read_text().lower()


def test_stats_header_tolerates_null_cost_and_pytest(tmp_path):
    # Imported sessions have no cost / pytest outcome (not derivable from a transcript):
    # the stats header must render "n/a", never a fake exact $0 or a failing badge.
    a = _analysis()
    a["headline"]["total_cost_usd"] = None
    a["headline"]["pytest_passed"] = None
    out_dir = tmp_path / "imported"
    out_dir.mkdir()
    (out_dir / "analysis.json").write_text(json.dumps(a))
    html = render(out_dir).read_text()
    assert "pytest n/a" in html and "n/a" in html
    assert "$0.0000" not in html
    assert "pytest failing" not in html
    assert "http" not in html.lower()  # the n/a path stays offline too


def test_compare_self_is_zero_delta(tmp_path):
    a = _analysis()
    d = compute_deltas(a, a)
    assert d["token_pct"] == 0.0
    assert d["cost_pct"] == 0.0
    assert d["turns_a"] == d["turns_b"]
    rep = compare(GOLDEN, GOLDEN, tmp_path / "self.html")
    html = rep.read_text()
    assert "−0%" in html  # banner renders a zero reduction
