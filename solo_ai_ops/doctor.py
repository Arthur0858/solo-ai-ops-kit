#!/usr/bin/env python3
"""solo-ai-ops doctor: one-command Poka-Yoke health audit across crontab, prompts, and logs.

Zero external dependencies. Offline only. Never modifies your inputs.
"""

from __future__ import annotations

import datetime as _dt
import shutil
import subprocess as _subprocess

def discover_workspace_inputs(root: str | Path = ".") -> dict:
    """Auto-discover crontab, prompts, and logs under a workspace directory."""
    base_dir = Path(root)
    crontab_path: str | None = None
    for cand in ("crontab.txt", "crontab", "cron/crontab.txt", "ops/crontab.txt"):
        p = base_dir / cand
        if p.is_file():
            crontab_path = str(p)
            break

    prompts_paths: list[str] = []
    for cand in ("prompts", "prompt", "templates"):
        p = base_dir / cand
        if p.is_dir() and any(c.is_file() and c.suffix.lower() in PROMPT_EXTENSIONS for c in p.rglob("*")):
            prompts_paths.append(str(p))

    logs_paths: list[str] = []
    for cand in ("logs", "log"):
        p = base_dir / cand
        if p.is_dir() and any(c.is_file() and c.suffix.lower() in LOG_EXTENSIONS for c in p.rglob("*")):
            logs_paths.append(str(p))

    return {
        "crontab_path": crontab_path,
        "prompts_paths": prompts_paths,
        "logs_paths": logs_paths,
    }


def read_system_crontab() -> str:
    """Read current user's system crontab via 'crontab -l' (offline, read-only).

    Gracefully returns an empty string on platforms without a 'crontab' binary
    (for example Windows or minimal containers) instead of crashing.
    """
    if shutil.which("crontab") is None:
        return ""
    try:
        proc = _subprocess.run(
            ["crontab", "-l"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError:
        return ""
    if proc.returncode != 0:
        err = (proc.stderr or "").strip()
        if "no crontab" in err.lower():
            return ""
        raise RuntimeError(f"Failed to read system crontab: {err or 'exit ' + str(proc.returncode)}")
    return proc.stdout.replace("\r\n", "\n").replace("\r", "\n")

import re
from pathlib import Path
from typing import Iterable

from tools import cron_collision_audit, log_noise_summary, prompt_audit_cli

PROMPT_EXTENSIONS = {".md", ".txt", ".prompt", ".j2", ".yaml", ".yml"}
LOG_EXTENSIONS = {".log", ".txt", ".out"}
GATE_GUARD_RE = re.compile(r"(change_gate|flock|lockfile|solo-ai-ops\s+gate)", re.IGNORECASE)
AI_JOB_HINT_RE = re.compile(
    r"(llm|gpt|claude|gemini|grok|openai|anthropic|agent|prompt|ai|summary|digest|bot|post|publish|sync)",
    re.IGNORECASE,
)


def _expand_files(paths: Iterable[str | Path], allowed_exts: set[str]) -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    for raw in paths:
        p = Path(raw)
        if not p.exists():
            raise FileNotFoundError(f"Path not found: {p}")
        if p.is_file():
            rp = p.resolve()
            if rp not in seen:
                seen.add(rp)
                found.append(p)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and (not allowed_exts or child.suffix.lower() in allowed_exts):
                    rp = child.resolve()
                    if rp not in seen:
                        seen.add(rp)
                        found.append(child)
    return found


def _grade(score: int) -> tuple[str, str]:
    if score >= 90:
        return "A", "Healthy — low idle-burn and noise risk"
    if score >= 75:
        return "B", "Steady — a few targeted Poka-Yoke fixes recommended"
    if score >= 55:
        return "C", "Leaky — schedule collisions or noise are likely burning quota"
    return "D", "High bleed risk — apply stop-bleeding guards before scaling"


def run_doctor(
    *,
    crontab_path: str | Path | None = None,
    crontab_text: str | None = None,
    prompts_paths: list[str | Path] | None = None,
    logs_paths: list[str | Path] | None = None,
    days: int = 7,
    start_date: str | None = None,
    peak_threshold: int = 3,
    min_repeat: int = 2,
    long_line: int = 400,
    top: int = 10,
    cost_per_1k_tokens: float | None = None,
    tokens_per_run: int = 2000,
    idle_ratio: float = 0.5,
) -> dict:
    """Run an integrated offline Poka-Yoke audit across crontab, prompts, and logs."""
    if not crontab_path and crontab_text is None and not prompts_paths and not logs_paths:
        raise ValueError("Provide at least one input: --crontab, --system-crontab, --prompts, --logs, or --auto.")

    if start_date:
        start_dt = _dt.datetime.strptime(start_date, "%Y-%m-%d")
    else:
        today = _dt.date.today()
        start_dt = _dt.datetime(today.year, today.month, today.day)

    deductions: list[dict] = []
    actions: list[dict] = []
    sections: dict[str, dict] = {}
    checked_sections: list[str] = []

    # 1. Crontab audit
    if crontab_path is not None or crontab_text is not None:
        if crontab_text is not None:
            cpath = Path("<system-crontab>")
            raw_cron = crontab_text
        else:
            cpath = Path(crontab_path)  # type: ignore[arg-type]
            if not cpath.is_file():
                raise FileNotFoundError(f"Crontab file not found: {cpath}")
            raw_cron = cpath.read_text(encoding="utf-8", errors="replace")
        jobs, warnings = cron_collision_audit.parse_crontab(raw_cron, strict=False)
        cron_report = cron_collision_audit.audit(
            jobs, start=start_dt, days=days, peak_threshold=peak_threshold, top=top
        )
        ungated_ai_jobs = [
            {"line": j.line_no, "schedule": j.schedule, "command": j.command}
            for j in jobs
            if not GATE_GUARD_RE.search(j.command) and AI_JOB_HINT_RE.search(j.command)
        ]
        ungated_all_jobs = [
            {"line": j.line_no, "schedule": j.schedule, "command": j.command}
            for j in jobs
            if not GATE_GUARD_RE.search(j.command)
        ]
        cron_section = {
            "source": str(cpath),
            "job_count": len(jobs),
            "warnings": warnings,
            "audit": cron_report,
            "ungated_ai_jobs": ungated_ai_jobs,
            "ungated_total": len(ungated_all_jobs),
        }
        sections["cron"] = cron_section
        checked_sections.append("cron")

        # Scoring deductions for cron (capped at 40 pts)
        cron_pts = 0
        coll_mins = cron_report["collision_minutes"]
        max_conc = cron_report["max_jobs_in_one_minute"]
        if coll_mins > 0:
            pen = min(22, 6 + coll_mins // 3 + max(0, max_conc - 2) * 3)
            cron_pts += pen
            deductions.append({
                "category": "cron",
                "points": pen,
                "reason": f"{coll_mins} collision minute(s) detected (up to {max_conc} jobs in the same minute).",
            })
            actions.append({
                "severity": "high" if max_conc >= 3 or coll_mins >= 10 else "medium",
                "category": "cron",
                "title": f"Stagger {coll_mins} colliding cron minute(s) (peak {max_conc} concurrent jobs)",
                "detail": "Move jobs off :00/:30 to prime-offset minutes (e.g. :07, :19, :37) to avoid API rate-limit spikes and CPU contention.",
                "command": f"solo-ai-ops cron {cpath} --days {days}",
            })
        if ungated_ai_jobs:
            pen = min(14, len(ungated_ai_jobs) * 4)
            cron_pts += pen
            deductions.append({
                "category": "cron",
                "points": pen,
                "reason": f"{len(ungated_ai_jobs)} likely AI/automation cron job(s) run without a change_gate or flock guard.",
            })
            sample_cmd = ungated_ai_jobs[0]["command"][:60]
            actions.append({
                "severity": "high" if len(ungated_ai_jobs) >= 2 else "medium",
                "category": "cron",
                "title": f"Wrap {len(ungated_ai_jobs)} ungated AI job(s) with change_gate",
                "detail": f"Example ungated job: `{sample_cmd}`. Skipping unchanged inputs stops idle token burn.",
                "command": "solo-ai-ops gate --state ~/.cache/job.state.json ./inputs/ && ./your-ai-job.sh",
            })
        if warnings:
            pen = min(4, len(warnings) * 2)
            cron_pts += pen
            deductions.append({
                "category": "cron",
                "points": pen,
                "reason": f"{len(warnings)} unparsed or non-standard crontab line(s).",
            })
        cron_section["deduction_points"] = cron_pts

    # 2. Prompts audit
    if prompts_paths:
        pfiles = _expand_files(prompts_paths, PROMPT_EXTENSIONS)
        file_reports = []
        total_tok_low = 0
        total_tok_high = 0
        high_noise_files = 0
        med_noise_files = 0
        total_dup_paras = 0
        total_noise_pts = 0

        for pf in pfiles:
            text = pf.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
            rep = prompt_audit_cli.audit_prompt(text, long_line=long_line)
            est = rep["estimated_tokens"]
            total_tok_low += est["low"]
            total_tok_high += est["high"]
            total_noise_pts += rep["noise_points"]
            dup_p = sum(d["count"] - 1 for d in rep["duplicate_paragraphs"])
            total_dup_paras += dup_p
            if rep["noise_level"] == "high":
                high_noise_files += 1
            elif rep["noise_level"] == "medium":
                med_noise_files += 1
            file_reports.append({
                "path": str(pf),
                "name": pf.name,
                "noise_level": rep["noise_level"],
                "noise_points": rep["noise_points"],
                "estimated_tokens": est,
                "duplicate_paragraphs": len(rep["duplicate_paragraphs"]),
                "duplicate_lines": len(rep["duplicate_lines"]),
                "duplicate_ratio": rep["duplicate_paragraph_ratio"],
                "suggestions": rep["suggestions"],
            })

        file_reports.sort(key=lambda r: (-r["noise_points"], -r["estimated_tokens"]["high"], r["path"]))
        prompt_section = {
            "file_count": len(file_reports),
            "total_estimated_tokens": {"low": total_tok_low, "high": total_tok_high},
            "high_noise_files": high_noise_files,
            "medium_noise_files": med_noise_files,
            "total_duplicate_paragraphs": total_dup_paras,
            "total_noise_points": total_noise_pts,
            "files": file_reports,
        }
        sections["prompts"] = prompt_section
        checked_sections.append("prompts")

        # Scoring deductions for prompts (capped at 35 pts)
        prompt_pts = 0
        if high_noise_files > 0:
            pen = min(20, high_noise_files * 8)
            prompt_pts += pen
            deductions.append({
                "category": "prompt",
                "points": pen,
                "reason": f"{high_noise_files} prompt file(s) flagged as high noise.",
            })
            worst_p = file_reports[0]
            actions.append({
                "severity": "high",
                "category": "prompt",
                "title": f"Trim high-noise prompt(s), starting with {worst_p['name']} ({worst_p['noise_points']} noise pts)",
                "detail": " ".join(worst_p["suggestions"][:2]) or "Remove duplicate rules and decorative formatting before sending to LLMs.",
                "command": f"solo-ai-ops prompt {worst_p['path']}",
            })
        elif med_noise_files > 0:
            pen = min(10, med_noise_files * 4)
            prompt_pts += pen
            deductions.append({
                "category": "prompt",
                "points": pen,
                "reason": f"{med_noise_files} prompt file(s) flagged as medium noise.",
            })
            worst_p = file_reports[0]
            actions.append({
                "severity": "low",
                "category": "prompt",
                "title": f"Clean up medium-noise prompt {worst_p['name']}",
                "detail": " ".join(worst_p["suggestions"][:2]) or "Minor formatting cleanup recommended.",
                "command": f"solo-ai-ops prompt {worst_p['path']}",
            })
        if total_dup_paras > 0:
            pen = min(15, total_dup_paras * 5)
            prompt_pts += pen
            deductions.append({
                "category": "prompt",
                "points": pen,
                "reason": f"{total_dup_paras} repeated prompt paragraph(s) across scanned files.",
            })
        prompt_section["deduction_points"] = prompt_pts

    # 3. Logs audit
    if logs_paths:
        lfiles = _expand_files(logs_paths, LOG_EXTENSIONS)
        all_lines: list[str] = []
        for lf in lfiles:
            with lf.open("r", encoding="utf-8", errors="replace") as fh:
                all_lines.extend(fh.readlines())
        log_report = log_noise_summary.summarize(all_lines, top=top, min_repeat=min_repeat)
        log_section = {
            "file_count": len(lfiles),
            "files": [str(lf) for lf in lfiles],
            "summary": log_report,
        }
        sections["logs"] = log_section
        checked_sections.append("logs")

        # Scoring deductions for logs (capped at 25 pts)
        log_pts = 0
        rep_ratio = log_report["repetition_ratio"]
        rep_warns = log_report["repeated_warnings"]
        if rep_ratio >= 0.7:
            pen = 15
            log_pts += pen
            deductions.append({
                "category": "log",
                "points": pen,
                "reason": f"Log repetition ratio is {rep_ratio * 100:.1f}% (>= 70%), indicating noisy loops or chatty heartbeats.",
            })
            target = lfiles[0] if lfiles else "logs/"
            actions.append({
                "severity": "high",
                "category": "log",
                "title": f"Rate-limit repetitive log spam ({rep_ratio * 100:.1f}% repeated lines)",
                "detail": "Collapse heartbeat messages or deduplicate identical retry lines so real incidents stay visible.",
                "command": f"solo-ai-ops logs {target} --top 10",
            })
        elif rep_ratio >= 0.4:
            pen = 8
            log_pts += pen
            deductions.append({
                "category": "log",
                "points": pen,
                "reason": f"Log repetition ratio is {rep_ratio * 100:.1f}% (40%–70%).",
            })
            target = lfiles[0] if lfiles else "logs/"
            actions.append({
                "severity": "medium",
                "category": "log",
                "title": f"Trim moderate log noise ({rep_ratio * 100:.1f}% repeated lines)",
                "detail": "Review the top repeated templates and reduce routine log verbosity.",
                "command": f"solo-ai-ops logs {target} --top 10",
            })
        if rep_warns:
            top_warn = rep_warns[0]
            pen = min(10, 4 + len(rep_warns) * 2)
            log_pts += pen
            deductions.append({
                "category": "log",
                "points": pen,
                "reason": f"{len(rep_warns)} repeated warning/error template(s); top pattern fired {top_warn['count']}x.",
            })
            actions.append({
                "severity": "high" if top_warn["count"] >= 5 else "medium",
                "category": "log",
                "title": f"Stop repeated warning/error burst ({top_warn['count']}x occurrences)",
                "detail": f"Top template: {top_warn['pattern'][:120]}",
                "command": f"solo-ai-ops logs {lfiles[0]} --top 5" if lfiles else "solo-ai-ops logs <logfile>",
            })
        log_section["deduction_points"] = log_pts

    total_deducted = sum(d["points"] for d in deductions)
    score = max(0, min(100, 100 - total_deducted))
    grade, verdict = _grade(score)

    severity_rank = {"high": 0, "medium": 1, "low": 2}
    actions.sort(key=lambda a: (severity_rank.get(a["severity"], 9), a["category"], a["title"]))

    cost_estimate = None
    if cost_per_1k_tokens is not None and cost_per_1k_tokens >= 0 and "cron" in sections:
        ungated_cnt = len(sections["cron"]["ungated_ai_jobs"])
        total_starts = sections["cron"]["audit"]["total_job_starts"]
        total_jobs = max(1, sections["cron"]["job_count"])
        est_ungated_runs_30d = round((total_starts / max(1, days)) * 30 * (ungated_cnt / total_jobs))
        est_idle_runs_30d = round(est_ungated_runs_30d * max(0.0, min(1.0, idle_ratio)))
        est_monthly_waste_usd = round((est_idle_runs_30d * max(0, tokens_per_run) / 1000.0) * cost_per_1k_tokens, 2)
        cost_estimate = {
            "mode": "user_parameterized_formula",
            "disclaimer": "Formula estimate based on your supplied rate and assumed idle ratio; not a guaranteed savings figure.",
            "cost_per_1k_tokens_usd": cost_per_1k_tokens,
            "tokens_per_run": tokens_per_run,
            "assumed_idle_ratio": idle_ratio,
            "est_ungated_runs_30d": est_ungated_runs_30d,
            "est_idle_runs_30d": est_idle_runs_30d,
            "est_monthly_idle_burn_usd": est_monthly_waste_usd,
        }

    return {
        "tool": "solo-ai-ops-doctor",
        "version": "1.7.0",
        "cost_estimate": cost_estimate,
        "generated_at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "checked_sections": checked_sections,
        "health_score": score,
        "grade": grade,
        "verdict": verdict,
        "total_deductions": total_deducted,
        "deductions": deductions,
        "actions": actions,
        "sections": sections,
    }


def _score_bar(score: int, width: int = 24) -> str:
    filled = round((score / 100) * width)
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def render_doctor_text(report: dict) -> str:
    lines = [
        "=== Solo AI Ops Doctor (Poka-Yoke Health Audit) ===",
        f"Score : {report['health_score']}/100  Grade {report['grade']}  {_score_bar(report['health_score'])}",
        f"Status: {report['verdict']}",
        f"Scope : {', '.join(report['checked_sections'])}",
        "",
    ]

    if report.get("repo_scan"):
        rs = report["repo_scan"]
        lines.append(
            f"[REPO]   scanned={rs['files_scanned']} files (skipped {rs['dirs_skipped']} dirs) "
            f"| workflows={rs['workflows_found']} (crons={rs['workflow_crons_found']}, high_freq={len(rs['high_freq_workflow_crons'])}) "
            f"| crontabs={rs['crontab_files_found']} | prompts={rs['prompt_files_found']}"
        )
    sec = report["sections"]
    if "cron" in sec:
        c = sec["cron"]
        a = c["audit"]
        lines.append(
            f"[CRON]   jobs={c['job_count']} | starts={a['total_job_starts']} ({a['window']['days']}d) "
            f"| collision_mins={a['collision_minutes']} (max {a['max_jobs_in_one_minute']}/min) "
            f"| ungated_ai={len(c['ungated_ai_jobs'])}"
        )
    if "prompts" in sec:
        p = sec["prompts"]
        tok = p["total_estimated_tokens"]
        lines.append(
            f"[PROMPT] files={p['file_count']} | est_tokens={tok['low']}-{tok['high']} "
            f"| high_noise={p['high_noise_files']} | dup_paragraphs={p['total_duplicate_paragraphs']}"
        )
    if "logs" in sec:
        lg = sec["logs"]
        s = lg["summary"]
        lines.append(
            f"[LOGS]   files={lg['file_count']} | content_lines={s['content_lines']} "
            f"| repetition={s['repetition_ratio'] * 100:.1f}% | repeated_warnings={len(s['repeated_warnings'])}"
        )

    if report.get("cost_estimate"):
        ce = report["cost_estimate"]
        lines.append(
            f"[ESTIMATED IDLE BURN] ~${ce['est_monthly_idle_burn_usd']:.2f}/mo "
            f"(formula: {ce['est_idle_runs_30d']} est. idle runs/30d x {ce['tokens_per_run']} tok x ${ce['cost_per_1k_tokens_usd']}/1K)"
        )

    if report["deductions"]:
        lines.append("")
        lines.append("Score deductions:")
        for d in report["deductions"]:
            lines.append(f"  -{d['points']:>2} pts [{d['category']:<6}] {d['reason']}")

    if report["actions"]:
        lines.append("")
        lines.append("Stop-bleeding actions (priority order):")
        for idx, act in enumerate(report["actions"], 1):
            lines.append(f"  {idx}. [{act['severity'].upper():<6}][{act['category']}] {act['title']}")
            lines.append(f"     -> {act['detail']}")
            lines.append(f"     $ {act['command']}")
    else:
        lines.append("")
        lines.append("No stop-bleeding issues detected. All checked guards look clean.")

    return "\n".join(lines)
