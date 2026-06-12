# Burnscope — pprof for AI agents

Agents burn ~50× the tokens of a chat, and nobody can say *why*. Every tool today shows you **what**
you spent; none show you **where it went**. Burnscope profiles a Claude Agent SDK session into a
**token flamegraph** — redundant re-reads, orientation waste, and context re-sent every single turn —
then auto-applies two fixes (a byte-identical read-dedup hook + a generated repo map) and proves them
on the only bar that matters: *same task, tests still green, fewer tokens.*

![Before/after report](out/golden/report.png)

On the committed demo (`orderly`, a 17-module order-processing library with two real bugs, fixed by
a **claude-haiku-4-5** agent):

| | turns | input tokens | cost | pytest |
|---|------:|------:|-----:|:------:|
| baseline | 14 | 330,958 | $0.113 | green |
| fixed | 9 | 193,793 | $0.060 | green |
| **delta** | **14 → 9** | **−41%** | **−47%** | green both |

The golden pair is one illustrative run; the honest claim is the e2e median across 3 trials:
**30.5% token reduction** (range −9.6% to +35.9%) — see `evals/results.md`.

## Install / try it on your own session

`burnscope import` profiles a Claude Code session straight from its on-disk transcript — no
re-run, no API spend, and **no SDK needed** (the heavy `claude-agent-sdk` dependency is only
pulled in for live `run`/`demo`). So you can `uvx` it in one line:

```bash
# Profile any Claude Code session you've already run — no API spend, no SDK build:
uvx --from /Users/you/projects/burnscope burnscope import <session-id-or-transcript-path> --out out/me
open out/me/flame.html
```

`<session-id>` is globbed under `~/.claude/projects` (find one with `ls ~/.claude/projects/*/*.jsonl`),
or pass a transcript path directly.

Once the repo is pushed to GitHub, the same one-liner works from the git URL (replace `jsharma103`;
not live until the repo is pushed):

```bash
uvx --from git+https://github.com/jsharma103/burnscope burnscope import <session> --out out/me
```

Live `run`/`demo` additionally need the `live` extra for the Claude Agent SDK:

```bash
uvx --from "burnscope[live] @ git+https://github.com/jsharma103/burnscope" burnscope run ...
```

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
orientation, unique reads, **redundant reads**, agent output. The report closes the loop with a
rules-based **Recommendations** block that turns the flamegraph diagnosis into concrete next steps
(prepend a repo map when orientation/carry dominates; enable the dedup hook when byte-identical
re-reads exist), each with a token estimate.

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

## Profile your own sessions

Any Claude Code session you've already run can be profiled straight from its on-disk transcript —
no re-run, no API spend:

```bash
uv run burnscope import <session-id> --out out/mysession    # globs ~/.claude/projects/*/<id>.jsonl
uv run burnscope import path/to/transcript.jsonl --out out/mysession   # or pass the file directly
```

It writes trace.jsonl (mode `imported`), chains analyze + render, and prints the flame.html path.
Usage totals stay exact; cost and pytest outcome aren't in a transcript, so they render as **n/a**.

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

## Roadmap

- **Installable Claude Code dedup hook (headline).** Package `hooks.py`'s `PreToolUse` dedup as a
  one-command-install Claude Code hook so the byte-identical-read savings apply to **every daily
  session**, not just the SDK runs burnscope profiles. Today the hook only fires inside burnscope's
  own captured runs; making it a live hook delivers the savings continuously.
- **Why it's roadmap and not tonight (a deliberate safety call, not an oversight).** Installing it
  modifies the user's *global* `~/.claude/settings.json`, and the freshness guarantee — eval gate
  **G1**, never serve stale bytes — must be re-validated as its own regression gate against real
  edit→reread sequences before it touches anyone's live config. We won't ship something that edits
  every user's settings until that gate is green.
- Publish to a public GitHub repo so the `uvx --from git+…` one-liner works without a local checkout (not yet done).
- A recommendations-driven auto-fix that applies the suggested fix and re-profiles (future work).
