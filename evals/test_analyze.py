"""Unit evals for analyze.build_analysis against hand-computed goldens (PLAN S7 / Appendix B).

Goldens are PRE-normalization (the raw first_pass/carry per category). Normalization (sum-to-exact-
total) is tested separately so the two concerns don't mask each other.
"""
from pathlib import Path

from burnscope.analyze import build_analysis, load_trace

SYNTH = Path(__file__).parent / "synthetic"


def _raw(analysis, level, category):
    return analysis["flamegraph"][level]["categories"][category]["raw"]


def _cat_total_raw(analysis, category):
    return _raw(analysis, "first_pass", category) + _raw(analysis, "carry", category)


def _load(name):
    return build_analysis(load_trace(SYNTH / name))


# --- A: no waste -----------------------------------------------------------------------------
def test_no_waste_has_zero_redundant():
    a = _load("no_waste.jsonl")
    assert _cat_total_raw(a, "reads_redundant") == 0
    # one unique read, est 500, entered turn 2 of 3: first_pass 500 + carry 500*(3-2)=500 -> 1000
    assert _raw(a, "first_pass", "reads_unique") == 500
    assert _raw(a, "carry", "reads_unique") == 500
    assert a["redundant_groups"] == []


# --- B: redundant (the worked example, exact goldens from Appendix B) -------------------------
def test_redundant_goldens():
    a = _load("redundant.jsonl")
    # unique copy: read est 1000 at turn 2 of 10 -> first_pass 1000, carry 1000*8 = 8000
    assert _raw(a, "first_pass", "reads_unique") == 1000
    assert _raw(a, "carry", "reads_unique") == 8000
    assert _cat_total_raw(a, "reads_unique") == 9000
    # duplicate copy: identical read est 1000 at turn 5 -> first_pass 1000, carry 1000*5 = 5000
    assert _raw(a, "first_pass", "reads_redundant") == 1000
    assert _raw(a, "carry", "reads_redundant") == 5000
    assert _cat_total_raw(a, "reads_redundant") == 6000


def test_redundant_group_reported():
    a = _load("redundant.jsonl")
    assert len(a["redundant_groups"]) == 1
    g = a["redundant_groups"][0]
    assert g["path"] == "dup.py"
    assert g["turns"] == [2, 5]
    assert g["n_reads"] == 2
    assert g["est_wasted_raw"] == 6000  # the redundant copy's first_pass + carry


# --- C: changed content is never waste (freshness) -------------------------------------------
def test_changed_content_not_redundant():
    a = _load("changed_content.jsonl")
    # same path, different sha at turns 2 and 5 -> both unique, nothing flagged
    assert _cat_total_raw(a, "reads_redundant") == 0
    assert a["redundant_groups"] == []


# --- D: partial reads are excluded from dedup grouping ---------------------------------------
def test_partial_reads_excluded_from_grouping():
    a = _load("partial_reads.jsonl")
    # full read (t2) + partial read (t4) of same path+sha: the partial is excluded -> no dup flagged
    assert _cat_total_raw(a, "reads_redundant") == 0
    assert a["redundant_groups"] == []


# --- normalization: scaled first_pass + carry == exact level-0 total --------------------------
def test_normalization_sums_to_exact_total():
    a = _load("redundant.jsonl")
    level0 = a["level0_total"]
    assert level0 == 20055  # 2010 (turn 1) + 9 * 2005
    scaled_total = a["flamegraph"]["first_pass"]["total"] + a["flamegraph"]["carry"]["total"]
    assert abs(scaled_total - level0) <= 1  # only rounding error (values rounded to 1 dp)


def test_level2_sums_equal_level1_after_scaling():
    a = _load("redundant.jsonl")
    for level in ("first_pass", "carry"):
        cats = a["flamegraph"][level]["categories"]
        cat_sum = sum(c["value"] for c in cats.values())
        assert abs(cat_sum - a["flamegraph"][level]["total"]) <= 1
