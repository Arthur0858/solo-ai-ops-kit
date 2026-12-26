#!/usr/bin/env python3
"""Unified CLI entry point for Solo AI Ops Kit (`solo-ai-ops`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from solo_ai_ops import __version__
from solo_ai_ops.badge import render_health_badge_svg
from solo_ai_ops.compare import compare_doctor_reports, render_compare_markdown, render_compare_text
from solo_ai_ops.demo import run_demo
from solo_ai_ops.doctor import (
    discover_workspace_inputs,
    read_system_crontab,
    render_doctor_text,
    run_doctor,
)
from solo_ai_ops.fixer import (
    fix_crontab_text,
    fix_prompt_text,
    render_crontab_fix_text,
    render_prompt_fix_text,
)
from solo_ai_ops.html_report import render_doctor_html
from solo_ai_ops.init_wizard import run_init
from solo_ai_ops.markdown_report import render_doctor_markdown
from solo_ai_ops.repo_scan import run_repo_doctor
from solo_ai_ops.sarif_report import render_doctor_sarif_json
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
    p.add_argument("--repo", help="Recursively scan an entire repository (workflows, crontabs, prompts) and output Top 3 ROI fixes.")
    p.add_argument("--auto", action="store_true", help="Auto-discover crontab/prompts/logs in --root (default: current dir).")
    p.add_argument("--root", default=".", help="Workspace root for --auto discovery (default: current directory).")
    p.add_argument("--system-crontab", action="store_true", help="Read current user's crontab via 'crontab -l'.")
    p.add_argument("--crontab", help="Path to crontab file to inspect.")
    p.add_argument("--prompts", action="append", help="Prompt file or directory to inspect (repeatable).")
    p.add_argument("--logs", action="append", help="Log file or directory to inspect (repeatable).")
    p.add_argument("--days", type=int, default=7, help="Crontab simulation window in days (default: 7).")
    p.add_argument("--start-date", help="Simulation start date YYYY-MM-DD (default: today).")
    p.add_argument("--peak-threshold", type=int, default=3, help="Minimum starts per hour to flag peak hours.")
    p.add_argument("--min-repeat", type=int, default=2, help="Minimum log pattern count to flag repetition.")
    p.add_argument("--long-line", type=int, default=400, help="Prompt long-line threshold in characters.")
    p.add_argument("--top", type=int, default=10, help="Top items to include in reports.")
    p.add_argument("--html", help="Write a single-file offline Japanese-aesthetic HTML report to this path.")
    p.add_argument("--badge", help="Write a self-contained offline SVG health badge to this path.")
    p.add_argument("--sarif", help="Write a SARIF 2.1.0 report JSON file for GitHub Code Scanning.")
    p.add_argument("--title", default="Solo AI Ops Doctor — Poka-Yoke Health Report", help="Custom HTML/Markdown report title.")
    p.add_argument("--cost-per-1k-tokens", type=float, default=None, help="Optional USD per 1K tokens for transparent monthly idle-burn formula estimate.")
    p.add_argument("--tokens-per-run", type=int, default=2000, help="Assumed tokens per ungated AI cron run (default: 2000).")
    p.add_argument("--idle-ratio", type=float, default=0.5, help="Assumed fraction of ungated runs that are idle (0.0-1.0, default: 0.5).")
    p.add_argument("--json", action="store_true", help="Print JSON report to stdout.")
    p.add_argument("--markdown", action="store_true", help="Print GitHub-flavored Markdown summary card to stdout.")
    p.add_argument("--format", choices=("text", "json", "github-summary"), default=None, help="Output format (text, json, or github-summary).")
    p.add_argument("--compare", nargs=2, metavar=("BEFORE_JSON", "AFTER_JSON"), help="Compare two doctor JSON reports (before vs. after) and show score & savings deltas.")
    p.add_argument("--fail-under", type=int, default=None, help="Exit with code 11 if health_score is below this threshold (for CI gates).")
    return p


def _build_demo_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="solo-ai-ops demo",
        description="Run a 5-second zero-setup Poka-Yoke audit on the bundled sample workspace.",
    )
    p.add_argument("--html", help="Also write the offline HTML report to this path.")
    p.add_argument("--badge", help="Also write an offline SVG health badge to this path.")
    p.add_argument("--json", action="store_true", help="Print JSON report to stdout.")
    p.add_argument("--markdown", action="store_true", help="Print GitHub-flavored Markdown summary card to stdout.")
    p.add_argument("--format", choices=("text", "json", "github-summary"), default=None, help="Output format (text, json, or github-summary).")
    return p


def _build_fix_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="solo-ai-ops fix",
        description="Non-destructive Poka-Yoke auto-fixer for noisy prompts and colliding crontabs.",
    )
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--prompt", help="Path to a prompt file to clean and slim down.")
    group.add_argument("--crontab", help="Path to a crontab file to stagger and gate-wrap.")
    p.add_argument("--out", help="Write the fixed output to this new path (never overwrites source unless explicitly given).")
    p.add_argument("--no-gate", action="store_true", help="For --crontab: stagger times only without adding change_gate wrappers.")
    p.add_argument("--diff", action="store_true", help="For --prompt: include a unified diff in text output.")
    p.add_argument("--json", action="store_true", help="Print structured JSON result to stdout.")
    return p


def _build_init_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="solo-ai-ops init",
        description="Generate GitHub Actions workflow and/or pre-commit config (dry-run by default; never overwrites without --force).",
    )
    p.add_argument("--out-dir", default=".", help="Target repository directory (default: current directory).")
    p.add_argument("--workflow", action="store_true", help="Include .github/workflows/solo-ai-ops.yml (default if no target flag given).")
    p.add_argument("--pre-commit", action="store_true", help="Include .pre-commit-config.yaml.")
    p.add_argument("--all", action="store_true", help="Include both GitHub Actions workflow and pre-commit config.")
    p.add_argument("--write", action="store_true", help="Write files to disk (default is --dry-run preview).")
    p.add_argument("--dry-run", action="store_true", help="Preview generated files without writing to disk (default).")
    p.add_argument("--force", action="store_true", help="Allow overwriting existing files when --write is set.")
    p.add_argument("--fail-under", type=int, default=70, help="CI fail-under score threshold in generated workflow (default: 70).")
    p.add_argument("--json", action="store_true", help="Print JSON summary to stdout.")
    return p


def _resolve_format(args: argparse.Namespace) -> str:
    if args.format:
        return args.format
    if args.json:
        return "json"
    if args.markdown:
        return "github-summary"
    return "text"


def _run_doctor_cmd(argv: list[str]) -> int:
    parser = _build_doctor_parser()
    args = parser.parse_args(argv)

    if args.compare:
        before_path, after_path = Path(args.compare[0]), Path(args.compare[1])
        try:
            before_data = json.loads(before_path.read_text(encoding="utf-8"))
            after_data = json.loads(after_path.read_text(encoding="utf-8"))
            diff = compare_doctor_reports(before_data, after_data)
        except (FileNotFoundError, OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"error: failed to compare reports: {exc}", file=sys.stderr)
            return EXIT_ERROR
        fmt = _resolve_format(args)
        if fmt == "json":
            print(json.dumps(diff, ensure_ascii=False, indent=2))
        elif fmt == "github-summary":
            title = args.title if args.title != "Solo AI Ops Doctor — Poka-Yoke Health Report" else "Solo AI Ops Doctor — Before vs. After Comparison"
            print(render_compare_markdown(diff, title=title))
        else:
            print(render_compare_text(diff))
        return EXIT_OK

    if args.repo:
        try:
            report = run_repo_doctor(
                args.repo,
                days=args.days,
                start_date=args.start_date,
                peak_threshold=args.peak_threshold,
                min_repeat=args.min_repeat,
                long_line=args.long_line,
                top=args.top,
                cost_per_1k_tokens=args.cost_per_1k_tokens,
                tokens_per_run=args.tokens_per_run,
                idle_ratio=args.idle_ratio,
            )
        except (ValueError, FileNotFoundError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return EXIT_ERROR
        if args.html:
            out_path = Path(args.html)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(render_doctor_html(report, title=args.title), encoding="utf-8")
        if args.badge:
            bpath = Path(args.badge)
            bpath.parent.mkdir(parents=True, exist_ok=True)
            bpath.write_text(render_health_badge_svg(report["health_score"], report["grade"]), encoding="utf-8")
        if args.sarif:
            spath = Path(args.sarif)
            spath.parent.mkdir(parents=True, exist_ok=True)
            spath.write_text(render_doctor_sarif_json(report), encoding="utf-8")
        fmt = _resolve_format(args)
        if fmt == "json":
            print(json.dumps(report, ensure_ascii=False, indent=2))
        elif fmt == "github-summary":
            print(render_doctor_markdown(report, title=args.title))
        else:
            print(render_doctor_text(report))
            if report.get("top_recommendations"):
                print("\nTop 3 high-ROI stop-bleeding recommendations:")
                for i, rec in enumerate(report["top_recommendations"], 1):
                    print(f"  {i}. [{rec['severity'].upper()}] {rec['title']}")
        if args.fail_under is not None and report["health_score"] < args.fail_under:
            return EXIT_SCORE_BELOW_THRESHOLD
        return EXIT_OK

    crontab_path = args.crontab
    crontab_text = None
    prompts_paths = args.prompts
    logs_paths = args.logs

    if args.system_crontab:
        try:
            crontab_text = read_system_crontab()
        except RuntimeError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return EXIT_ERROR

    if args.auto or (not crontab_path and crontab_text is None and not prompts_paths and not logs_paths):
        found = discover_workspace_inputs(args.root)
        crontab_path = crontab_path or found["crontab_path"]
        prompts_paths = prompts_paths or (found["prompts_paths"] or None)
        logs_paths = logs_paths or (found["logs_paths"] or None)

    try:
        report = run_doctor(
            crontab_path=crontab_path,
            crontab_text=crontab_text,
            prompts_paths=prompts_paths,
            logs_paths=logs_paths,
            days=args.days,
            start_date=args.start_date,
            peak_threshold=args.peak_threshold,
            min_repeat=args.min_repeat,
            long_line=args.long_line,
            top=args.top,
            cost_per_1k_tokens=args.cost_per_1k_tokens,
            tokens_per_run=args.tokens_per_run,
            idle_ratio=args.idle_ratio,
        )
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if args.html:
        out_path = Path(args.html)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(render_doctor_html(report, title=args.title), encoding="utf-8")

    if args.badge:
        bpath = Path(args.badge)
        bpath.parent.mkdir(parents=True, exist_ok=True)
        bpath.write_text(render_health_badge_svg(report["health_score"], report["grade"]), encoding="utf-8")

    if args.sarif:
        spath = Path(args.sarif)
        spath.parent.mkdir(parents=True, exist_ok=True)
        spath.write_text(render_doctor_sarif_json(report), encoding="utf-8")

    fmt = _resolve_format(args)
    if fmt == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif fmt == "github-summary":
        print(render_doctor_markdown(report, title=args.title))
    else:
        print(render_doctor_text(report))
        if args.html:
            print(f"\nHTML report written to: {args.html}")
        if args.badge:
            print(f"SVG badge written to: {args.badge}")
        if args.sarif:
            print(f"SARIF 2.1.0 report written to: {args.sarif}")

    if args.fail_under is not None and report["health_score"] < args.fail_under:
        return EXIT_SCORE_BELOW_THRESHOLD
    return EXIT_OK


def _run_demo_cmd(argv: list[str]) -> int:
    parser = _build_demo_parser()
    args = parser.parse_args(argv)
    report = run_demo()
    title = "Solo AI Ops Demo — Poka-Yoke Health Report"

    if args.html:
        out_path = Path(args.html)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(render_doctor_html(report, title=title), encoding="utf-8")

    if args.badge:
        bpath = Path(args.badge)
        bpath.parent.mkdir(parents=True, exist_ok=True)
        bpath.write_text(render_health_badge_svg(report["health_score"], report["grade"]), encoding="utf-8")

    fmt = _resolve_format(args)
    if fmt == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif fmt == "github-summary":
        print(render_doctor_markdown(report, title=title))
    else:
        print(render_doctor_text(report))
        if args.html:
            print(f"\nDemo HTML report written to: {args.html}")
        if args.badge:
            print(f"Demo SVG badge written to: {args.badge}")
    return EXIT_OK


def _run_fix_cmd(argv: list[str]) -> int:
    parser = _build_fix_parser()
    args = parser.parse_args(argv)

    if args.prompt:
        src = Path(args.prompt)
        if not src.is_file():
            print(f"error: prompt file not found: {src}", file=sys.stderr)
            return EXIT_ERROR
        res = fix_prompt_text(src.read_text(encoding="utf-8", errors="replace"))
        if args.out:
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(res["fixed_text"], encoding="utf-8")
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(render_prompt_fix_text(res, show_diff=args.diff))
            if args.out:
                print(f"\nCleaned prompt written to: {args.out}")
        return EXIT_OK

    src = Path(args.crontab)
    if not src.is_file():
        print(f"error: crontab file not found: {src}", file=sys.stderr)
        return EXIT_ERROR
    res = fix_crontab_text(src.read_text(encoding="utf-8", errors="replace"), wrap_gate=not args.no_gate)
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(res["fixed_text"], encoding="utf-8")
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(render_crontab_fix_text(res))
        if args.out:
            print(f"\nFixed crontab written to: {args.out}")
    return EXIT_OK


def _run_init_cmd(argv: list[str]) -> int:
    parser = _build_init_parser()
    args = parser.parse_args(argv)
    include_wf = args.workflow or args.all or (not args.workflow and not args.pre_commit)
    include_pc = args.pre_commit or args.all
    do_write = bool(args.write and not args.dry_run)
    res = run_init(
        args.out_dir,
        include_workflow=include_wf,
        include_pre_commit=include_pc,
        write=do_write,
        force=args.force,
        fail_under=args.fail_under,
    )
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"=== Solo AI Ops Init ({res['mode']}) ===")
        for f in res["files"]:
            print(f"  [{f['action']}] {f['path']}")
            if f["action"] == "dry-run":
                print("--- preview ---")
                print(f["content"].rstrip())
                print("---------------")
        if res["mode"] == "dry-run":
            print("Tip: pass --write to create these files (existing files are never overwritten without --force).")
    return EXIT_OK


def _print_root_help() -> None:
    print(
        f"""Solo AI Ops Kit v{__version__} — Zero-dependency Poka-Yoke pre-checks & auto-fixes for solo AI builders.

Usage:
  solo-ai-ops <command> [options]

Commands:
  doctor   Run an integrated offline audit (--auto, --system-crontab, --html, --badge, --markdown)
  fix      Non-destructive auto-fixer for noisy prompts and colliding crontabs
  init     Generate GitHub Actions workflow & pre-commit config (dry-run by default)
  demo     5-second zero-setup demo on the bundled sample workspace
  gate     Run change_gate.py (skip unchanged inputs; exit 10 when unchanged)
  cron     Run cron_collision_audit.py (find colliding minutes and peak hours)
  prompt   Run prompt_audit_cli.py (find duplicate paragraphs, noise, token estimate)
  logs     Run log_noise_summary.py (group repeated log lines and warning bursts)

Options:
  -h, --help      Show this help message and exit
  -V, --version   Show version and exit

Examples:
  solo-ai-ops demo --html demo-report.html --badge health.svg
  solo-ai-ops doctor --auto --format github-summary
  solo-ai-ops init --all --write
  solo-ai-ops fix --prompt ./prompts/daily-digest.md --diff --out ./prompts/daily-digest.clean.md
"""
    )


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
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
    if cmd == "fix":
        return _run_fix_cmd(rest)
    if cmd == "init":
        return _run_init_cmd(rest)
    if cmd in DELEGATED_TOOLS:
        return DELEGATED_TOOLS[cmd](rest)

    print(f"error: unknown command '{cmd}'. Run 'solo-ai-ops --help' for usage.", file=sys.stderr)
    return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
