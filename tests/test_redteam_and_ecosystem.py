#!/usr/bin/env python3
"""Red-team boundary, XSS escaping, and developer ecosystem tests for solo-ai-ops v1.6.0."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from solo_ai_ops import __version__
from solo_ai_ops.badge import render_health_badge_svg
from solo_ai_ops.cli import main
from solo_ai_ops.doctor import run_doctor
from solo_ai_ops.fixer import fix_crontab_text, fix_prompt_text
from solo_ai_ops.html_report import render_doctor_html
from solo_ai_ops.init_wizard import run_init
from solo_ai_ops.markdown_report import render_doctor_markdown

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestRedTeamSecurityAndEdgeCases(unittest.TestCase):
    def test_version_is_1_4_0(self):
        self.assertEqual(__version__, "1.6.0")

    def test_empty_and_whitespace_prompts_and_logs(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            empty_p = p / "empty.md"
            ws_p = p / "spaces.md"
            empty_l = p / "empty.log"
            empty_p.write_text("", encoding="utf-8")
            ws_p.write_text("   \n\t\n  ", encoding="utf-8")
            empty_l.write_text("", encoding="utf-8")
            report = run_doctor(prompts_paths=[str(empty_p), str(ws_p)], logs_paths=[str(empty_l)])
            self.assertGreaterEqual(report["health_score"], 0)
            self.assertLessEqual(report["health_score"], 100)
            html_out = render_doctor_html(report)
            self.assertIn("<!DOCTYPE html>", html_out)

    def test_huge_100kb_prompt_does_not_crash(self):
        with tempfile.TemporaryDirectory() as td:
            big = Path(td) / "big.md"
            block = "Please kindly make sure to always remember this very important rule. " * 20 + "\n\n"
            big.write_text(block * 90, encoding="utf-8")
            self.assertGreater(big.stat().st_size, 100_000)
            report = run_doctor(prompts_paths=[str(big)])
            self.assertIn("prompts", report["sections"])
            fixed = fix_prompt_text(big.read_text(encoding="utf-8"))
            self.assertLess(fixed["after"]["chars"], fixed["before"]["chars"])

    def test_binary_and_invalid_utf8_files_do_not_crash(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "corrupt.md"
            bad.write_bytes(b"\xff\xfe\x00\x01hello\x80\x81world\n")
            bad_log = Path(td) / "corrupt.log"
            bad_log.write_bytes(b"\x80ERROR boom\xff\n" * 5)
            report = run_doctor(prompts_paths=[str(bad)], logs_paths=[str(bad_log)])
            self.assertIn("prompts", report["sections"])
            self.assertIn("logs", report["sections"])

    def test_xss_payloads_in_filename_content_title_and_badge_are_escaped(self):
        xss_tag = "<script>alert(1)</script>"
        xss_attr = "\"><img src=x onerror=alert(1)>"
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            fname = "evil_prompt.md" if os.name == "nt" else "evil_<img src=x onerror=alert(1)>.md"
            evil_prompt = p / fname
            evil_prompt.write_text(f"{xss_tag}\n\n{xss_attr}\n\n{xss_tag}\n", encoding="utf-8")
            evil_log = p / "evil.log"
            evil_log.write_text(f"ERROR {xss_tag} {xss_attr}\n" * 6, encoding="utf-8")
            report = run_doctor(prompts_paths=[str(evil_prompt)], logs_paths=[str(evil_log)])
            if os.name == "nt":
                report["sections"]["prompts"]["files"][0]["name"] = "evil_<img src=x onerror=alert(1)>.md"
            html_out = render_doctor_html(report, title=f"Title {xss_tag} {xss_attr}")
            self.assertNotIn("<script>alert(1)</script>", html_out)
            self.assertNotIn("<img src=x", html_out)
            self.assertIn("&lt;img src=x onerror=alert(1)&gt;", html_out)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_out)

            svg_out = render_health_badge_svg(85, "B", label=f"Poka {xss_tag}")
            self.assertNotIn("<script>alert(1)</script>", svg_out)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", svg_out)

    def test_weird_crontab_lines_comments_and_invalid_entries(self):
        weird = "\n".join([
            "# regular comment",
            "MAILTO=user@example.com",
            "SHELL=/bin/bash",
            "@reboot /usr/bin/python3 boot.py",
            "not a valid cron line at all",
            "99 99 * * * /usr/bin/python3 impossible.py",
            "0 9 * * * python3 agent_a.py",
            "0 9 * * * python3 agent_b.py",
            "",
        ])
        report = run_doctor(crontab_text=weird)
        self.assertIn("cron", report["sections"])
        self.assertGreaterEqual(report["sections"]["cron"]["job_count"], 2)
        fixed = fix_crontab_text(weird)
        self.assertIn("MAILTO=user@example.com", fixed["fixed_text"])
        self.assertIn("# regular comment", fixed["fixed_text"])


class TestDeveloperEcosystem(unittest.TestCase):
    def test_pre_commit_hooks_yaml_exists_and_has_hooks(self):
        p = REPO_ROOT / ".pre-commit-hooks.yaml"
        self.assertTrue(p.is_file())
        txt = p.read_text(encoding="utf-8")
        self.assertIn("solo-ai-ops-prompt-audit", txt)
        self.assertIn("solo-ai-ops-cron-audit", txt)

    def test_composite_github_action_yml_exists_and_valid_structure(self):
        p = REPO_ROOT / "action.yml"
        self.assertTrue(p.is_file())
        txt = p.read_text(encoding="utf-8")
        self.assertIn('using: "composite"', txt)
        self.assertIn("GITHUB_STEP_SUMMARY", txt)
        self.assertIn("fail-under", txt)

    def test_doctor_markdown_and_github_summary_format(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["demo", "--format", "github-summary"])
        self.assertEqual(code, 0)
        out = buf.getvalue()
        self.assertIn("## ", out)
        self.assertIn("Health Score", out)
        self.assertIn("| Module | Key Metrics | Deductions |", out)
        self.assertIn("Top Stop-Bleeding Actions", out)

    def test_doctor_markdown_flag_alias(self):
        report = run_doctor(crontab_text="7 9 * * * /bin/true\n")
        md = render_doctor_markdown(report)
        self.assertIn("No stop-bleeding issues detected", md)

    def test_init_wizard_dry_run_and_non_destructive_write(self):
        with tempfile.TemporaryDirectory() as td:
            # Dry-run writes nothing
            res_dry = run_init(td, include_workflow=True, include_pre_commit=True, write=False)
            self.assertEqual(res_dry["mode"], "dry-run")
            wf_path = Path(td) / ".github" / "workflows" / "solo-ai-ops.yml"
            pc_path = Path(td) / ".pre-commit-config.yaml"
            self.assertFalse(wf_path.exists())
            self.assertFalse(pc_path.exists())

            # Write creates both files
            res_w = run_init(td, include_workflow=True, include_pre_commit=True, write=True, fail_under=80)
            self.assertTrue(wf_path.is_file())
            self.assertTrue(pc_path.is_file())
            self.assertIn('fail-under: "80"', wf_path.read_text(encoding="utf-8"))

            # Second write without --force must NOT overwrite
            wf_path.write_text("# custom user edit\n", encoding="utf-8")
            res_skip = run_init(td, include_workflow=True, write=True, force=False)
            self.assertEqual(res_skip["files"][0]["action"], "skipped-exists")
            self.assertEqual(wf_path.read_text(encoding="utf-8"), "# custom user edit\n")

            # With --force it overwrites
            res_force = run_init(td, include_workflow=True, write=True, force=True)
            self.assertEqual(res_force["files"][0]["action"], "overwritten")
            self.assertIn("Arthur0858/solo-ai-ops-kit@v1.6.0", wf_path.read_text(encoding="utf-8"))

    def test_init_cli_json(self):
        with tempfile.TemporaryDirectory() as td:
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["init", "--all", "--out-dir", td, "--json"])
            self.assertEqual(code, 0)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["mode"], "dry-run")
            self.assertEqual(len(data["files"]), 2)


if __name__ == "__main__":
    unittest.main()
