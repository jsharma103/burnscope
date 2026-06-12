# Burnscope — Build Plan (for the implementing agent)

You are implementing Burnscope: a profiler for AI agent sessions. "pprof for agents."
It captures a Claude Agent SDK run, renders a flamegraph of where tokens went, applies two fixes
(a read-dedup hook + a repo map), and proves savings with a before/after comparison where the
success bar is "pytest goes green in both runs."

The sentence the final demo must land:
"Same task, tests still green, ~40% fewer tokens — and here's the picture that told us why."

## How to use this plan

- Read this entire file first. Then execute steps S0 → S13 strictly in order.
- Each step has DONE WHEN checks. Do not start the next step until they pass.
- After each step: commit with message "S<n>: <summary>", and append 2–3 lines to NOTES.md
  (what you found, what you decided, anything that deviated from this plan).
- You are autonomous. Do not stop to ask questions. When reality contradicts this plan, the plan's
  Appendix C (risk playbook) tells you what to do; follow it and log the deviation in NOTES.md.
- Do not refactor completed steps. Do not add features not listed here. Boring code wins.

## Frozen decisions (do not re-litigate, do not weaken)

1. Totals are EXACT (from API usage fields). Attribution within totals is PROPORTIONAL
   (char/4 estimates, normalized to the exact total). The report footer states this.
2. We only flag/cut tokens provably paid for twice. A re-read is waste ONLY if content is
   byte-identical to a prior read. Changed content is never flagged and never blocked.
3. Success bar = task outcome (pytest), never transcript similarity.
4. Never rig the baseline. Baseline and fixed runs differ ONLY by the two fixes. Calibrate
   difficulty via the task or the model choice, never via prompts that encourage waste.
5. Everything renders offline. No CDN, no network calls in any HTML output.
6. Dependencies: `claude-agent-sdk`, `pytest`, Python stdlib. Nothing else. No web framework,
   no DB, plain argparse CLI, output = JSON + self-contained HTML.

---

## S0 — Environment smoke test (15 min)

GOAL: prove we can run an SDK agent programmatically before building anything.

DO:
- `uv init`, add `claude-agent-sdk` and `pytest`.
- Ensure auth works: either `ANTHROPIC_API_KEY` is exported or the local `claude` CLI is logged in.
- Write a throwaway script: run a 1–2 turn session ("create hello.txt containing 'hi'") in a tmp
  dir with permission mode for unattended runs, print the ResultMessage fields.

DONE WHEN: script completes; you can print `session_id`, `total_cost_usd`, `num_turns`, cumulative
`usage` from the result. Record exact field names in NOTES.md. Delete the throwaway script.

## S1 — Verify the two critical API facts (20 min)

Consult SDK docs (claude-code-guide agent / claude-api skill) and confirm by experiment:

V1. TRANSCRIPT: after an SDK run, a session transcript JSONL exists on disk. Find it with:
    `glob ~/.claude/projects/*/<session_id>.jsonl` (search recursively if needed).
    Confirm it contains: assistant entries with `message.content` blocks (incl. `tool_use` with
    id/name/input) and `message.usage` with `input_tokens`, `output_tokens`,
    `cache_read_input_tokens`, `cache_creation_input_tokens`; and user entries containing
    `tool_result` blocks with `tool_use_id` and content.
    This transcript is our ONLY source for usage and tool events (single code path — we do not
    capture usage from the live stream).

V2. HOOKS: register a PreToolUse hook for Read via the SDK and confirm the deny shape works and
    the deny reason is fed back to the model. Expected shape (verify, adjust if docs differ):

    ```python
    async def hook(input_data, tool_use_id, context):
        return {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": "<message the model will see>"}}
    options = ClaudeAgentOptions(hooks={"PreToolUse": [HookMatcher(matcher="Read", hooks=[hook])]})
    ```

Also note (quick, no deep digging): whether baseline runs show nonzero cache_read tokens (expected
yes — SDK caches by default; our savings story is dedup + map, we never claim "we enabled caching").

DONE WHEN: NOTES.md records the transcript path pattern, a sample assistant/user entry, and a
working hook deny round-trip (model visibly reacted to the deny reason).

## S2 — Scaffold (15 min)

```
burnscope/
├── PLAN.md  NOTES.md  README.md(later)  pyproject.toml
├── src/burnscope/ __init__.py  __main__.py  cli.py
│   capture.py  analyze.py  render.py  hooks.py  repomap.py
├── demo_repo/            # S3
├── tasks/fix_tests.md    # S3
├── evals/ synthetic/  test_analyze.py  test_hooks.py  test_render.py  run_e2e.py
└── out/                  # gitignored EXCEPT out/golden/
```

CLI (argparse, exactly these):
```
uv run burnscope run     --task tasks/fix_tests.md --repo demo_repo --out out/<name> [--fixes] [--model M]
uv run burnscope analyze out/<name>          # trace.jsonl -> analysis.json
uv run burnscope render  out/<name>          # analysis.json -> flame.html
uv run burnscope compare out/baseline out/fixed --out out/report.html
uv run burnscope demo                        # baseline run -> fixed run -> compare -> print report path
```
`run` automatically chains analyze + render at the end. `demo` is the one-command full story.

DONE WHEN: `uv run burnscope --help` lists all five commands; stubs raise NotImplementedError.

## S3 — demo_repo: "orderly" (45 min)

A small order-processing library. Realistic code, real docstrings, no padding.

Files (target ~80–150 lines each): `orderly/__init__.py`, `models.py` (Order/LineItem dataclasses),
`db.py` (fake in-memory store), `auth.py` (fake API-key check), `utils.py`, `discounts.py`,
`orders.py` (checkout flow that wires it together), `tests/test_orders.py`, `README.md`
(describes architecture in 10 lines — gives the agent something to read).
db.py and auth.py are realistic distractors the agent will likely read while localizing the bug.

Exactly TWO bugs, in different files, both surfacing through `orders.checkout`:

- Bug 1, `discounts.py`: bulk discount uses `if subtotal > BULK_THRESHOLD:` — must be `>=`
  (BULK_THRESHOLD = 100.00, discount 10%).
- Bug 2, `utils.py`: `round_currency(value)` returns `round(value, 2)` (banker's rounding +
  float artifacts) — correct implementation rounds half-up via
  `Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`.

Tests (3 — two fail with the bugs, all pass after both fixes):
```python
def test_no_discount_under_threshold():   # PASSES with bugs
    assert checkout(make_order(unit_price=10.00, qty=3)).total == 30.00

def test_bulk_discount_at_threshold():    # FAILS via bug 1 (boundary)
    assert checkout(make_order(unit_price=10.00, qty=10)).total == 90.00

def test_rounding_half_up():              # FAILS via bug 2
    # 4.45 * 23 = 102.35 -> 10% discount -> 92.115 -> half-up -> 92.12 (buggy: 92.11)
    assert checkout(make_order(unit_price=4.45, qty=23)).total == 92.12
```
Verify the arithmetic actually reproduces under float (it should: round(92.115, 2) == 92.11
because the float is 92.114999…). If a constant doesn't reproduce, pick another qty/price that
yields a half-cent after discount; keep the assert structure.

Failure messages must point at checkout totals (not at the buggy lines), so the agent has to
explore models → orders → discounts → utils. Target agent behavior: 8–15 turns, reads 4+ files.

`tasks/fix_tests.md`: "Run the test suite in this repository, find why tests fail, and fix the
bugs. Do not modify the tests. Stop when all tests pass."

DONE WHEN: fresh venv, `pytest demo_repo` → exactly 2 failures with messages about totals; applying
the two one-line fixes manually → 3 passes; revert the fixes; commit.

## S4 — capture.py (75 min) ← riskiest plumbing, do it carefully

`run_session(task_text, repo_dir, out_dir, fixes: bool, model, max_turns=50)`:

1. Copy `repo_dir` to a fresh tmp dir (never mutate demo_repo).
2. Build options: cwd=tmp dir, unattended permission mode, `max_turns`, `model`,
   allowed tools = Read, Edit, Write, Grep, Glob, Bash (EXCLUDE Task/subagents and web tools —
   keeps runs cheap, predictable, and sidechain-free). If `fixes`: attach the S9 hook and prepend
   the S9 repo map to the task text under a "## Repository map" heading.
3. Run the session; persist every streamed message repr to `out_dir/raw.jsonl` (debug insurance).
4. After completion: locate the transcript via session_id glob (V1) and copy it to
   `out_dir/transcript.jsonl`.
5. Parse the transcript into `out_dir/trace.jsonl` (schema: Appendix A). Turn counter = index of
   assistant entries (1-based); skip any sidechain entries if present.
6. Run `pytest` in the tmp dir (subprocess, capture exit code).
7. Write `out_dir/summary.json`: {mode, model, session_id, pytest_passed, total_cost_usd,
   num_turns (= assistant count from transcript), duration_s, usage totals}.

Token estimate everywhere: `est_tokens = ceil(content_chars / 4)`. Estimates attribute; they never
replace measured totals.

DONE WHEN: `uv run burnscope run --task tasks/fix_tests.md --repo demo_repo --out out/smoke`
produces trace.jsonl that validates against Appendix A (write a tiny validator as you go),
summary.json has pytest_passed=true (agent fixed the bugs), and turn/usage numbers look sane.

## S5 — Calibrate + golden baseline (30 min)

Run the baseline 2 times. Check each: num_turns ≥ 8, ≥ 4 distinct files read, and ideally ≥ 1
byte-identical re-read group. Decision rules:
- Too efficient (< 8 turns): the demo-agent model is one tier too smart for the demo — drop it one
  tier (default `claude-sonnet-4-6`; do NOT use the flagship as the demo agent) — or add a third
  small bug in `db.py`. Change task/model only (frozen decision 4).
- No natural re-reads: acceptable — carry + orientation alone tell the story; note it and move on.

Pick the best-looking run, copy its out dir to `out/golden/baseline/`, commit it (golden dirs are
exempt from .gitignore). Record calibration results in NOTES.md.

DONE WHEN: out/golden/baseline/ committed with trace + summary.

## S6 — analyze.py (60 min)

Input trace.jsonl → output analysis.json. All math in Appendix B; implement exactly that.
Flamegraph hierarchy (input-side spend):

- Level 0: total input paid (EXACT) = Σ over assistant turns of
  (input_tokens + cache_read_input_tokens + cache_creation_input_tokens).
- Level 1: `first_pass` (each context item processed the first time) vs `carry`
  (the same items re-processed on every later turn). Carry is the "62% of your bill" bar.
- Level 2 within each: task_and_system, orientation (Grep/Glob/LS/Bash results),
  reads_unique (first read of each content hash), reads_redundant (byte-identical duplicates),
  agent_output (assistant text + tool_use args re-entering context).

Normalize estimated level-1/2 sums so they total the exact level-0 number (single scale factor).
Output tokens and cost are reported as exact stats alongside, not inside the input flamegraph.

analysis.json also contains: redundant-read groups (path, sha12, turns list, est wasted incl.
carry), per-turn usage table, headline stats {total_tokens_processed, total_cost_usd, num_turns,
duration_s, pytest_passed, carry_pct, redundant_pct}.

DONE WHEN: S7's unit evals pass (write S6+S7 together if convenient).

## S7 — Unit evals for analyze (30 min)

Three hand-written fixtures in `evals/synthetic/`, golden numbers asserted in `test_analyze.py`
(worked example in Appendix B — fixture B's goldens are computed there for you):

- A `no_waste.jsonl`: 3 turns, one unique read, no duplicates → reads_redundant == 0.
- B `redundant.jsonl`: 10 turns; Read result sha X, est 1000 tokens at turn 2; identical at turn 5
  → reads_redundant total 6000; reads_unique total 9000; carry components 8000 and 5000.
- C `changed_content.jsonl`: same path read at turns 2 and 5 with DIFFERENT sha → zero
  reads_redundant (freshness: changed content is never waste).
Also: partial reads (offset/limit set) are excluded from dedup grouping.

DONE WHEN: `uv run pytest evals/test_analyze.py` green; goldens match hand math exactly
(pre-normalization numbers asserted; normalization tested separately for sum-to-total).

## S8 — render.py: flamegraph + compare (60 min)

Pure HTML/CSS stacked horizontal bars (no JS dependencies, no SVG library — percentage-width divs
styled to read as a flamegraph; hover title shows exact numbers). Two levels deep only.
Waste categories red/orange (reads_redundant, orientation, carry), work categories blue/green.

- `render <dir>`: header stats row (tokens processed, cost, turns, duration, pytest badge),
  flamegraph, top-redundant-reads table ("paid for auth.py 6 times — 9,400 tokens").
- `compare A B --out report.html`: both stats rows + both flamegraphs stacked, then a huge computed
  delta banner: "−NN% tokens · −NN% cost · tests green in both". Footer on every page:
  "Totals exact (API usage); attribution proportional (char-estimate, normalized)."

DONE WHEN: golden baseline renders; `evals/test_render.py` passes: (a) level-2 sums equal level-1
sums equal exact total within 2%, (b) no negative widths, (c) HTML contains no `http`/`https`
references (offline check), (d) compare of a dir against itself shows 0% deltas.

## S9 — The fixes: hooks.py + repomap.py (75 min) ← build-risk step, watch the clock

hooks.py — PreToolUse dedup for Read:
- Session state: dict sha256(file_bytes) → {path, turn}. Maintain a turn counter via the hook's
  own count of allowed/denied calls OR from context if available (approximation acceptable; it
  only feeds the deny message and logs).
- On Read with NO offset/limit args: read the file's CURRENT bytes yourself, sha256 them.
  Hash hit → DENY with reason:
  "Redundant read blocked: <path> is byte-identical to your earlier read (sha <12>). The file has
   not changed — use the copy already in your context. Do not retry this read."
  Miss (or file unreadable, or partial read) → ALLOW; record hash after allowing.
- Hashing CURRENT file bytes is the freshness guarantee: any edit changes the hash, read goes
  through. (Note: this hash space — raw file bytes — is separate from the analyzer's hash space —
  formatted tool-result text. They are never compared to each other.)
- Append every decision to `<out_dir>/hook_log.jsonl`:
  {turn_approx, path, sha12, decision, prior_turn}.

repomap.py — orientation fix:
- Walk the repo (skip dotdirs, .venv, __pycache__): file tree + per .py file the top-level
  def/class names + first docstring line (stdlib `ast`). Compact text block, ≤ 80 lines.
- Delivered by prepending to the task prompt (zero API risk) — wired in S4 step 2.

`evals/test_hooks.py` (drive the hook function directly against a tmp dir):
1. identical bytes read twice → second DENIED         ← core
2. file modified between reads → second ALLOWED       ← FRESHNESS INVARIANT (gate G1). If this
   ever fails, stop everything and fix it: a tool that blocks fresh reads causes bugs while
   claiming savings, and that's the demo killing itself.
3. modified back to the original bytes → DENIED again (hash-based, not mtime-based)
4. offset/limit read → always ALLOWED
5. nonexistent file → ALLOWED, nothing recorded

DONE WHEN: hook tests green; one `--fixes` run completes with ≥ 1 deny logged and pytest green.
IF the agent retry-loops on denials (num_turns balloons vs baseline): soften the deny reason
first; if it still loops, see Appendix C cut line 2.

## S10 — Golden fixed run (15 min)

Run `--fixes` 1–2 times, pick the best, commit as `out/golden/fixed/`.
DONE WHEN: committed; pytest green; tokens visibly below baseline.

## S11 — compare + demo command end-to-end (20 min)

DONE WHEN: `uv run burnscope compare out/golden/baseline out/golden/fixed --out out/golden/report.html`
renders the full story, and `uv run burnscope demo` chains the whole pipeline live.
Commit out/golden/report.html.

## S12 — E2E eval: the honest version of the demo claim (45 min)

`evals/run_e2e.py --trials 3`: per trial, fresh copies → baseline run → fixed run → collect
{pytest_passed, total_tokens_processed, total_cost_usd, num_turns, duration}. Write
`evals/results.json` + a markdown table. Gates (assert, nonzero exit on fail):

- G1 FRESHNESS (hard fail): from each fixed trace — zero hook denials for a path that had an
  Edit/Write tool_call between the prior read turn and the deny turn.
- G2 OUTCOME: fixed pytest pass count ≥ baseline pass count across trials.
- G3 SAVINGS: median token reduction ≥ 20% (report median + range; target 35–50%).
- G4 RENDER: report builds and render invariants pass on every trial's data.

Cost note: ~6 agent runs ≈ $2–5 on sonnet. Run once here, and re-run only after changes to
hooks/repomap. `--trials 2` is acceptable under time pressure.

DONE WHEN: gates green; results.json committed. (Judge armor: "one run proves nothing" → correct,
gates run N trials and report the distribution; the demo shows one verified pair.)

## S13 — README + offline rehearsal pack (30 min)

README.md: one-paragraph pitch ("pprof for AI agents"), the demo flow with exact commands, the
methodology line, a screenshot reference to out/golden/report.html, and a "from-golden" demo path
(no API, no network — just open the committed report).

DONE WHEN: with networking OFF, `burnscope analyze/render/compare` work on golden data and
report.html opens correctly in a browser. Final commit. STOP HERE — everything past this point
is Jay's call on the day (see HACKDAY.md). Stretch ideas (pick at most ONE, only if S0–S13 are
done and rehearsed): cost-weighted $ flamegraph view; ClickHouse span export; Thesys C1 report
card; Langfuse OTel export.

---

## Appendix A — trace.jsonl schema (the contract; analyze/render never touch the SDK)

```jsonl
{"event":"meta","mode":"baseline|fixed","model":"...","task_sha12":"...","repo":"demo_repo"}
{"event":"turn","turn":3,"usage":{"input_tokens":1200,"cache_read_input_tokens":45000,"cache_creation_input_tokens":800,"output_tokens":350}}
{"event":"tool_call","turn":3,"id":"tu_x","tool":"Read","args":{"file_path":"...","offset":null,"limit":null}}
{"event":"tool_result","turn":3,"tool_use_id":"tu_x","content_sha256":"...","content_chars":5800,"est_tokens":1450}
{"event":"hook_decision","turn_approx":5,"tool":"Read","path":"...","decision":"deny|allow","prior_turn":3,"sha12":"..."}
{"event":"result","total_cost_usd":0.42,"num_turns":14,"pytest_passed":true,"duration_s":312,"usage_totals":{...}}
```
turn = 1-based index of assistant messages in the transcript. One `turn` event per assistant
message, carrying that message's usage. tool_result hashes the formatted result text sent to the
model. Non-Read tool results get hashed too (orientation accounting), grouping only applies to Read.

## Appendix B — category math (implement exactly; worked example = fixture B golden)

Let T = total assistant turns. Each context item i (task+system block, each tool_result, each
assistant output) enters at turn t_i with estimated size S_i.

- first_pass(i) = S_i              (processed once on entry)
- carry(i)      = S_i × (T − t_i)  (re-processed on each later turn)
- Level-1 bars: first_pass = Σ S_i ; carry = Σ S_i × (T − t_i)
- Level-2 splits both bars by item category. The ENTIRE cost of a duplicate read (first_pass and
  carry of the duplicate copy) is reads_redundant.
- task_and_system: t=1. agent_output of turn t enters at t (carry = S × (T − t)).
- Normalization: scale = exact_level0_total / (first_pass + carry); multiply every bar by scale.

Worked example (fixture B): T=10. Unique read R1: S=1000, t=2 → first_pass 1000, carry 8000,
reads_unique total 9000. Duplicate read R2 (same sha): S=1000, t=5 → first_pass 1000, carry 5000,
reads_redundant total 6000. Assert these pre-normalization numbers as goldens.

## Appendix C — risk playbook (follow, don't deliberate)

| Trigger | Action |
|---|---|
| Transcript missing/format differs (V1 fails) | Search docs for transcript location; if truly absent, fall back to capturing per-message usage from the live stream — only then. Log it. |
| Hook deny shape rejected (V2 fails) | Match exact docs shape; test standalone before wiring into capture. |
| Agent retry-loops on denials | Soften reason → still loops → CUT LINE 2: ship repo-map fix only; story intact, smaller number. |
| Agent too efficient at S5 | Model one tier down, or third bug. Never prompt-rig. |
| Behind schedule at S8 | S6–S8 on golden baseline = diagnosis-only product. Ship that; skip S9–S12; demo "the bill, itemized for the first time." |
| Behind schedule at S12 | `--trials 2`, or skip e2e and rely on unit evals + golden pair. Note honestly in README. |
| Anything network-flaky | Golden artifacts are the demo. Live runs are theater, never the dependency. |

## Appendix D — do NOT

- No multi-model comparisons, streaming dashboards, config systems, plugins, or packaging polish.
- No JS frameworks, no CDN, no external fonts.
- No claims of "we enabled caching" (SDK already caches; we compose with it and show it honestly).
- No flagship model as the demo agent (expensive, too efficient — kills the story).
- No editing demo_repo after S5 calibration without re-capturing BOTH goldens.
