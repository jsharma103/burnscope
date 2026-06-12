# HACKDAY.md — Jay's runbook (not for the implementing agent)

PLAN.md is Opus's build script. This file is yours: logistics, clock, demo theater, pitch, judges.

## Tonight (June 12)

- [ ] Run Opus on PLAN.md steps S0–S5 (~2.5–3h): env smoke test, API verification, scaffold,
      demo repo, capture working, golden baseline committed. That kills all the risky plumbing
      before you walk in. Tell it: "Read PLAN.md fully, then execute S0 through S5."
- [ ] Skim its NOTES.md afterward — 5 minutes. You want to know what V1/V2 actually look like
      so you can answer judge questions about the mechanism yourself.
- [ ] Logistics: laptop charged + charger packed; phone hotspot tested (venue wifi is always bad);
      ANTHROPIC_API_KEY working with ~$25 budget headroom; repo pushed to GitHub (private is fine
      until demo); confirm your Luma registration email has the venue address.
- [ ] Read the 2-minute script below once aloud. Once is enough tonight.

## Tomorrow's clock (doors 9:30, hack ~11:00–16:30, demos 16:30, awards 19:00)

| Time | What | Decision rule |
|---|---|---|
| 9:30–9:45 | Arrive, wifi/hotspot, claim outlet + seat near demo screen if possible | |
| 9:45–11:00 | Kickoff. LISTEN FOR: submission form + deadline, demo format (own laptop vs hdmi?), judging criteria, sponsor prize categories | Write these down; they override assumptions below |
| 11:00–11:15 | Sanity run: golden report renders, `burnscope demo` smoke | If tonight's work broke, fixing this is the morning |
| 11:15–13:30 | Opus executes S6–S9 (analyze, unit evals, render, fixes) | 13:30 CHECK: flamegraph rendering golden baseline? If NO → diagnosis-only product (Appendix C), skip S9–S12 |
| 13:30 | Working lunch | |
| 13:30–15:00 | S10–S12: golden fixed run, compare, e2e gates | 15:00 CHECK: hook misbehaving? → repo-map-only cut line. e2e not started? → --trials 2 or skip |
| 15:00–15:30 | S13: README, offline check, FREEZE THE CODE | After 15:30 nothing merges except typo fixes |
| 15:30–16:00 | Rehearse the demo TWICE end to end, timed. Submit the form (don't wait for the deadline). Make repo public | |
| 16:00–16:30 | Walk the floor, talk to judges (see below), breathe | |
| 16:30 | Demo | |

## Demo: the 2 minutes (rehearse with a timer; 2 min is shorter than you think)

CRITICAL TIMING FACT: an agent run takes 3–8 minutes. A live run can NEVER be the demo.
The committed golden report is the demo; a live run is background theater.

Setup before you're called: terminal font ≥ 18pt dark theme; browser at 150% zoom; THREE tabs —
(1) golden report.html, (2) golden baseline flame.html, (3) terminal. Notifications off. Hotspot on.

- 0:00 — Optional theater: hit enter on `uv run burnscope demo` ("a fresh before/after is running
  in the background — meanwhile, here's the last one"). Costs 5 seconds, buys credibility.
- 0:05 — The problem (15s): "Agents burn ~50x the tokens of a chat, and roughly 62% of a typical
  agent bill is context re-sent every single turn. Every tool today tells you WHAT you spent.
  Nothing tells you WHY. Burnscope is pprof for AI agents."
- 0:20 — Tab 2, baseline flamegraph (30s): "Real run: Claude agent fixing a failing test suite.
  Totals are exact from API usage. The red is waste — this run paid for the same unchanged file
  six times, and the carry bar is everything it re-processed every turn just by being slow to
  orient." Point at ONE number: "paid for auth.py 6 times — 9,400 tokens."
- 0:50 — The fix (15s): "Burnscope generates the fix: a hook that blocks provably-redundant
  reads — byte-identical only, so it can never serve you stale data — plus a repo map that kills
  the grep-spree."
- 1:05 — Tab 1, compare report (35s): "Same task. Tests green on both sides. 40% fewer tokens."
  Let the delta banner sit on screen. Then: "We only cut tokens that were provably paid for
  twice — that's why quality can't drop."
- 1:40 — Close (20s): "Works on any Claude Agent SDK app today; the analyzer is harness-agnostic.
  Counting tools tell you the bill. Burnscope itemizes it and ships the refund." Stop talking.

If the background live run finished: flash its fresh report for 5 seconds before the close —
"and here's the one that just ran live." If it didn't: never mention it.

## Q&A armor (you already know these answers — these are the exact lines)

- "Same output though?" → "Agents are non-deterministic, so transcript-identity is the wrong bar.
  The bar is task outcome — pytest is green on both sides. Our eval harness runs N trials and
  reports the distribution, not one lucky pair."
- "Stale reads?" → "The hook hashes the file's CURRENT bytes at read time. Any change — by the
  agent or anyone else — changes the hash and the read goes straight through. Freshness is gate
  G1 in our eval suite; if it ever fails, the build fails."
- "Langfuse already shows token counts." → "Counting vs diagnosis. They show the bill; we itemize
  it, attribute it to causes — redundant reads, orientation, carry — and ship the fix that
  provably removes it. We'd love to be a layer on those traces." (Say this warmly — Langfuse and
  ClickHouse are judging.)
- "Doesn't prompt caching solve this?" → "Caching makes re-sent context ~10x cheaper, not free,
  and does nothing about context growth, redundant reads, or orientation. We compose with caching
  and the flamegraph shows its effect honestly."
- "How accurate is the attribution?" → "Totals are exact from API usage fields. Attribution within
  them is proportional, char-based, normalized to the exact total — and the report says so in the
  footer. We never present an estimate as a measurement."

## Judges: who to talk to during the day (16:00 walk, or earlier if they roam)

- Lotte Verheyden (Langfuse) + Zoe Steinkamp (ClickHouse) — your most natural allies; Burnscope is
  a diagnosis layer their stack lacks. Ask what they see customers struggle with on agent cost.
  Frame as "built on traces — would export to Langfuse/ClickHouse next."
- Gagan Bhat (Anthropic) — the mechanism story: PreToolUse hooks + Agent SDK + exact usage fields.
  He'll appreciate that freshness is hash-based and eval-gated.
- Dhruv Atreja / Matthew T. (Pioneer, agent research) — the methodology story: N-trial outcome-vs-
  cost evals, never rigged baselines.
- Tosh Rayadhurgam (Stripe) — the money story: "62% of agent spend is re-processing; we cut what
  was provably paid for twice."
- Don't oversell. Ask each one a question; let them find the flamegraph familiar on their own.

## Submission blurb (paste-ready, adjust to the form)

"Burnscope — pprof for AI agents. Agents burn ~50x the tokens of chat and nobody can say why.
Burnscope profiles a Claude Agent SDK session into a token flamegraph — redundant re-reads,
orientation waste, context re-sent every turn — then auto-applies fixes (a byte-identical read
dedup hook + a generated repo map) and proves them: same task, tests green, ~40% fewer tokens.
Totals exact from API usage; we only cut tokens provably paid for twice; freshness is eval-gated.
Repo: <link>. Demo: open out/golden/report.html."

## Failure playbook (day-of, 10-second decisions)

| It's 16:25 and… | Do |
|---|---|
| Everything works | Demo as scripted |
| Fixes half-broken | Demo diagnosis only: baseline flamegraph + waste table. "The bill, itemized for the first time." Still a product |
| Laptop/display dies | README + golden report from GitHub on any machine — that's why goldens are committed |
| Live theater run errors on stage | Ignore it; tabs 1–2 are the demo. Never debug on stage |
| Judge pokes a hole you can't answer | "Honest answer: don't know yet — it's on the eval list." Credibility beats bluffing |

## What winning looks like (map to likely criteria)

- Working demo: golden report + live theater + one-command `burnscope demo`.
- Technical depth: exact-usage accounting, hash-based freshness, hook mechanics, N-trial gates.
- Originality: counting tools everywhere, diagnosis+fix nowhere (verified gap, June 2026).
- Usefulness: every judge in that room pays token bills. The demo's punchline is a number.
- Theme fit: it IS harness engineering — a harness layer that observes and improves the harness.
