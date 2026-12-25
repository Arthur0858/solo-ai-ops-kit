#!/usr/bin/env python3
"""prompt_audit_cli.py - offline prompt noise, duplication, and token-range check.

Reads a prompt from a file or stdin and reports:

* size: characters, words, CJK characters, lines, paragraphs
* an estimated token range (a rough heuristic, not a tokenizer)
* duplicated paragraphs and duplicated lines
* noise signals: long runs of blank lines, trailing whitespace, repeated
  punctuation, very long lines, decorative separator lines

Nothing is sent over the network.

Exit codes:
  0  audit completed
  1  findings at or above --fail-on (only when that option is used)
  2  usage or read error

Only the Python standard library is used.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

__version__ = "1.0.0"

CJK_RE = re.compile(
    "[\u2e80-\u2eff\u3000-\u303f\u3040-\u30ff\u3100-\u312f\u31f0-\u31ff"
    "\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef"
    "\U00020000-\U0002fa1f]"
)
LATIN_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['\u2019\-][A-Za-z0-9]+)*")
REPEATED_PUNCT_RE = re.compile(r"([!?！？。.,，~～])\1{2,}")
SEPARATOR_RE = re.compile(r"^\s*([-=*_#~])\1{5,}\s*$")
PARAGRAPH_SPLIT_RE = re.compile(r"\n\s*\n")

# Heuristic token weights. Real tokenizers differ by model; treat as a range.
LATIN_CHARS_PER_TOKEN_LOW = 5.0   # fewer tokens
LATIN_CHARS_PER_TOKEN_HIGH = 3.0  # more tokens
CJK_TOKENS_LOW = 0.6
CJK_TOKENS_HIGH = 1.8


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def split_paragraphs(text: str) -> list[str]:
    return [p.strip() for p in PARAGRAPH_SPLIT_RE.split(text) if p.strip()]


def count_units(text: str) -> dict:
    cjk = 0
    latin_chars = 0
    other = 0
    for ch in text:
        if ch.isspace():
            continue
        if CJK_RE.match(ch):
            cjk += 1
        elif ch.isalnum():
            latin_chars += 1
        else:
            other += 1
    latin_words = len(LATIN_WORD_RE.findall(text))
    return {
        "characters": len(text),
        "characters_no_spaces": cjk + latin_chars + other,
        "cjk_characters": cjk,
        "latin_words": latin_words,
        "words_estimate": latin_words + cjk,
        "other_symbols": other,
        "lines": text.count("\n") + (1 if text and not text.endswith("\n") else 0),
    }


def estimate_tokens(text: str) -> dict:
    units = count_units(text)
    cjk = units["cjk_characters"]
    non_cjk = units["characters_no_spaces"] - cjk
    low = cjk * CJK_TOKENS_LOW + non_cjk / LATIN_CHARS_PER_TOKEN_LOW
    high = cjk * CJK_TOKENS_HIGH + non_cjk / LATIN_CHARS_PER_TOKEN_HIGH
    return {
        "low": int(math.floor(low)),
        "high": int(math.ceil(high)),
        "note": "rough heuristic range; actual counts depend on the model's tokenizer",
    }


def find_duplicates(items: list[str], min_length: int) -> list[dict]:
    counter: Counter = Counter()
    sample: dict[str, str] = {}
    for item in items:
        key = normalize(item)
        if len(key) < min_length:
            continue
        counter[key] += 1
        sample.setdefault(key, item.strip())
    dups = [
        {"text": sample[k][:120], "count": n}
        for k, n in counter.items()
        if n > 1
    ]
    dups.sort(key=lambda d: (-d["count"], d["text"]))
    return dups


def audit_prompt(text: str, long_line: int = 400, min_dup_length: int = 8) -> dict:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    paragraphs = split_paragraphs(text)

    dup_paragraphs = find_duplicates(paragraphs, min_dup_length)
    content_lines = [ln for ln in lines if ln.strip()]
    dup_lines = find_duplicates(content_lines, min_dup_length)

    blank_runs = 0
    run = 0
    for ln in lines:
        if ln.strip():
            if run >= 2:
                blank_runs += 1
            run = 0
        else:
            run += 1
    if run >= 2 and text.strip():
        blank_runs += 1

    trailing_ws = [i for i, ln in enumerate(lines, 1) if ln != ln.rstrip() and ln.strip()]
    repeated_punct = [i for i, ln in enumerate(lines, 1) if REPEATED_PUNCT_RE.search(ln)]
    long_lines = [i for i, ln in enumerate(lines, 1) if len(ln) > long_line]
    separators = [i for i, ln in enumerate(lines, 1) if SEPARATOR_RE.match(ln)]

    dup_para_extra = sum(d["count"] - 1 for d in dup_paragraphs)
    dup_line_extra = sum(d["count"] - 1 for d in dup_lines)
    para_chars = sum(len(normalize(p)) for p in paragraphs) or 1
    dup_chars = 0
    for d in dup_paragraphs:
        dup_chars += len(normalize(d["text"])) * (d["count"] - 1)
    duplicate_ratio = round(min(1.0, dup_chars / para_chars), 3)

    noise_points = (
        dup_para_extra * 3
        + max(0, dup_line_extra - dup_para_extra)
        + blank_runs
        + min(len(trailing_ws), 5)
        + len(repeated_punct)
        + len(separators)
    )
    if noise_points == 0:
        level = "low"
    elif noise_points <= 4:
        level = "medium"
    else:
        level = "high"

    suggestions: list[str] = []
    if dup_paragraphs:
        suggestions.append("Remove repeated paragraphs; one copy carries the same instruction.")
    if dup_line_extra > dup_para_extra:
        suggestions.append("Check repeated lines (for example copied rules or examples).")
    if blank_runs:
        suggestions.append("Collapse runs of blank lines to a single blank line.")
    if trailing_ws:
        suggestions.append("Trim trailing whitespace.")
    if repeated_punct:
        suggestions.append("Repeated punctuation rarely changes model behaviour; keep one mark.")
    if separators:
        suggestions.append("Decorative separator lines can be replaced by a short heading.")
    if long_lines:
        suggestions.append("Very long lines are harder to review; consider breaking them up.")

    return {
        "size": {**count_units(text), "paragraphs": len(paragraphs)},
        "estimated_tokens": estimate_tokens(text),
        "duplicate_paragraphs": dup_paragraphs,
        "duplicate_lines": dup_lines,
        "duplicate_paragraph_ratio": duplicate_ratio,
        "noise": {
            "blank_line_runs": blank_runs,
            "trailing_whitespace_lines": trailing_ws,
            "repeated_punctuation_lines": repeated_punct,
            "separator_lines": separators,
            "long_lines": long_lines,
            "long_line_threshold": long_line,
        },
        "noise_points": noise_points,
        "noise_level": level,
        "suggestions": suggestions,
    }


def render_text(report: dict, source: str) -> str:
    s = report["size"]
    t = report["estimated_tokens"]
    out = [f"Prompt audit: {source}"]
    out.append(
        f"Size: {s['characters']} chars, ~{s['words_estimate']} words, "
        f"{s['cjk_characters']} CJK chars, {s['lines']} lines, {s['paragraphs']} paragraphs"
    )
    out.append(f"Estimated tokens: {t['low']}-{t['high']} ({t['note']})")
    out.append(f"Noise level: {report['noise_level']} ({report['noise_points']} point(s))")
    out.append(f"Duplicate paragraph ratio: {report['duplicate_paragraph_ratio']}")
    if report["duplicate_paragraphs"]:
        out.append("Duplicated paragraphs:")
        for d in report["duplicate_paragraphs"]:
            out.append(f"  x{d['count']}  {d['text']}")
    if report["duplicate_lines"]:
        out.append("Duplicated lines:")
        for d in report["duplicate_lines"]:
            out.append(f"  x{d['count']}  {d['text']}")
    n = report["noise"]
    flags = []
    if n["blank_line_runs"]:
        flags.append(f"blank-line runs: {n['blank_line_runs']}")
    if n["trailing_whitespace_lines"]:
        flags.append("trailing whitespace on lines: " + ", ".join(map(str, n["trailing_whitespace_lines"][:10])))
    if n["repeated_punctuation_lines"]:
        flags.append("repeated punctuation on lines: " + ", ".join(map(str, n["repeated_punctuation_lines"][:10])))
    if n["separator_lines"]:
        flags.append("separator lines: " + ", ".join(map(str, n["separator_lines"][:10])))
    if n["long_lines"]:
        flags.append(f"lines longer than {n['long_line_threshold']} chars: " + ", ".join(map(str, n["long_lines"][:10])))
    if flags:
        out.append("Noise signals:")
        out.extend(f"  {f}" for f in flags)
    if report["suggestions"]:
        out.append("Suggestions:")
        out.extend(f"  - {x}" for x in report["suggestions"])
    return "\n".join(out)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="prompt_audit_cli.py",
        description="Offline check for prompt noise, duplicated passages, and an estimated token range.",
    )
    p.add_argument("file", nargs="?", default="-", help="prompt file, or - for stdin (default)")
    p.add_argument("--json", action="store_true", help="print JSON instead of text")
    p.add_argument("--long-line", type=int, default=400, help="line length flagged as long (default 400)")
    p.add_argument("--min-dup-length", type=int, default=8,
                   help="ignore duplicates shorter than this many normalized characters (default 8)")
    p.add_argument("--fail-on", choices=["medium", "high"], default=None,
                   help="exit 1 when the noise level is at least this level")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.long_line < 1 or args.min_dup_length < 1:
            raise ValueError("--long-line and --min-dup-length must be positive")
        if args.file == "-":
            data = sys.stdin.buffer.read()
            source = "stdin"
        else:
            path = Path(args.file)
            if not path.is_file():
                raise ValueError(f"file not found: {args.file}")
            data = path.read_bytes()
            source = args.file
        text = data.decode("utf-8", errors="replace")
    except (ValueError, OSError) as exc:
        print(f"prompt_audit_cli.py: error: {exc}", file=sys.stderr)
        return 2

    report = audit_prompt(text, args.long_line, args.min_dup_length)
    report["source"] = source
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
    else:
        print(render_text(report, source))

    if args.fail_on:
        order = {"low": 0, "medium": 1, "high": 2}
        if order[report["noise_level"]] >= order[args.fail_on]:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
