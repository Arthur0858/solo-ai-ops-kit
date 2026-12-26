"""Unit tests for v1.6.0 doctor --compare and cross-OS compatibility."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from solo_ai_ops import __version__
from solo_ai_ops.cli import EXIT_ERROR, EXIT_OK, main
from solo_ai_ops.compare import (
    compare_doctor_reports,
    render_compare_markdown,
    render_compare_text,
)
from solo_ai_ops.doctor import read_system_crontab, run_doctor
from solo_ai_ops.fixer import fix_crontab_text, fix_prompt_text


class TestCompareAndCrossOSV150(unittest.TestCase):
    def test_version_is_150(self) -> None:
        self.assertEqual(__version__, "1.6.0")

    def test_compare_positive_improvement_with_cost(self) -> None:
        before = {
            "health_score": 52,
            "grade": "D",
            "deductions": [
                {"category": "cron", "points": 14, "reason": "3 likely AI/automation cron job(s) run without a change_gate or flock guard."},
                {"category": "prompt", "points": 16, "reason": "2 prompt file(s) flagged as high noise."},
            ],
            "sections": {
                "crontab": {
                    "job_count": 4,
                    "ungated_ai_jobs": [{"command": "a"}, {"command": "b"}, {"command": "c"}],
                    "audit": {"collision_minutes": 12, "total_job_starts": 280, "window": {"days": 7}},
                },
                "prompts": {
                    "high_noise_files": 2,
                    "total_estimated_tokens": {"low": 1800, "high": 2200},
                },
            },
            "cost_estimate": {
                "est_idle_runs_30d": 600,
                "est_monthly_idle_burn_usd": 12.00,
            },
        }
        after = {
            "health_score": 92,
            "grade": "A",
            "deductions": [],
            "sections": {
                "crontab": {
                    "job_count": 4,
                    "ungated_ai_jobs": [],
                    "audit": {"collision_minutes": 0, "total_job_starts": 280, "window": {"days": 7}},
                },
                "prompts": {
                    "high_noise_files": 0,
                    "total_estimated_tokens": {"low": 900, "high": 1100},
                },
            },
            "cost_estimate": {
                "est_idle_runs_30d": 0,
                "est_monthly_idle_burn_usd": 0.00,
            },
        }

        diff = compare_doctor_reports(before, after)
        self.assertEqual(diff["score_delta"], 40)
        self.assertEqual(len(diff["resolved_risks"]), 2)
        self.assertEqual(diff["remaining_risks"], [])
        self.assertEqual(diff["new_risks"], [])
        self.assertEqual(diff["est_monthly_idle_runs_saved"], 600)
        self.assertEqual(diff["est_monthly_savings_usd"], 12.00)
        self.assertEqual(diff["prompts"]["est_tokens_mid_saved"], 1000)

        md = render_compare_markdown(diff)
        self.assertIn("| **Health Score** |", md)
        self.assertIn("+40 pts", md)
        self.assertIn("$12.00/mo", md)
        self.assertIn("### Resolved Risks (2)", md)

        txt = render_compare_text(diff)
        self.assertIn("52/100 (D) -> 92/100 (A)", txt)
        self.assertIn("[RESOLVED]", txt)

    def test_cli_doctor_compare_markdown_and_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            before_f = tmp / "before.json"
            after_f = tmp / "after.json"
            cron_before = tmp / "cron_before.txt"
            cron_after = tmp / "cron_after.txt"
            cron_before.write_text("0 * * * * python3 run_ai_digest.py\n0 * * * * python3 run_llm_sync.py\n", encoding="utf-8")
            cron_after.write_text(
                "7 * * * * solo-ai-ops gate --state /tmp/a.json ./in && python3 run_ai_digest.py\n"
                "19 * * * * solo-ai-ops gate --state /tmp/b.json ./in && python3 run_llm_sync.py\n",
                encoding="utf-8",
            )
            rep_b = run_doctor(crontab_path=cron_before, cost_per_1k_tokens=0.01)
            rep_a = run_doctor(crontab_path=cron_after, cost_per_1k_tokens=0.01)
            before_f.write_text(json.dumps(rep_b), encoding="utf-8")
            after_f.write_text(json.dumps(rep_a), encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["doctor", "--compare", str(before_f), str(after_f), "--markdown"])
            self.assertEqual(rc, EXIT_OK)
            out = buf.getvalue()
            self.assertIn("Before vs. After Comparison", out)
            self.assertIn("| **Health Score** |", out)

            buf_json = io.StringIO()
            with redirect_stdout(buf_json):
                rc2 = main(["doctor", "--compare", str(before_f), str(after_f), "--json"])
            self.assertEqual(rc2, EXIT_OK)
            parsed = json.loads(buf_json.getvalue())
            self.assertGreater(parsed["score_delta"], 0)
            self.assertGreater(parsed["est_monthly_idle_runs_saved"], 0)

    def test_cli_doctor_compare_missing_or_invalid_file(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            rc = main(["doctor", "--compare", "/nonexistent/a.json", "/nonexistent/b.json"])
        self.assertEqual(rc, EXIT_ERROR)
        self.assertIn("error:", err.getvalue())

    def test_windows_crlf_and_utf8_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cron_p = tmp / "win_crontab.txt"
            prompt_p = tmp / "中文提示詞.md"
            log_p = tmp / "app.log"

            # Write raw CRLF bytes as Windows editors do
            cron_p.write_bytes(b"0 9 * * * python3 run_ai_job.py\r\n0 9 * * * python3 run_gpt_bot.py\r\n")
            prompt_p.write_bytes("請你幫我摘要\r\n\r\n請你幫我摘要\r\n".encode("utf-8"))
            log_p.write_bytes(b"2026-12-26 WARNING rate limit hit\r\n2026-12-26 WARNING rate limit hit\r\n")

            rep = run_doctor(crontab_path=cron_p, prompts_paths=[prompt_p], logs_paths=[log_p])
            self.assertIn("cron", rep["sections"])
            self.assertIn("prompts", rep["sections"])
            self.assertIn("logs", rep["sections"])
            self.assertEqual(rep["sections"]["cron"]["job_count"], 2)

            fixed_c = fix_crontab_text(cron_p.read_text(encoding="utf-8"))
            self.assertNotIn("\r", fixed_c["fixed_text"])
            fixed_p = fix_prompt_text(prompt_p.read_text(encoding="utf-8"))
            self.assertNotIn("\r", fixed_p["fixed_text"])

    def test_missing_crontab_binary_graceful_degradation(self) -> None:
        with mock.patch("solo_ai_ops.doctor.shutil.which", return_value=None):
            self.assertEqual(read_system_crontab(), "")
        with mock.patch("solo_ai_ops.doctor.shutil.which", return_value="/usr/bin/crontab"):
            with mock.patch("solo_ai_ops.doctor._subprocess.run", side_effect=FileNotFoundError):
                self.assertEqual(read_system_crontab(), "")


if __name__ == "__main__":
    unittest.main()
