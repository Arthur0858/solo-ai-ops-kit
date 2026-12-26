#!/usr/bin/env python3
"""Recursive repository auto-scanner for `solo-ai-ops doctor --repo <dir>`.

Zero external dependencies. Offline only. Never modifies your repository files.
"""

from __future__ import annotations

import datetime as _dt
import os
import re
from pathlib import Path

from solo_ai_ops import __version__
from solo_ai_ops.doctor import _grade, run_doctor

SKIP_DIRS = frozenset({
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
})

WORKFLOW_CRON_RE = re.compile(
    r"^\s*-?\s*cron\s*:\s*['\"]?([^'\"#\r\n]+?)['\"]?\s*(?:#.*)?$",
    re.IGNORECASE,
)

PROMPT_SUFFIXES = frozenset({".md", ".txt", ".prompt", ".j2"})


def _is_high_freq_cron(expr: str) -> tuple[bool, int | None]:
    """Return (is_high_freq, interval_minutes) for standard 5-field cron expressions."""
    parts = expr.strip().split()
    if len(parts) != 5:
        return False, None
    minute = parts[0]
    if minute == "*":
        return True, 1
    m = re.fullmatch(r"\*/(\d+)", minute)
    if m:
        step = int(m.group(1))
        if 1 <= step <= 15:
            return True, step
        return False, step
    if "," in minute:
        vals = [v for v in minute.split(",") if v.isdigit()]
        if len(vals) >= 4:
            return True, max(1, 60 // len(vals))
    return False, None


def _extract_workflow_crons(wf_path: Path, rel_path: str) -> list[dict]:
    items: list[dict] = []
    text = wf_path.read_text(encoding="utf-8", errors="replace")
    for idx, line in enumerate(text.splitlines(), 1):
        m = WORKFLOW_CRON_RE.match(line)
        if not m:
            continue
        expr = m.group(1).strip()
        if len(expr.split()) != 5:
            continue
        is_hf, interval = _is_high_freq_cron(expr)
        items.append({
            "file": rel_path,
            "line": idx,
            "schedule": expr,
            "high_frequency": is_hf,
            "interval_minutes": interval,
        })
    return items


def discover_repo_targets(repo_dir: str | Path) -> dict:
    """Recursively discover GitHub workflows, crontab files, and prompt files in a repository."""
    root = Path(repo_dir).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Repository directory not found: {repo_dir}")

    files_scanned = 0
    dirs_skipped = 0
    workflow_files: list[str] = []
    workflow_crons: list[dict] = []
    crontab_files: list[str] = []
    prompt_files: list[str] = []

    for dirpath, dirnames, filenames in os.walk(root):
        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            if d in SKIP_DIRS:
                dirs_skipped += 1
            else:
                kept_dirs.append(d)
        dirnames[:] = kept_dirs

        cur = Path(dirpath)
        rel_dir_parts = cur.relative_to(root).parts
        in_workflows = (
            len(rel_dir_parts) >= 2
            and rel_dir_parts[0] == ".github"
            and rel_dir_parts[1] == "workflows"
        )
        in_prompts_dir = any(part.lower() == "prompts" for part in rel_dir_parts)

        for fn in sorted(filenames):
            fpath = cur / fn
            if not fpath.is_file():
                continue
            files_scanned += 1
            rel_posix = fpath.relative_to(root).as_posix()
            low_fn = fn.lower()
            suffix = fpath.suffix.lower()

            if in_workflows and suffix in (".yml", ".yaml"):
                workflow_files.append(rel_posix)
                workflow_crons.extend(_extract_workflow_crons(fpath, rel_posix))
                continue

            if low_fn.startswith("crontab") or low_fn.endswith(".cron"):
                crontab_files.append(str(fpath))
                continue

            if in_prompts_dir and suffix in PROMPT_SUFFIXES:
                prompt_files.append(str(fpath))
                continue

            if "prompt" in low_fn and suffix in (".md", ".txt"):
                prompt_files.append(str(fpath))

    return {
        "root": str(root),
        "files_scanned": files_scanned,
        "dirs_skipped": dirs_skipped,
        "workflow_files": workflow_files,
        "workflow_crons": workflow_crons,
        "crontab_files": crontab_files,
        "prompt_files": prompt_files,
    }


def run_repo_doctor(
    repo_dir: str | Path,
    *,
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
    """Scan an entire repository and return a standard doctor report with repo_scan + top_recommendations."""
    found = discover_repo_targets(repo_dir)
    root = Path(found["root"])

    cron_lines: list[str] = []
    for cf in found["crontab_files"]:
        raw = Path(cf).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        cron_lines.append(f"# source: {Path(cf).relative_to(root).as_posix()}")
        cron_lines.extend(raw.splitlines())

    for wc in found["workflow_crons"]:
        cron_lines.append(f"{wc['schedule']} github-workflow:{wc['file']}#L{wc['line']}")

    combined_cron_text = "\n".join(cron_lines) if cron_lines else None
    prompts_paths = found["prompt_files"] or None

    if combined_cron_text is not None or prompts_paths is not None:
        report = run_doctor(
            crontab_text=combined_cron_text,
            prompts_paths=prompts_paths,
            days=days,
            start_date=start_date,
            peak_threshold=peak_threshold,
            min_repeat=min_repeat,
            long_line=long_line,
            top=top,
            cost_per_1k_tokens=cost_per_1k_tokens,
            tokens_per_run=tokens_per_run,
            idle_ratio=idle_ratio,
        )
    else:
        report = {
            "tool": "solo-ai-ops-doctor",
            "version": __version__,
            "cost_estimate": None,
            "generated_at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "checked_sections": ["repo"],
            "health_score": 100,
            "grade": "A",
            "verdict": "Clean — no scheduled cron or prompt noise detected in repository.",
            "total_deductions": 0,
            "deductions": [],
            "actions": [],
            "sections": {},
        }

    # Add workflow high-frequency cron risks
    high_freq_wfs = [wc for wc in found["workflow_crons"] if wc["high_frequency"]]
    if high_freq_wfs:
        for wc in high_freq_wfs:
            interval = wc["interval_minutes"] or 15
            sev = "high" if interval <= 5 else "medium"
            pen = 8 if interval <= 5 else 4
            report["deductions"].append({
                "category": "cron",
                "points": pen,
                "reason": (
                    f"High-frequency GitHub Actions cron '{wc['schedule']}' "
                    f"(every ~{interval}m) in {wc['file']}:{wc['line']}."
                ),
            })
            report["actions"].append({
                "severity": sev,
                "category": "cron",
                "title": f"Slow down or gate high-frequency workflow cron in {wc['file']} ({wc['schedule']})",
                "detail": (
                    f"Line {wc['line']} triggers every ~{interval} min. Add a zero-quota local change gate "
                    "or widen the schedule to prevent idle API/runner burn."
                ),
                "command": f"solo-ai-ops doctor --repo {repo_dir}",
            })

        total_ded = sum(d["points"] for d in report["deductions"])
        score = max(0, min(100, 100 - total_ded))
        grade, verdict = _grade(score)
        report["total_deductions"] = total_ded
        report["health_score"] = score
        report["grade"] = grade
        report["verdict"] = verdict

        severity_rank = {"high": 0, "medium": 1, "low": 2}
        report["actions"].sort(key=lambda a: (severity_rank.get(a["severity"], 9), a["category"], a["title"]))

    report["version"] = __version__
    report["repo_scan"] = {
        "root": str(root),
        "files_scanned": found["files_scanned"],
        "dirs_skipped": found["dirs_skipped"],
        "workflows_found": len(found["workflow_files"]),
        "workflow_crons_found": len(found["workflow_crons"]),
        "high_freq_workflow_crons": high_freq_wfs,
        "crontab_files_found": len(found["crontab_files"]),
        "prompt_files_found": len(found["prompt_files"]),
        "discovered": {
            "workflows": found["workflow_files"],
            "crontabs": [Path(p).relative_to(root).as_posix() for p in found["crontab_files"]],
            "prompts": [Path(p).relative_to(root).as_posix() for p in found["prompt_files"]],
        },
    }
    report["top_recommendations"] = report["actions"][:3]
    return report
