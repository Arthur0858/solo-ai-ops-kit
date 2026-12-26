#!/usr/bin/env python3
"""SARIF 2.1.0 renderer for solo-ai-ops doctor reports.

Zero external dependencies. Compatible with GitHub Code Scanning
(github/codeql-action/upload-sarif) across Linux, macOS, and Windows.
"""

from __future__ import annotations

import json
import re
from typing import Any

from solo_ai_ops import __version__

SARIF_SCHEMA_URL = "https://json.schemastore.org/sarif-2.1.0.json"
SARIF_VERSION = "2.1.0"
TOOL_INFO_URI = "https://github.com/Arthur0858/solo-ai-ops-kit"

SEVERITY_TO_SARIF_LEVEL = {
    "high": "error",
    "medium": "warning",
    "low": "note",
}

CATEGORY_RULE_PREFIX = {
    "cron": "SAO-CRON",
    "prompt": "SAO-PROMPT",
    "log": "SAO-LOG",
}


def normalize_sarif_uri(raw_path: str | None, fallback: str = "workspace") -> str:
    """Convert any Linux/macOS/Windows file path into a POSIX forward-slash SARIF artifact URI."""
    if not raw_path or not isinstance(raw_path, str):
        return fallback
    p = raw_path.strip().replace("\\", "/")
    # Strip Windows drive letter like C:/ or D:/
    p = re.sub(r"^[A-Za-z]:/", "", p)
    # Strip leading slashes to produce a clean relative URI for GitHub Code Scanning
    p = p.lstrip("/")
    # Collapse duplicate slashes
    p = re.sub(r"/{2,}", "/", p)
    return p or fallback


def _rule_id_for_action(category: str, title: str) -> str:
    prefix = CATEGORY_RULE_PREFIX.get(category, "SAO-OPS")
    low = title.lower()
    if category == "cron":
        if "collision" in low or "collide" in low or "stagger" in low:
            return f"{prefix}-001"
        if "ungated" in low or "gate" in low:
            return f"{prefix}-002"
        if "peak" in low or "burst" in low:
            return f"{prefix}-003"
        return f"{prefix}-099"
    if category == "prompt":
        if "noise" in low or "bloat" in low or "trim" in low or "slim" in low:
            return f"{prefix}-001"
        if "duplicate" in low or "long" in low:
            return f"{prefix}-002"
        return f"{prefix}-099"
    if category == "log":
        if "warning" in low or "error" in low:
            return f"{prefix}-002"
        if "noise" in low or "repeat" in low or "trim" in low:
            return f"{prefix}-001"
        return f"{prefix}-099"
    return f"{prefix}-099"


def _infer_artifact_uri(action: dict[str, Any], report: dict[str, Any]) -> str:
    category = str(action.get("category", ""))
    sections = report.get("sections", {}) if isinstance(report.get("sections"), dict) else {}
    if category == "cron":
        src = sections.get("cron", {}).get("source")
        if src and src != "system-crontab":
            return normalize_sarif_uri(src, "crontab.txt")
        return "crontab.txt"
    if category == "prompt":
        files = sections.get("prompt", {}).get("files") or []
        if files and isinstance(files[0], dict) and files[0].get("path"):
            return normalize_sarif_uri(files[0]["path"], "prompts/")
        return "prompts/"
    if category == "log":
        files = sections.get("log", {}).get("files") or []
        if files and isinstance(files[0], str):
            return normalize_sarif_uri(files[0], "logs/")
        if files and isinstance(files[0], dict) and files[0].get("path"):
            return normalize_sarif_uri(files[0]["path"], "logs/")
        return "logs/"
    return "workspace"


def render_doctor_sarif(report: dict[str, Any], *, tool_version: str = __version__) -> dict[str, Any]:
    """Convert a run_doctor() report dictionary into a SARIF 2.1.0 dictionary."""
    actions = report.get("actions") or []
    rules_by_id: dict[str, dict[str, Any]] = {}
    results: list[dict[str, Any]] = []

    for act in actions:
        category = str(act.get("category", "ops"))
        severity = str(act.get("severity", "medium")).lower()
        level = SEVERITY_TO_SARIF_LEVEL.get(severity, "warning")
        title = str(act.get("title", "Solo AI Ops finding"))
        detail = str(act.get("detail", "")).strip()
        command = str(act.get("command", "")).strip()
        rule_id = _rule_id_for_action(category, title)

        if rule_id not in rules_by_id:
            rules_by_id[rule_id] = {
                "id": rule_id,
                "name": rule_id.replace("-", ""),
                "shortDescription": {"text": title},
                "fullDescription": {"text": detail or title},
                "defaultConfiguration": {"level": level},
                "properties": {
                    "tags": ["solo-ai-ops", category, "poka-yoke"],
                },
            }

        msg_parts = [title]
        if detail:
            msg_parts.append(detail)
        if command:
            msg_parts.append(f"Suggested fix: {command}")

        artifact_uri = _infer_artifact_uri(act, report)
        results.append({
            "ruleId": rule_id,
            "level": level,
            "message": {"text": " — ".join(msg_parts)},
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {"uri": artifact_uri},
                        "region": {"startLine": 1},
                    }
                }
            ],
        })

    return {
        "$schema": SARIF_SCHEMA_URL,
        "version": SARIF_VERSION,
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "solo-ai-ops",
                        "informationUri": TOOL_INFO_URI,
                        "version": tool_version,
                        "rules": list(rules_by_id.values()),
                    }
                },
                "results": results,
                "properties": {
                    "healthScore": report.get("health_score"),
                    "grade": report.get("grade"),
                    "verdict": report.get("verdict"),
                },
            }
        ],
    }


def render_doctor_sarif_json(report: dict[str, Any], *, tool_version: str = __version__) -> str:
    """Serialize a doctor report as pretty-printed SARIF 2.1.0 JSON."""
    return json.dumps(render_doctor_sarif(report, tool_version=tool_version), ensure_ascii=False, indent=2) + "\n"
