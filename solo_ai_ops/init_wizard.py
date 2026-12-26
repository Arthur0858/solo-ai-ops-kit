#!/usr/bin/env python3
"""Zero-handwriting ecosystem initializer for solo-ai-ops (GitHub Actions & pre-commit)."""

from __future__ import annotations

from pathlib import Path


def render_github_workflow(fail_under: int = 70) -> str:
    return f"""name: Solo AI Ops Poka-Yoke Audit

on:
  push:
    branches: [main]
  pull_request:

permissions:
  contents: read

jobs:
  poka-yoke-audit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: Arthur0858/solo-ai-ops-kit@v1.6.0
        with:
          root: "."
          fail-under: "{fail_under}"
          write-summary: "true"
"""


def render_pre_commit_config() -> str:
    return """repos:
  - repo: https://github.com/Arthur0858/solo-ai-ops-kit
    rev: v1.6.0
    hooks:
      - id: solo-ai-ops-prompt-audit
      - id: solo-ai-ops-cron-audit
"""


def run_init(
    out_dir: str | Path = ".",
    *,
    include_workflow: bool = True,
    include_pre_commit: bool = False,
    write: bool = False,
    force: bool = False,
    fail_under: int = 70,
) -> dict:
    """Generate workflow / pre-commit config files safely (dry-run by default)."""
    root = Path(out_dir)
    planned: list[tuple[Path, str]] = []
    if include_workflow:
        planned.append((root / ".github" / "workflows" / "solo-ai-ops.yml", render_github_workflow(fail_under=fail_under)))
    if include_pre_commit:
        planned.append((root / ".pre-commit-config.yaml", render_pre_commit_config()))

    results = []
    for path, content in planned:
        existed = path.exists()
        if not write:
            results.append({
                "path": str(path),
                "action": "dry-run",
                "existed": existed,
                "content": content,
            })
            continue
        if existed and not force:
            results.append({
                "path": str(path),
                "action": "skipped-exists",
                "existed": True,
            })
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        results.append({
            "path": str(path),
            "action": "overwritten" if existed else "written",
            "existed": existed,
        })

    return {
        "tool": "solo-ai-ops-init",
        "mode": "write" if write else "dry-run",
        "force": force,
        "files": results,
    }
