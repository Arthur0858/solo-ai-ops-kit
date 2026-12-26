"""Unit tests for solo_ai_ops unified CLI, doctor, HTML report, and demo."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from solo_ai_ops import __version__
from solo_ai_ops.cli import EXIT_ERROR, EXIT_OK, EXIT_SCORE_BELOW_THRESHOLD, main as cli_main
from solo_ai_ops.demo import run_demo
from solo_ai_ops.doctor import render_doctor_text, run_doctor
from solo_ai_ops.html_report import render_doctor_html


class TestDoctorCore(unittest.TestCase):
    def test_requires_at_least_one_input(self) -> None:
        with self.assertRaises(ValueError):
            run_doctor()

    def test_missing_crontab_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            run_doctor(crontab_path="/nonexistent/path/crontab.txt")

    def test_clean_workspace_scores_100_grade_a(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cron = root / "crontab.txt"
            cron.write_text(
                "7 9 * * * solo-ai-ops gate --state /tmp/a.json ./in && ./daily_ai.py\n"
                "23 14 * * * flock -n /tmp/b.lock ./weekly_ai.py\n",
                encoding="utf-8",
            )
            prompt = root / "clean.md"
            prompt.write_text("Summarize the changelog in three bullet points.\n", encoding="utf-8")
            log = root / "clean.log"
            log.write_text(
                "2026-12-26T09:00:01Z INFO job=a started\n"
                "2026-12-26T09:00:05Z INFO job=a finished ok=true\n",
                encoding="utf-8",
            )

            report = run_doctor(
                crontab_path=cron,
                prompts_paths=[prompt],
                logs_paths=[log],
                days=3,
                start_date="2026-12-26",
            )
            self.assertEqual(report["health_score"], 100)
            self.assertEqual(report["grade"], "A")
            self.assertEqual(report["deductions"], [])
            self.assertEqual(report["actions"], [])
            self.assertEqual(report["checked_sections"], ["cron", "prompts", "logs"])

    def test_noisy_workspace_deducts_points_and_orders_actions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cron = root / "crontab.txt"
            cron.write_text(
                "0 9 * * * python3 daily_llm.py\n"
                "0 9 * * * python3 social_agent.py\n"
                "0 9 * * * python3 digest_bot.py\n",
                encoding="utf-8",
            )
            pdir = root / "prompts"
            pdir.mkdir()
            (pdir / "noisy.md").write_text(
                "Always be accurate.\n\n"
                "====================\n\n"
                "Always be accurate.\n\n\n"
                "Do not guess!!!   \n",
                encoding="utf-8",
            )
            log = root / "worker.log"
            log.write_text(
                "\n".join(
                    [f"2026-12-26T09:00:0{i}Z WARN status=429 retry_sec={i}" for i in range(1, 7)]
                    + [f"2026-12-26T09:01:0{i}Z INFO heartbeat idle=true" for i in range(1, 6)]
                )
                + "\n",
                encoding="utf-8",
            )

            report = run_doctor(
                crontab_path=cron,
                prompts_paths=[pdir],
                logs_paths=[log],
                days=3,
                start_date="2026-12-26",
            )
            self.assertLess(report["health_score"], 60)
            self.assertGreaterEqual(len(report["deductions"]), 4)
            self.assertGreaterEqual(len(report["actions"]), 3)
            sevs = [a["severity"] for a in report["actions"]]
            rank = {"high": 0, "medium": 1, "low": 2}
            self.assertEqual(sevs, sorted(sevs, key=lambda s: rank[s]))

            text = render_doctor_text(report)
            self.assertIn("Solo AI Ops Doctor", text)
            self.assertIn("Stop-bleeding actions", text)

    def test_single_section_prompt_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "only.md"
            p.write_text("One clean instruction.\n", encoding="utf-8")
            report = run_doctor(prompts_paths=[p])
            self.assertEqual(report["checked_sections"], ["prompts"])
            self.assertEqual(report["health_score"], 100)


class TestHtmlReport(unittest.TestCase):
    def test_html_report_is_offline_and_escapes_untrusted_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cron = root / "crontab.txt"
            cron.write_text(
                "0 9 * * * echo '<script>alert(1)</script>' && python3 ai_bot.py\n"
                "0 9 * * * python3 llm_bot.py\n",
                encoding="utf-8",
            )
            report = run_doctor(crontab_path=cron, days=2, start_date="2026-12-26")
            html_out = render_doctor_html(report, title="Custom <Title>")

            self.assertIn("<!DOCTYPE html>", html_out)
            self.assertIn("#f8f6f1", html_out)
            self.assertIn("#3d6b5e", html_out)
            self.assertNotIn("https://cdn", html_out)
            self.assertNotIn("http://", html_out)
            self.assertNotIn("<script>alert(1)</script>", html_out)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_out)
            self.assertIn("Custom &lt;Title&gt;", html_out)


class TestDemoAndCli(unittest.TestCase):
    def test_run_demo_returns_full_report(self) -> None:
        report = run_demo()
        self.assertEqual(report["checked_sections"], ["cron", "prompts", "logs"])
        self.assertLess(report["health_score"], 70)
        self.assertGreaterEqual(len(report["actions"]), 4)

    def test_cli_help_and_version(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli_main(["--help"])
        self.assertEqual(code, EXIT_OK)
        self.assertIn("Solo AI Ops Kit", buf.getvalue())

        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli_main(["--version"])
        self.assertEqual(code, EXIT_OK)
        self.assertIn(__version__, buf.getvalue())

    def test_cli_unknown_command_returns_error(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            code = cli_main(["does-not-exist"])
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("unknown command", err.getvalue())

    def test_cli_demo_json_and_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            html_path = Path(tmp) / "out" / "demo.html"
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli_main(["demo", "--json", "--html", str(html_path)])
            self.assertEqual(code, EXIT_OK)
            data = json.loads(buf.getvalue())
            self.assertIn("health_score", data)
            self.assertTrue(html_path.is_file())
            self.assertIn("#3d6b5e", html_path.read_text(encoding="utf-8"))

    def test_cli_doctor_fail_under_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cron = Path(tmp) / "c.txt"
            cron.write_text(
                "0 9 * * * python3 ai_one.py\n0 9 * * * python3 ai_two.py\n",
                encoding="utf-8",
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli_main(["doctor", "--crontab", str(cron), "--fail-under", "99"])
            self.assertEqual(code, EXIT_SCORE_BELOW_THRESHOLD)

    def test_cli_doctor_error_when_no_inputs(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            code = cli_main(["doctor"])
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("Provide at least one input", err.getvalue())

    def test_cli_delegates_to_all_four_tools(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sample = root / "sample.txt"
            sample.write_text("hello world\n", encoding="utf-8")
            state = root / "state.json"

            buf = io.StringIO()
            with redirect_stdout(buf):
                c1 = cli_main(["gate", "--state", str(state), str(sample)])
            self.assertEqual(c1, 0)
            with redirect_stdout(buf):
                c2 = cli_main(["gate", "--state", str(state), str(sample)])
            self.assertEqual(c2, 10)

            buf = io.StringIO()
            with redirect_stdout(buf):
                cp = cli_main(["prompt", str(sample), "--json"])
            self.assertEqual(cp, 0)
            self.assertIn("estimated_tokens", json.loads(buf.getvalue()))

            buf = io.StringIO()
            with redirect_stdout(buf):
                cl = cli_main(["logs", str(sample), "--json"])
            self.assertEqual(cl, 0)
            self.assertIn("content_lines", json.loads(buf.getvalue()))

            cron = root / "cron.txt"
            cron.write_text("0 9 * * * echo a\n0 9 * * * echo b\n", encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                cc = cli_main(["cron", str(cron), "--days", "1", "--json"])
            self.assertEqual(cc, 0)
            self.assertEqual(json.loads(buf.getvalue())["collision_minutes"], 1)


if __name__ == "__main__":
    unittest.main()
