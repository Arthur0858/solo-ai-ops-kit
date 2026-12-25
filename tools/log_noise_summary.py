#!/usr/bin/env python3
"""log_noise_summary.py - read-only summary of repeated and noisy log lines.

Scans one or more log files (or stdin) without modifying them. Timestamps,
numbers, UUIDs, hex ids, and quoted values are masked so that lines that differ
only by those details are grouped together. The report shows the most repeated
patterns, repeated warnings/errors, and how much of the log the top patterns
account for, which helps decide what to trim or rate-limit.

Exit codes:
  0  summary produced
  2  usage or read error

Only the Python standard library is used.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

__version__ = "1.0.0"

MASKS = [
    (re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?"), "<ts>"),
    (re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2}\s+\d{2}:\d{2}:\d{2}\b"), "<ts>"),
    (re.compile(r"\b\d{4}-\d{2}-\d{2}\b"), "<date>"),
    (re.compile(r"\b\d{2}:\d{2}:\d{2}\b"), "<time>"),
    (re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"), "<uuid>"),
    (re.compile(r"\b0x[0-9a-fA-F]+\b"), "<hex>"),
    (re.compile(r"\b[0-9a-fA-F]{12,}\b"), "<hex>"),
    (re.compile(r"(['\"])(?:(?!\1).)*\1"), "<str>"),
    (re.compile(r"\b\d+(?:\.\d+)?\b"), "<n>"),
]
LEVEL_RE = re.compile(r"\b(CRITICAL|FATAL|ERROR|ERR|WARNING|WARN|NOTICE|INFO|DEBUG|TRACE)\b", re.IGNORECASE)
WARN_LEVELS = {"CRITICAL", "FATAL", "ERROR", "ERR", "WARNING", "WARN"}
WS_RE = re.compile(r"\s+")


def normalize_line(line: str) -> str:
    s = line.rstrip("\n")
    for rx, repl in MASKS:
        s = rx.sub(repl, s)
    return WS_RE.sub(" ", s).strip()


def level_of(line: str) -> str | None:
    m = LEVEL_RE.search(line)
    if not m:
        return None
    lvl = m.group(1).upper()
    return {"ERR": "ERROR", "WARN": "WARNING", "FATAL": "CRITICAL"}.get(lvl, lvl)


def summarize(lines, top: int = 10, min_repeat: int = 2) -> dict:
    patterns: Counter = Counter()
    levels: Counter = Counter()
    warn_patterns: Counter = Counter()
    examples: dict[str, str] = {}
    total = 0
    blank = 0
    for raw in lines:
        total += 1
        if not raw.strip():
            blank += 1
            continue
        key = normalize_line(raw)
        patterns[key] += 1
        examples.setdefault(key, raw.rstrip("\n")[:200])
        lvl = level_of(raw)
        if lvl:
            levels[lvl] += 1
            if lvl in WARN_LEVELS:
                warn_patterns[key] += 1

    content = total - blank
    repeated = {k: n for k, n in patterns.items() if n >= min_repeat}
    repeated_lines = sum(repeated.values())

    def rows(counter: Counter) -> list[dict]:
        items = [(k, n) for k, n in counter.items() if n >= min_repeat]
        items.sort(key=lambda kv: (-kv[1], kv[0]))
        return [
            {"pattern": k[:200], "count": n, "share": round(n / content, 4) if content else 0.0,
             "example": examples.get(k, "")}
            for k, n in items[:top]
        ]

    top_rows = rows(patterns)
    top_share = round(sum(r["count"] for r in top_rows) / content, 4) if content else 0.0
    return {
        "total_lines": total,
        "blank_lines": blank,
        "content_lines": content,
        "unique_patterns": len(patterns),
        "repeated_patterns": len(repeated),
        "lines_in_repeated_patterns": repeated_lines,
        "repetition_ratio": round(repeated_lines / content, 4) if content else 0.0,
        "top_patterns_share": top_share,
        "levels": dict(sorted(levels.items())),
        "top_patterns": top_rows,
        "repeated_warnings": rows(warn_patterns),
        "min_repeat": min_repeat,
    }


def render_text(report: dict, sources: list[str]) -> str:
    out = [f"Log noise summary: {', '.join(sources)}"]
    out.append(
        f"Lines: {report['total_lines']} total, {report['blank_lines']} blank, "
        f"{report['content_lines']} content"
    )
    out.append(
        f"Patterns: {report['unique_patterns']} unique, {report['repeated_patterns']} repeated "
        f"(>= {report['min_repeat']}x)"
    )
    out.append(
        f"Repetition ratio: {report['repetition_ratio']:.1%} of content lines belong to repeated patterns; "
        f"top patterns cover {report['top_patterns_share']:.1%}"
    )
    if report["levels"]:
        out.append("Levels: " + ", ".join(f"{k}={v}" for k, v in report["levels"].items()))
    if report["top_patterns"]:
        out.append("")
        out.append("Most repeated patterns:")
        for r in report["top_patterns"]:
            out.append(f"  {r['count']:>6}  ({r['share']:.1%})  {r['pattern']}")
    if report["repeated_warnings"]:
        out.append("")
        out.append("Repeated warnings/errors:")
        for r in report["repeated_warnings"]:
            out.append(f"  {r['count']:>6}  {r['pattern']}")
    if not report["top_patterns"]:
        out.append("")
        out.append("No repeated patterns found.")
    return "\n".join(out)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="log_noise_summary.py",
        description="Read-only summary of repeated log lines and repeated warnings.",
    )
    p.add_argument("files", nargs="*", help="log files, or none/- for stdin")
    p.add_argument("--top", type=int, default=10, help="patterns to list (default 10)")
    p.add_argument("--min-repeat", type=int, default=2, help="minimum count to call a pattern repeated (default 2)")
    p.add_argument("--encoding", default="utf-8", help="file encoding (default utf-8; undecodable bytes are replaced)")
    p.add_argument("--json", action="store_true", help="print JSON instead of text")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def _iter_lines(files: list[str], encoding: str, sources: list[str]):
    if not files or files == ["-"]:
        sources.append("stdin")
        for line in sys.stdin:
            yield line
        return
    for f in files:
        if f == "-":
            sources.append("stdin")
            for line in sys.stdin:
                yield line
            continue
        path = Path(f)
        if not path.is_file():
            raise ValueError(f"file not found: {f}")
        sources.append(f)
        with open(path, "r", encoding=encoding, errors="replace") as fh:
            for line in fh:
                yield line


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    sources: list[str] = []
    try:
        if args.top < 1 or args.min_repeat < 1:
            raise ValueError("--top and --min-repeat must be positive")
        try:
            "".encode(args.encoding)
        except LookupError as exc:
            raise ValueError(f"unknown encoding: {args.encoding}") from exc
        report = summarize(_iter_lines(args.files, args.encoding, sources), args.top, args.min_repeat)
    except (ValueError, OSError) as exc:
        print(f"log_noise_summary.py: error: {exc}", file=sys.stderr)
        return 2
    report["sources"] = sources
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
    else:
        print(render_text(report, sources))
    return 0


if __name__ == "__main__":
    sys.exit(main())
