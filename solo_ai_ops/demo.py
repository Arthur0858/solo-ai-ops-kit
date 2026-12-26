#!/usr/bin/env python3
"""5-second zero-setup demo workspace runner for Solo AI Ops Kit."""

from __future__ import annotations

import tempfile
from pathlib import Path

from solo_ai_ops.doctor import run_doctor

FALLBACK_CRONTAB = """# Sample solo AI builder crontab
0 9 * * * /usr/local/bin/python3 /srv/bots/daily_ai_digest.py
0 9 * * * /usr/local/bin/python3 /srv/bots/social_auto_post.py
0 9 * * * /usr/local/bin/python3 /srv/bots/competitor_llm_scan.py
*/15 * * * * /usr/local/bin/python3 /srv/bots/inbox_ai_triage.py
30 * * * * solo-ai-ops gate --state /tmp/rss.json /srv/data/rss.xml && /srv/bots/rss_summary.py
"""

FALLBACK_PROMPT = """You are a concise technical editor for a solo founder's daily AI digest.

Always cite the exact source URL and never invent statistics.

========================================

Rules:
- Keep every summary under 120 words!!!
- Prefer concrete numbers over vague adjectives.

Always cite the exact source URL and never invent statistics.


Output format:
- 3 bullet takeaways   
- 1 practical next step   
"""

FALLBACK_LOG = """2026-12-26T09:00:01Z INFO job=daily_ai_digest status=started run_id=401
2026-12-26T09:00:02Z WARN provider=openai status=429 retry_after_sec=12 req_id=9811
2026-12-26T09:00:03Z WARN provider=openai status=429 retry_after_sec=15 req_id=9812
2026-12-26T09:00:04Z WARN provider=openai status=429 retry_after_sec=18 req_id=9813
2026-12-26T09:00:05Z WARN provider=openai status=429 retry_after_sec=20 req_id=9814
2026-12-26T09:00:06Z WARN provider=openai status=429 retry_after_sec=22 req_id=9815
2026-12-26T09:01:00Z INFO heartbeat worker=solo-1 queue=0 idle=true
2026-12-26T09:02:00Z INFO heartbeat worker=solo-1 queue=0 idle=true
2026-12-26T09:03:00Z INFO heartbeat worker=solo-1 queue=0 idle=true
2026-12-26T09:04:00Z INFO heartbeat worker=solo-1 queue=0 idle=true
2026-12-26T09:05:00Z INFO heartbeat worker=solo-1 queue=0 idle=true
2026-12-26T09:06:00Z INFO heartbeat worker=solo-1 queue=0 idle=true
2026-12-26T09:07:00Z INFO heartbeat worker=solo-1 queue=0 idle=true
"""


def find_sample_workspace() -> Path | None:
    """Locate bundled examples/sample-workspace when running from a repo checkout."""
    repo_root = Path(__file__).resolve().parent.parent
    candidate = repo_root / "examples" / "sample-workspace"
    if candidate.is_dir() and (candidate / "crontab.txt").is_file():
        try:
            return candidate.relative_to(Path.cwd())
        except ValueError:
            return candidate
    return None


def run_demo(*, days: int = 7, start_date: str = "2026-12-26") -> dict:
    """Run solo-ai-ops doctor on the bundled (or fallback) sample workspace."""
    ws = find_sample_workspace()
    if ws is not None:
        return run_doctor(
            crontab_path=ws / "crontab.txt",
            prompts_paths=[ws / "prompts"],
            logs_paths=[ws / "logs"],
            days=days,
            start_date=start_date,
        )

    with tempfile.TemporaryDirectory(prefix="solo-ai-ops-demo-") as tmp:
        root = Path(tmp)
        (root / "prompts").mkdir()
        (root / "logs").mkdir()
        (root / "crontab.txt").write_text(FALLBACK_CRONTAB, encoding="utf-8")
        (root / "prompts" / "daily-digest.md").write_text(FALLBACK_PROMPT, encoding="utf-8")
        (root / "logs" / "agent-worker.log").write_text(FALLBACK_LOG, encoding="utf-8")
        return run_doctor(
            crontab_path=root / "crontab.txt",
            prompts_paths=[root / "prompts"],
            logs_paths=[root / "logs"],
            days=days,
            start_date=start_date,
        )
