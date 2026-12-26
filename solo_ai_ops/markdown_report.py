#!/usr/bin/env python3
"""GitHub-flavored Markdown summary renderer for solo-ai-ops doctor."""

from __future__ import annotations

import re


def _md_cell(val: object) -> str:
    text = str(val).replace("\r", " ").replace("\n", " ").replace("|", "\\|")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def render_doctor_markdown(report: dict, title: str = "Solo AI Ops Doctor — Poka-Yoke Health Report") -> str:
    """Render a compact Markdown card for $GITHUB_STEP_SUMMARY or PR comments."""
    score = report.get("health_score", 0)
    grade = str(report.get("grade", "?")).upper()
    verdict = _md_cell(report.get("verdict", ""))
    scope = ", ".join(report.get("checked_sections", [])) or "none"

    emoji = {"A": "🟢", "B": "🟡", "C": "🟠", "D": "🔴"}.get(grade, "⚪")
    lines = [
        f"## {emoji} {_md_cell(title)}",
        "",
        f"- **Health Score**: `{score}/100` (**Grade {grade}**) — {verdict}",
        f"- **Checked Scope**: `{_md_cell(scope)}`",
    ]

    ce = report.get("cost_estimate")
    if ce:
        lines.append(
            f"- **Estimated Idle Burn (Formula)**: `~${ce['est_monthly_idle_burn_usd']:.2f}/mo` "
            f"({ce['est_idle_runs_30d']} est. idle runs/30d x {ce['tokens_per_run']} tok x ${ce['cost_per_1k_tokens_usd']}/1K)"
        )

    sec = report.get("sections", {})
    lines.extend([
        "",
        "| Module | Key Metrics | Deductions |",
        "| :--- | :--- | ---: |",
    ])
    if "cron" in sec:
        c = sec["cron"]
        a = c["audit"]
        lines.append(
            f"| **Cron** | jobs={c['job_count']}, starts={a['total_job_starts']} ({a['window']['days']}d), "
            f"collisions={a['collision_minutes']} min, ungated_ai={len(c['ungated_ai_jobs'])} | -{c.get('deduction_points', 0)} pts |"
        )
    if "prompts" in sec:
        p = sec["prompts"]
        tok = p["total_estimated_tokens"]
        lines.append(
            f"| **Prompts** | files={p['file_count']}, est_tokens={tok['low']}-{tok['high']}, "
            f"high_noise={p['high_noise_files']}, dup_paragraphs={p['total_duplicate_paragraphs']} | -{p.get('deduction_points', 0)} pts |"
        )
    if "logs" in sec:
        lg = sec["logs"]
        s = lg["summary"]
        lines.append(
            f"| **Logs** | files={lg['file_count']}, lines={s['content_lines']}, "
            f"repetition={s['repetition_ratio'] * 100:.1f}%, rep_warnings={len(s['repeated_warnings'])} | -{lg.get('deduction_points', 0)} pts |"
        )

    actions = report.get("actions", [])
    lines.append("")
    if actions:
        lines.append("### Top Stop-Bleeding Actions")
        lines.append("")
        for idx, act in enumerate(actions[:5], 1):
            sev = str(act.get("severity", "low")).upper()
            cat = _md_cell(act.get("category", ""))
            atitle = _md_cell(act.get("title", ""))
            cmd = str(act.get("command", "")).replace("`", "'")
            lines.append(f"{idx}. **[{sev}][{cat}]** {atitle} — `{cmd}`")
    else:
        lines.append("### Status")
        lines.append("")
        lines.append("No stop-bleeding issues detected. All checked Poka-Yoke guards look clean.")

    lines.extend([
        "",
        "<sub>Generated offline by <a href=\"https://github.com/Arthur0858/solo-ai-ops-kit\">solo-ai-ops-kit</a> (zero external dependencies).</sub>",
        "",
    ])
    return "\n".join(lines)
