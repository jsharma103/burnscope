# Burnscope — pprof for AI agents

Agents burn ~50× the tokens of a chat, and nobody can say *why*. Every tool today shows you **what**
you spent; none show you **where it went**. Burnscope profiles a Claude Agent SDK session into a
**token flamegraph** — redundant re-reads, orientation waste, and context re-sent every single turn —
then auto-applies two fixes (a byte-identical read-dedup hook + a generated repo map) and proves them
on the only bar that matters: *same task, tests still green, fewer tokens.*

![Before/after report](out/golden/report.png)

On the committed demo (`orderly`, a small library with two real bugs, fixed by a Claude Sonnet agent):

| | turns | input tokens | cost | pytest |
|---|------:|------:|-----:|:------:|
| baseline | 10 | 158,549 | $0.2009 | green |
| fixed | 6 | 90,205 | $0.0942 | green |
| **delta** | **10 → 6** | **−43%** | **−53%** | green both |

## How it works

```
capture.py   live SDK session ─► trace.jsonl   (the ONLY module that touches the SDK)
analyze.py   trace.jsonl       ─► analysis.json (Appendix-B token math)
render.py    analysis.json     ─► flame.html / report.html  (pure HTML/CSS, fully offline)
```

`trace.jsonl` is the contract: capture parses the on-disk session transcript into it, and everything
downstream is harness-agnostic — it never imports the SDK. The flamegraph splits **input-side spend**
into `first_pass` (each context item processed once) vs **`carry`** (the same items re-processed on
every later turn — typically the majority of the bill), then into five categories: task+system,
orientation, unique reads, **redundant reads**, agent output.

### The two fixes

- **Repo map** — a compact `ast`-derived map of the repo (file tree + top-level defs/classes +
  docstrings) prepended to the prompt, so the agent localizes the bug instead of a grep-and-read
  spree. This is what drives the demo's savings: fewer wrong turns → less carry.
- **Dedup hook** — a `PreToolUse` hook that hashes the file's **current** bytes and blocks a read
  only if it is **byte-identical** to one already in context. Any edit changes the hash and the read
  goes straight through, so it can never serve stale data. This freshness property is **eval gate G1**.

## Demo

**From the committed goldens (no API, no network — this is the reliable demo):**

```bash
open out/golden/report.html          # the before/after story, prebuilt
# or rebuild it from the committed trace data:
uv run burnscope compare out/golden/baseline out/golden/fixed --out out/golden/report.html
uv run burnscope render out/golden/baseline   # single-run flamegraph
```

**Live (a fresh before/after — takes a few minutes; theater, never the dependency):**

```bash
uv run burnscope demo                # baseline run → fixed run → compare → prints report path
# or the steps individually:
uv run burnscope run --task tasks/fix_tests.md --repo demo_repo --out out/baseline
uv run burnscope run --task tasks/fix_tests.md --repo demo_repo --out out/fixed --fixes
```

## Methodology (the honest part)

- **Totals are exact**, from API usage fields (`input_tokens` + `cache_read` + `cache_creation`).
- **Attribution is proportional** — char/4 size estimates, normalized to the exact total. Every page
  says so in the footer. We never present an estimate as a measurement.
- We flag a read as waste **only if it is byte-identical to a prior read of the same file.** Changed
  content is never flagged and never blocked.
- Success is **task outcome (pytest)**, never transcript similarity. Agents are non-deterministic, so
  the eval runs N trials and reports the *distribution*, not one lucky pair.
- We compose with prompt caching (which makes re-sent context cheaper, not free); we never claim to
  "enable caching."

## Evals

```bash
uv run pytest evals/                 # unit evals: analyze math, render invariants, hook freshness
uv run python evals/run_e2e.py --trials 3   # end-to-end gates (≈2 agent runs/trial)
```

Gates (hard-fail, nonzero exit): **G1** freshness (zero denials for a path edited since its prior
read), **G2** outcome (fixed pytest passes ≥ baseline), **G3** savings (median token reduction ≥ 20%),
**G4** render invariants (level sums match the exact total; output is fully offline).

## Setup

```bash
uv sync          # installs claude-agent-sdk + pytest (stdlib otherwise)
```

Auth uses a logged-in `claude` CLI or `ANTHROPIC_API_KEY`. Deps are deliberately minimal:
`claude-agent-sdk`, `pytest`, and the Python standard library. Output is JSON + self-contained HTML.
