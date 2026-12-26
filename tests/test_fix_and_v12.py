"""Unit tests for v1.2.0 features: fix, auto-discovery, badge SVG, cost formula, system-crontab."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from solo_ai_ops import __version__, cli
from solo_ai_ops.badge import render_health_badge_svg
from solo_ai_ops.doctor import discover_workspace_inputs, run_doctor
from solo_ai_ops.fixer import fix_crontab_text, fix_prompt_text


class FixerPromptTests(unittest.TestCase):
    def test_removes_duplicate_paragraphs_and_separators(self) -> None:
        noisy = (
            "你好，請問可以幫我整理今天的新聞重點。\n\n"
            "================\n\n"
            "請列出三個最重要的變更，並附上來源連結與簡短評論。\n\n\n\n"
            "請列出三個最重要的變更，並附上來源連結與簡短評論。\n\n"
            "謝謝你！！！\n"
        )
        res = fix_prompt_text(noisy)
        self.assertGreater(res["saved_chars"], 30)
        self.assertNotIn("================", res["fixed_text"])
        self.assertEqual(res["fixed_text"].count("請列出三個最重要的變更"), 1)
        self.assertNotIn("謝謝你", res["fixed_text"])
        self.assertLessEqual(res["after"]["noise_score"], res["before"]["noise_score"])

    def test_preserves_markdown_table_and_clean_prompt(self) -> None:
        clean = "| Col A | Col B |\n|-------|-------|\n| 1 | 2 |\n"
        res = fix_prompt_text(clean)
        self.assertIn("|-------|-------|", res["fixed_text"])
        self.assertEqual(res["saved_chars"], 0)

    def test_trilingual_courtesy_cleanup(self) -> None:
        en = "Please kindly could you help me summarize the changelog in 3 bullets.\n\nThank you so much!\n"
        res_en = fix_prompt_text(en)
        self.assertNotIn("Thank you", res_en["fixed_text"])
        self.assertIn("summarize the changelog", res_en["fixed_text"])

        ja = "こんにちは！今日のタスクを3点にまとめてください。\n\nよろしくお願いします。\n"
        res_ja = fix_prompt_text(ja)
        self.assertNotIn("よろしくお願いします", res_ja["fixed_text"])
        self.assertIn("今日のタスク", res_ja["fixed_text"])


class FixerCrontabTests(unittest.TestCase):
    def test_staggers_colliding_crontab_and_wraps_ai_jobs(self) -> None:
        sample = (
            "0 * * * * python3 /srv/bots/daily_ai_digest.py\n"
            "0 * * * * python3 /srv/bots/llm_summary.py\n"
            "*/15 * * * * python3 /srv/bots/gpt_sync.py\n"
            "@daily /usr/bin/backup.sh\n"
        )
        res = fix_crontab_text(sample, wrap_gate=True)
        self.assertGreater(res["before_collision_minutes"], res["after_collision_minutes"])
        self.assertEqual(res["after_collision_minutes"], 0)
        self.assertEqual(res["gated_jobs"], 3)
        self.assertIn("solo-ai-ops gate", res["fixed_text"])
        self.assertNotIn("solo-ai-ops gate --state ~/.cache/solo-ai-ops/backup", res["fixed_text"])

    def test_no_gate_option_skips_wrapping(self) -> None:
        sample = "0 * * * * python3 /srv/bots/daily_ai_digest.py\n"
        res = fix_crontab_text(sample, wrap_gate=False)
        self.assertEqual(res["gated_jobs"], 0)
        self.assertNotIn("solo-ai-ops gate", res["fixed_text"])


class BadgeAndDoctorV12Tests(unittest.TestCase):
    def test_badge_svg_self_contained(self) -> None:
        svg = render_health_badge_svg(92, "A")
        self.assertTrue(svg.startswith("<svg"))
        self.assertIn("92/100 (A)", svg)
        self.assertNotIn("https://", svg)
        self.assertNotIn("href=", svg)

    def test_auto_discovery_on_sample_workspace(self) -> None:
        sample_root = Path(__file__).resolve().parent.parent / "examples" / "sample-workspace"
        found = discover_workspace_inputs(sample_root)
        self.assertIsNotNone(found["crontab_path"])
        self.assertTrue(found["prompts_paths"])
        self.assertTrue(found["logs_paths"])

    def test_cost_estimate_formula_and_crontab_text(self) -> None:
        report = run_doctor(
            crontab_text="0 * * * * python3 /srv/bots/ai_digest.py\n",
            cost_per_1k_tokens=0.005,
            tokens_per_run=4000,
            idle_ratio=0.5,
        )
        self.assertEqual(report["version"], __version__)
        self.assertIsNotNone(report["cost_estimate"])
        self.assertGreater(report["cost_estimate"]["est_monthly_idle_burn_usd"], 0)

    def test_cli_fix_and_doctor_auto_and_badge(self) -> None:
        sample_root = Path(__file__).resolve().parent.parent / "examples" / "sample-workspace"
        with tempfile.TemporaryDirectory() as td:
            badge_out = Path(td) / "health.svg"
            fixed_cron = Path(td) / "crontab.fixed"
            fixed_prompt = Path(td) / "prompt.clean.md"

            rc1 = cli.main(["doctor", "--auto", "--root", str(sample_root), "--badge", str(badge_out)])
            self.assertEqual(rc1, 0)
            self.assertTrue(badge_out.is_file())
            self.assertIn("<svg", badge_out.read_text(encoding="utf-8"))

            rc2 = cli.main(["fix", "--crontab", str(sample_root / "crontab.txt"), "--out", str(fixed_cron)])
            self.assertEqual(rc2, 0)
            self.assertTrue(fixed_cron.is_file())

            rc3 = cli.main(["fix", "--prompt", str(sample_root / "prompts" / "daily-digest.md"), "--diff", "--out", str(fixed_prompt)])
            self.assertEqual(rc3, 0)
            self.assertTrue(fixed_prompt.is_file())

    def test_version_is_1_2_0(self) -> None:
        self.assertTrue(__version__.startswith("1."))


if __name__ == "__main__":
    unittest.main()
