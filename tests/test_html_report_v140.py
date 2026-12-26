#!/usr/bin/env python3
"""Unit tests for v1.4.0 offline HTML audit report upgrades (status strip, cost card, CLI --html)."""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from solo_ai_ops import __version__
from solo_ai_ops.doctor import run_doctor
from solo_ai_ops.html_report import render_doctor_html

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_WS = REPO_ROOT / "examples" / "sample-workspace"


class TestHtmlReportV140(unittest.TestCase):
    def test_version_is_1_4_0(self) -> None:
        self.assertEqual(__version__, "1.4.0")

    def test_html_report_contains_gauge_status_strip_and_cost_card(self) -> None:
        report = run_doctor(
            crontab_path=str(SAMPLE_WS / "crontab.txt"),
            prompts_paths=[str(SAMPLE_WS / "prompts" / "daily-digest.md")],
            logs_paths=[str(SAMPLE_WS / "logs" / "agent-worker.log")],
            cost_per_1k_tokens=0.005,
            tokens_per_run=2500,
            idle_ratio=0.7,
        )
        out = render_doctor_html(report, title="v1.4.0 Audit Snapshot")
        self.assertIn("<svg", out)
        self.assertIn("check-status-grid", out)
        self.assertIn("Est. Monthly Idle Burn", out)
        self.assertIn("user_parameterized_formula", out)
        self.assertIsNone(re.search(r'<(?:script|link|img)[^>]+https?://', out, re.I))

    def test_html_report_escapes_xss_in_title_and_paths(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "evil.txt"
            p.write_text("Please help me <script>alert(9)</script>\n" * 3, encoding="utf-8")
            report = run_doctor(prompts_paths=[str(p)])
            out = render_doctor_html(report, title='<img src=x onerror=alert(1)>')
            self.assertNotIn("<script>alert(9)</script>", out)
            self.assertNotIn("<img src=x onerror=alert(1)>", out)
            self.assertIn("&lt;img src=x onerror=alert(1)&gt;", out)

    def test_cli_doctor_html_writes_offline_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            html_out = Path(td) / "audit.html"
            proc = subprocess.run(
                [
                    sys.executable, "-m", "solo_ai_ops", "doctor",
                    "--crontab", str(SAMPLE_WS / "crontab.txt"),
                    "--prompts", str(SAMPLE_WS / "prompts" / "daily-digest.md"),
                    "--cost-per-1k", "0.004",
                    "--html", str(html_out),
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(html_out.is_file())
            body = html_out.read_text(encoding="utf-8")
            self.assertIn("<!DOCTYPE html>", body)
            self.assertIn("check-status-grid", body)
            self.assertIn("Est. Monthly Idle Burn", body)


if __name__ == "__main__":
    unittest.main()
