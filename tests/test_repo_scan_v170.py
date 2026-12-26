#!/usr/bin/env python3
"""Unit tests for v1.7.0 repository auto-scanner (solo-ai-ops doctor --repo)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from solo_ai_ops.repo_scan import discover_repo_targets, run_repo_doctor


class TestRepoScanV170(unittest.TestCase):
    def _build_sample_repo(self, root: Path) -> None:
        # Ignored directories that MUST be skipped
        for skip in (".git", "node_modules", ".venv", "__pycache__", "dist", "build"):
            d = root / skip
            d.mkdir(parents=True, exist_ok=True)
            (d / "crontab.txt").write_text("* * * * * echo should-be-ignored\n", encoding="utf-8")
            (d / "my_prompt.md").write_text("please kindly summarize " * 30, encoding="utf-8")

        # GitHub Actions workflow with high-frequency cron
        wf = root / ".github" / "workflows"
        wf.mkdir(parents=True, exist_ok=True)
        (wf / "poll.yml").write_text(
            "name: Poll\non:\n  schedule:\n    - cron: '*/5 * * * *'\n    - cron: '0 9 * * *'\njobs: {}\n",
            encoding="utf-8",
        )

        # Nested crontab file
        ops = root / "ops"
        ops.mkdir(parents=True, exist_ok=True)
        (ops / "jobs.cron").write_text(
            "0 9 * * * python run_ai_summary.py\n0 9 * * * python call_llm_digest.py\n",
            encoding="utf-8",
        )

        # Prompts directory & standalone *prompt*.txt
        pr = root / "prompts" / "daily"
        pr.mkdir(parents=True, exist_ok=True)
        (pr / "digest.md").write_text(
            "Hi! Could you please kindly summarize this in detail, as detailed as possible, thanks!\n"
            "List 3 key points.\nList 3 key points.\n",
            encoding="utf-8",
        )
        (root / "agent_prompt.txt").write_text(
            "Please kindly review this carefully.\nPlease kindly review this carefully.\n",
            encoding="utf-8",
        )

    def test_discover_skips_noise_dirs_and_finds_targets(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._build_sample_repo(root)
            found = discover_repo_targets(root)
            self.assertEqual(found["dirs_skipped"], 6)
            self.assertEqual(found["workflow_files"], [".github/workflows/poll.yml"])
            self.assertEqual(len(found["workflow_crons"]), 2)
            self.assertEqual(sum(1 for w in found["workflow_crons"] if w["high_frequency"]), 1)
            self.assertEqual(len(found["crontab_files"]), 1)
            self.assertEqual(len(found["prompt_files"]), 2)

    def test_run_repo_doctor_scores_and_top3_recommendations(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._build_sample_repo(root)
            report = run_repo_doctor(root)
            self.assertEqual(report["version"], "1.7.0")
            self.assertLess(report["health_score"], 100)
            self.assertIn("repo_scan", report)
            self.assertEqual(report["repo_scan"]["workflows_found"], 1)
            self.assertEqual(report["repo_scan"]["crontab_files_found"], 1)
            self.assertEqual(report["repo_scan"]["prompt_files_found"], 2)
            self.assertGreaterEqual(len(report["top_recommendations"]), 1)
            self.assertLessEqual(len(report["top_recommendations"]), 3)

    def test_empty_repo_returns_clean_100(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            report = run_repo_doctor(td)
            self.assertEqual(report["health_score"], 100)
            self.assertEqual(report["grade"], "A")
            self.assertEqual(report["top_recommendations"], [])

    def test_cli_repo_supports_json_markdown_html_sarif(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "sample"
            root.mkdir()
            self._build_sample_repo(root)
            html_out = Path(td) / "report.html"
            sarif_out = Path(td) / "report.sarif"

            res_json = subprocess.run(
                [
                    sys.executable, "-m", "solo_ai_ops", "doctor",
                    "--repo", str(root),
                    "--json",
                    "--html", str(html_out),
                    "--sarif", str(sarif_out),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            data = json.loads(res_json.stdout)
            self.assertIn("repo_scan", data)
            self.assertTrue(html_out.is_file() and html_out.stat().st_size > 500)
            sarif = json.loads(sarif_out.read_text(encoding="utf-8"))
            self.assertEqual(sarif["version"], "2.1.0")
            self.assertGreater(len(sarif["runs"][0]["results"]), 0)

            res_md = subprocess.run(
                [sys.executable, "-m", "solo_ai_ops", "doctor", "--repo", str(root), "--markdown"],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("Solo AI Ops Doctor", res_md.stdout)


if __name__ == "__main__":
    unittest.main()
