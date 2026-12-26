#!/usr/bin/env python3
"""Unified CLI entry point for Solo AI Ops Kit (`solo-ai-ops`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from solo_ai_ops import __version__
from solo_ai_ops.demo import run_demo
from solo_ai_ops.doctor import render_doctor_text, run_doctor
from solo_ai_ops.html_report import render_doctor_html
from tools import change_gate, cron_collision_audit, log_noise_summary, prompt_audit_cli

EXIT_OK = 0
EXIT_ERROR = 2
EXIT_SCORE_BELOW_THRESHOLD = 11

DELEGATED_TOOLS = {
    "gate": change_gate.main,
    "cron": cron_collision_audit.main,
    "prompt": prompt_audit_cli.main,
    "logs": log_noise_summary.main,
}


def _build_doctor_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="solo-ai-ops doctor",
        description="Run an offline Poka-Yoke health audit across crontab, prompts, and logs.",
    )
    p.add_argument("--crontab", help="Path to crontab file to inspect.")
    p.add_argument(
        "--prompts",
        action="append",
        help="Prompt file or directory to inspect (repeatable).",
    )
    p.add_argument(
        "--logs",
        action="append",
        help="Log file or directory to inspect (repeatable).",
    )
    p.add_argument("--days", type=int, default=7, help="Crontab simulation window in days (default: 7).")
    p.add_argument("--start-date", help="Simulation start date YYYY-MM-DD (default: today).")
    p.add_argument("--peak-threshold", type=int, default=3, help="Minimum starts per hour to flag peak hours.")
    p.add_argument("--min-repeat", type=int, default=2, help="Minimum log pattern count to flag repetition.")
    p.add_argument("--long-line", type=int, default=400, help="Prompt long-line threshold in characters.")
    p.add_argument("--top", type=int, default=10, help="Top items to include in reports.")
    p.add_argument("--html", help="Write a single-file offline Japanese-aesthetic HTML report to this path.")
    p.add_argument("--title", default="Solo AI Ops Doctor — Poka-Yoke Health Report", help="Custom HTML report title.")
    p.add_argument("--json", action="store_true", help="Print JSON report to stdout.")
    p.add_argument(
        "--fail-under",
        type=int,
        default=None,
        help="Exit with code 11 if health_score is below this threshold (for CI gates).",
    )
    return p


def _build_demo_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="solo-ai-ops demo",
        description="Run a 5-second zero-setup Poka-Yoke audit on the bundled sample workspace.",
    )
    p.add_argument("--html", help="Also write the offline HTML report to this path.")
    p.add_argument("--json", action="store_true", help="Print JSON report to stdout.")
    return p


def _run_doctor_cmd(argv: list[str]) -> int:
    parser = _build_doctor_parser()
    args = parser.parse_args(argv)
    try:
        report = run_doctor(
            crontab_path=args.crontab,
            prompts_paths=args.prompts,
            logs_paths=args.logs,
            days=args.days,
            start_date=args.start_date,
            peak_threshold=args.peak_threshold,
            min_repeat=args.min_repeat,
            long_line=args.long_line,
            top=args.top,
        )
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if args.html:
        out_path = Path(args.html)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(render_doctor_html(report, title=args.title), encoding="utf-8")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_doctor_text(report))
        if args.html:
            print(f"\nHTML report written to: {args.html}")

    if args.fail_under is not None and report["health_score"] < args.fail_under:
        return EXIT_SCORE_BELOW_THRESHOLD
    return EXIT_OK


def _run_demo_cmd(argv: list[str]) -> int:
    parser = _build_demo_parser()
    args = parser.parse_args(argv)
    report = run_demo()

    if args.html:
        out_path = Path(args.html)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            render_doctor_html(report, title="Solo AI Ops Demo — Poka-Yoke Health Report"),
            encoding="utf-8",
        )

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_doctor_text(report))
        if args.html:
            print(f"\nDemo HTML report written to: {args.html}")
    return EXIT_OK


def _print_root_help() -> None:
    print(
        f"""Solo AI Ops Kit v{__version__} — Zero-dependency Poka-Yoke pre-checks for solo AI builders.

Usage:
  solo-ai-ops <command> [options]

Commands:
  doctor   Run an integrated offline audit (crontab + prompts + logs) with optional HTML report
  demo     5-second zero-setup demo on the bundled sample workspace
  gate     Run change_gate.py (skip unchanged inputs; exit 10 when unchanged)
  cron     Run cron_collision_audit.py (find colliding minutes and peak hours)
  prompt   Run prompt_audit_cli.py (find duplicate paragraphs, noise, token estimate)
  logs     Run log_noise_summary.py (group repeated log lines and warning bursts)

Options:
  -h, --help      Show this help message and exit
  -V, --version   Show version and exit

Examples:
  solo-ai-ops demo --html demo-report.html
  solo-ai-ops doctor --crontab ./crontab.txt --prompts ./prompts/ --logs ./logs/ --html report.html
"""
    )


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        _print_root_help()
        return EXIT_OK
    if args[0] in ("-V", "--version"):
        print(f"solo-ai-ops {__version__}")
        return EXIT_OK

    cmd, rest = args[0], args[1:]
    if cmd == "doctor":
        return _run_doctor_cmd(rest)
    if cmd == "demo":
        return _run_demo_cmd(rest)
    if cmd in DELEGATED_TOOLS:
        return DELEGATED_TOOLS[cmd](rest)

    print(f"error: unknown command '{cmd}'. Run 'solo-ai-ops --help' for usage.", file=sys.stderr)
    return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
