"""Burnscope CLI — six commands, plain argparse, no third-party deps.

    burnscope run     --task tasks/fix_tests.md --repo demo_repo --out out/<name> [--fixes] [--model M]
    burnscope import  <session_id_or_path> --out out/<name>   # profile an EXISTING transcript, no API spend
    burnscope analyze out/<name>            # trace.jsonl   -> analysis.json
    burnscope render  out/<name>            # analysis.json -> flame.html
    burnscope compare out/baseline out/fixed --out out/report.html
    burnscope demo                          # baseline -> fixed -> compare (the full story)

`run` and `import` automatically chain analyze + render at the end. `demo` is the one-command
full pipeline.
"""
import argparse
import sys
from pathlib import Path

DEFAULT_MODEL = "claude-haiku-4-5"  # S5(V2) calibration: sonnet too efficient; NEVER the flagship (App. D)


def cmd_run(args: argparse.Namespace) -> int:
    from burnscope import analyze, capture, render

    task_text = Path(args.task).read_text()
    out_dir = Path(args.out)
    capture.run_session(
        task_text=task_text,
        repo_dir=Path(args.repo),
        out_dir=out_dir,
        fixes=args.fixes,
        model=args.model,
    )
    # run chains analyze + render automatically (no-op-tolerant until S6/S8 land).
    try:
        analyze.analyze(out_dir)
        render.render(out_dir)
    except NotImplementedError as exc:
        print(f"[burnscope] capture done; downstream not yet implemented: {exc}")
        return 0
    print(f"[burnscope] run complete: {out_dir}")
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    from burnscope import analyze, capture, render

    out_dir = Path(args.out)
    capture.import_session(source=args.session, out_dir=out_dir)
    # import chains analyze + render, exactly like run.
    analyze.analyze(out_dir)
    flame = render.render(out_dir)
    print(f"[burnscope] import complete: {flame}")
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    from burnscope import analyze

    analyze.analyze(Path(args.out_dir))
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    from burnscope import render

    render.render(Path(args.out_dir))
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    from burnscope import render

    render.compare(Path(args.dir_a), Path(args.dir_b), Path(args.out))
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    from burnscope import demo

    demo.run_demo(model=args.model)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="burnscope",
        description="pprof for AI agents — token flamegraphs for Claude Agent SDK sessions.",
    )
    sub = p.add_subparsers(dest="command", required=True,
                           metavar="{run,import,analyze,render,compare,demo}")

    pr = sub.add_parser("run", help="Run an agent session on a task, then analyze + render it.")
    pr.add_argument("--task", required=True, help="Path to the task markdown file.")
    pr.add_argument("--repo", required=True, help="Repo to copy into a tmp workdir for the agent.")
    pr.add_argument("--out", required=True, help="Output dir for trace/analysis/render artifacts.")
    pr.add_argument("--fixes", action="store_true", help="Attach the dedup hook + prepend the repo map.")
    pr.add_argument("--model", default=DEFAULT_MODEL, help=f"Demo-agent model (default: {DEFAULT_MODEL}).")
    pr.set_defaults(func=cmd_run)

    pi = sub.add_parser("import",
                        help="Profile an EXISTING Claude Code session transcript (no agent run, no API spend).")
    pi.add_argument("session",
                    help="Transcript .jsonl path, or a session id globbed under ~/.claude/projects.")
    pi.add_argument("--out", required=True, help="Output dir for trace/analysis/render artifacts.")
    pi.set_defaults(func=cmd_import)

    pa = sub.add_parser("analyze", help="trace.jsonl -> analysis.json")
    pa.add_argument("out_dir", help="A run output dir containing trace.jsonl.")
    pa.set_defaults(func=cmd_analyze)

    prn = sub.add_parser("render", help="analysis.json -> flame.html")
    prn.add_argument("out_dir", help="A run output dir containing analysis.json.")
    prn.set_defaults(func=cmd_render)

    pc = sub.add_parser("compare", help="Compare two runs into a single before/after report.")
    pc.add_argument("dir_a", help="Baseline run dir.")
    pc.add_argument("dir_b", help="Fixed run dir.")
    pc.add_argument("--out", required=True, help="Output HTML report path.")
    pc.set_defaults(func=cmd_compare)

    pd = sub.add_parser("demo", help="baseline run -> fixed run -> compare (the full story).")
    pd.add_argument("--model", default=DEFAULT_MODEL, help=f"Demo-agent model (default: {DEFAULT_MODEL}).")
    pd.set_defaults(func=cmd_demo)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
