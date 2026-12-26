#!/usr/bin/env python3
"""solo_ai_ops.fixer: non-destructive Poka-Yoke auto-fixer for prompts and crontabs.

Zero external dependencies. Offline only. Never overwrites source files unless
the caller explicitly passes an output path.
"""

from __future__ import annotations

import datetime as _dt
import difflib
import re
from pathlib import Path

from tools import cron_collision_audit, prompt_audit_cli

PRIME_MINUTES = [3, 7, 13, 19, 23, 29, 37, 41, 47, 53, 11, 17, 31, 43, 59]

GATE_GUARD_RE = re.compile(r"(change_gate|flock|lockfile|solo-ai-ops\s+gate)", re.IGNORECASE)
AI_JOB_HINT_RE = re.compile(
    r"(llm|gpt|claude|gemini|grok|openai|anthropic|agent|prompt|ai|summary|digest|bot|post|publish|sync)",
    re.IGNORECASE,
)

SEPARATOR_LINE_RE = re.compile(r"^\s*([=\-*_~#])\1{7,}\s*$")
REPEAT_PUNCT_RE = re.compile(r"([!！?？。\.])\1{2,}")

# Safe, conservative boilerplate prefixes/suffixes (ZH / EN / JA)
POLITE_PREFIX_RES = [
    re.compile(r"^\s*(?:你好|您好|哈囉|嗨)[，,！!\s]*(?:請問|可以|麻煩)?(?:你|您)?(?:幫我|協助我)?\s*"),
    re.compile(r"^\s*(?:please\s+)?(?:kindly\s+)?(?:could you|can you|would you)\s+(?:please\s+)?(?:help me\s+)?", re.IGNORECASE),
    re.compile(r"^\s*(?:こんにちは|お疲れ様です|いつもありがとうございます)[。、！!\s]*"),
]
POLITE_ONLY_LINE_RES = [
    re.compile(r"^\s*(?:謝謝|謝謝你|感謝|麻煩你了|辛苦了|萬分感謝)[！!。\.]*\s*$"),
    re.compile(r"^\s*(?:thank you(?: so much| very much)?|thanks(?: a lot| in advance)?|much appreciated)[!\.]*\s*$", re.IGNORECASE),
    re.compile(r"^\s*(?:よろしくお願いします|よろしくお願いいたします|ありがとうございます)[。！!]*\s*$"),
]


def _slugify(cmd: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9]+", cmd.lower())
    filtered = [t for t in tokens if t not in {"usr", "local", "bin", "python", "python3", "bash", "sh", "srv", "var", "opt", "home"}]
    slug = "-".join(filtered[:4]) or "job"
    return slug[:36]


def fix_prompt_text(text: str) -> dict:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    """Clean prompt noise deterministically without altering core instructions."""
    before_audit = prompt_audit_cli.audit_prompt(text)
    raw_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    changes: list[str] = []
    removed_sep = 0
    removed_polite_lines = 0
    trimmed_prefixes = 0
    trimmed_trailing = 0
    collapsed_punct = 0

    stage1: list[str] = []
    for line in raw_lines:
        # Preserve markdown table divider lines like |---|---|
        if "|" not in line and SEPARATOR_LINE_RE.match(line):
            removed_sep += 1
            continue
        if any(rx.match(line) for rx in POLITE_ONLY_LINE_RES):
            removed_polite_lines += 1
            continue
        cleaned = line.rstrip()
        if len(cleaned) != len(line):
            trimmed_trailing += 1
        for prx in POLITE_PREFIX_RES:
            m = prx.match(cleaned)
            if m and len(cleaned) - m.end() >= 6:
                cleaned = cleaned[m.end():].lstrip()
                trimmed_prefixes += 1
                break
        new_cleaned = REPEAT_PUNCT_RE.sub(r"\1", cleaned)
        if new_cleaned != cleaned:
            collapsed_punct += 1
            cleaned = new_cleaned
        stage1.append(cleaned)

    # Collapse multiple blank lines into a single blank line
    stage2: list[str] = []
    blank_run = 0
    collapsed_blanks = 0
    for line in stage1:
        if line.strip() == "":
            blank_run += 1
            if blank_run == 1:
                stage2.append("")
            else:
                collapsed_blanks += 1
        else:
            blank_run = 0
            stage2.append(line)

    # Remove duplicate paragraphs (case/whitespace normalized, >= 20 chars)
    joined = "\n".join(stage2).strip()
    paragraphs = re.split(r"\n\s*\n", joined) if joined else []
    seen_paras: set[str] = set()
    kept_paras: list[str] = []
    removed_dup_paras = 0
    for para in paragraphs:
        norm = re.sub(r"\s+", " ", para.strip().lower())
        if len(norm) >= 20 and norm in seen_paras:
            removed_dup_paras += 1
            continue
        if len(norm) >= 20:
            seen_paras.add(norm)
        kept_paras.append(para)

    fixed = ("\n\n".join(kept_paras).strip() + "\n") if kept_paras else ""
    after_audit = prompt_audit_cli.audit_prompt(fixed)

    if removed_dup_paras:
        changes.append(f"Removed {removed_dup_paras} duplicate paragraph(s)")
    if removed_sep:
        changes.append(f"Removed {removed_sep} decorative separator line(s)")
    if removed_polite_lines:
        changes.append(f"Removed {removed_polite_lines} standalone filler/courtesy line(s)")
    if trimmed_prefixes:
        changes.append(f"Trimmed {trimmed_prefixes} redundant polite opening phrase(s)")
    if collapsed_blanks:
        changes.append(f"Collapsed {collapsed_blanks} excess blank line(s)")
    if trimmed_trailing:
        changes.append(f"Trimmed trailing whitespace on {trimmed_trailing} line(s)")
    if collapsed_punct:
        changes.append(f"Normalized repeated punctuation on {collapsed_punct} line(s)")

    before_chars = before_audit["size"]["characters"]
    after_chars = after_audit["size"]["characters"]
    saved_chars = max(0, before_chars - after_chars)
    before_low = before_audit["estimated_tokens"]["low"]
    before_high = before_audit["estimated_tokens"]["high"]
    after_low = after_audit["estimated_tokens"]["low"]
    after_high = after_audit["estimated_tokens"]["high"]
    before_mid = round((before_low + before_high) / 2)
    after_mid = round((after_low + after_high) / 2)
    saved_tokens_mid = max(0, before_mid - after_mid)
    saved_pct = round((saved_chars / before_chars) * 100, 1) if before_chars > 0 else 0.0

    diff_lines = list(
        difflib.unified_diff(
            text.splitlines(keepends=True),
            fixed.splitlines(keepends=True),
            fromfile="before",
            tofile="after",
            n=2,
        )
    )

    return {
        "fixed_text": fixed,
        "before": {
            "chars": before_chars,
            "est_tokens_low": before_low,
            "est_tokens_high": before_high,
            "est_tokens_mid": before_mid,
            "noise_score": before_audit["noise_points"],
            "noise_level": before_audit["noise_level"],
        },
        "after": {
            "chars": after_chars,
            "est_tokens_low": after_low,
            "est_tokens_high": after_high,
            "est_tokens_mid": after_mid,
            "noise_score": after_audit["noise_points"],
            "noise_level": after_audit["noise_level"],
        },
        "saved_chars": saved_chars,
        "saved_tokens_mid": saved_tokens_mid,
        "saved_pct": saved_pct,
        "changes": changes,
        "diff": "".join(diff_lines),
    }


def fix_crontab_text(text: str, *, wrap_gate: bool = True, days: int = 7) -> dict:
    """Stagger colliding cron jobs onto prime-minute offsets and optionally add change_gate guards."""
    start_dt = _dt.datetime(2026, 1, 1)
    before_jobs, _ = cron_collision_audit.parse_crontab(text, strict=False)
    before_sim = cron_collision_audit.audit(before_jobs, start=start_dt, days=days, peak_threshold=3, top=10) if before_jobs else {
        "collision_minutes": 0, "max_jobs_in_one_minute": 0, "total_job_starts": 0
    }

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out_lines: list[str] = []
    used_single_minutes: set[int] = set()
    prime_idx = 0
    staggered_count = 0
    gated_count = 0
    changes: list[str] = []

    def next_prime_minute() -> int:
        nonlocal prime_idx
        for _ in range(len(PRIME_MINUTES)):
            cand = PRIME_MINUTES[prime_idx % len(PRIME_MINUTES)]
            prime_idx += 1
            if cand not in used_single_minutes:
                used_single_minutes.add(cand)
                return cand
        cand = PRIME_MINUTES[prime_idx % len(PRIME_MINUTES)]
        prime_idx += 1
        return cand

    for raw in lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or ("=" in stripped.split()[0] and not stripped.startswith("@")):
            out_lines.append(raw)
            continue

        parts = stripped.split(None, 5)
        if stripped.startswith("@"):
            shortcut = parts[0].lower()
            cmd = stripped[len(parts[0]):].strip()
            expanded = cron_collision_audit.SHORTCUTS.get(shortcut)
            if expanded and cmd:
                flds = expanded.split()
                new_min = next_prime_minute()
                flds[0] = str(new_min)
                staggered_count += 1
                changes.append(f"Staggered {shortcut} -> {' '.join(flds)} ({cmd[:45]})")
                if wrap_gate and AI_JOB_HINT_RE.search(cmd) and not GATE_GUARD_RE.search(cmd):
                    slug = _slugify(cmd)
                    cmd = f"solo-ai-ops gate --state ~/.cache/solo-ai-ops/{slug}.state ./inputs && {cmd}"
                    gated_count += 1
                out_lines.append(f"{' '.join(flds)} {cmd}")
            else:
                out_lines.append(raw)
            continue

        if len(parts) < 6:
            out_lines.append(raw)
            continue

        m_fld, h_fld, dom_fld, mon_fld, dow_fld, cmd = parts
        orig_m = m_fld

        # Stagger single-minute (especially :00/:30 or duplicate) or step-from-zero schedules
        if m_fld.isdigit():
            m_val = int(m_fld)
            if m_val in {0, 30} or m_val in used_single_minutes:
                new_m = next_prime_minute()
                m_fld = str(new_m)
                staggered_count += 1
                changes.append(f"Staggered minute {orig_m} -> {m_fld} ({cmd[:45]})")
            else:
                used_single_minutes.add(m_val)
        elif m_fld.startswith("*/") and m_fld[2:].isdigit():
            step = int(m_fld[2:])
            if step in {5, 10, 15, 20, 30}:
                offset = (next_prime_minute() % step) or 1
                vals = ",".join(str(v) for v in range(offset, 60, step))
                m_fld = vals
                staggered_count += 1
                changes.append(f"Offset step {orig_m} -> {m_fld} ({cmd[:45]})")

        if wrap_gate and AI_JOB_HINT_RE.search(cmd) and not GATE_GUARD_RE.search(cmd):
            slug = _slugify(cmd)
            cmd = f"solo-ai-ops gate --state ~/.cache/solo-ai-ops/{slug}.state ./inputs && {cmd}"
            gated_count += 1
            changes.append(f"Wrapped AI job with change_gate ({slug})")

        out_lines.append(f"{m_fld} {h_fld} {dom_fld} {mon_fld} {dow_fld} {cmd}")

    fixed_text = "\n".join(out_lines).rstrip() + "\n"
    after_jobs, _ = cron_collision_audit.parse_crontab(fixed_text, strict=False)
    after_sim = cron_collision_audit.audit(after_jobs, start=start_dt, days=days, peak_threshold=3, top=10) if after_jobs else {
        "collision_minutes": 0, "max_jobs_in_one_minute": 0, "total_job_starts": 0
    }

    return {
        "fixed_text": fixed_text,
        "before_collision_minutes": before_sim["collision_minutes"],
        "after_collision_minutes": after_sim["collision_minutes"],
        "before_max_concurrent": before_sim.get("max_jobs_in_one_minute", 0),
        "after_max_concurrent": after_sim.get("max_jobs_in_one_minute", 0),
        "staggered_jobs": staggered_count,
        "gated_jobs": gated_count,
        "changes": changes,
    }


def render_prompt_fix_text(res: dict, *, show_diff: bool = False) -> str:
    lines = [
        "=== Solo AI Ops Prompt Fix (Non-Destructive) ===",
        f"Before : {res['before']['chars']} chars | ~{res['before']['est_tokens_mid']} est. tokens | noise={res['before']['noise_score']} ({res['before']['noise_level']})",
        f"After  : {res['after']['chars']} chars | ~{res['after']['est_tokens_mid']} est. tokens | noise={res['after']['noise_score']} ({res['after']['noise_level']})",
        f"Saved  : {res['saved_chars']} chars ({res['saved_pct']}%) | ~{res['saved_tokens_mid']} est. tokens",
    ]
    if res["changes"]:
        lines.append("")
        lines.append("Changes applied:")
        for c in res["changes"]:
            lines.append(f"  - {c}")
    else:
        lines.append("")
        lines.append("Prompt is already clean — no noisy patterns detected.")
    if show_diff and res["diff"]:
        lines.append("")
        lines.append("--- Unified Diff ---")
        lines.append(res["diff"].rstrip())
    return "\n".join(lines)


def render_crontab_fix_text(res: dict) -> str:
    lines = [
        "=== Solo AI Ops Crontab Fix (Non-Destructive) ===",
        f"Collision minutes (7d): {res['before_collision_minutes']} -> {res['after_collision_minutes']}",
        f"Peak concurrent jobs  : {res['before_max_concurrent']} -> {res['after_max_concurrent']}",
        f"Jobs staggered        : {res['staggered_jobs']}",
        f"AI jobs gate-wrapped  : {res['gated_jobs']}",
        "",
        "--- Suggested Fixed Crontab (review paths before installing) ---",
        res["fixed_text"].rstrip(),
    ]
    return "\n".join(lines)
