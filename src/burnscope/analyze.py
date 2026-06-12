"""analyze.py — trace.jsonl -> analysis.json.

Pure data: reads the trace.jsonl contract, computes the flamegraph hierarchy and waste accounting
(Appendix B math). Exact totals from API usage; proportional char-estimate attribution normalized
to the exact total. Implemented in S6.
"""
from pathlib import Path


def analyze(out_dir: Path) -> None:
    raise NotImplementedError("analyze.analyze — implemented in S6")
