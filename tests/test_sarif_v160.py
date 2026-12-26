#!/usr/bin/env python3
"""Unit tests for solo-ai-ops v1.6.0 SARIF 2.1.0 output and path compatibility."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from solo_ai_ops import __version__
from solo_ai_ops.demo import run_demo
from solo_ai_ops.sarif_report import (
    SARIF_SCHEMA_URL,
    SARIF_VERSION,
    normalize_sarif_uri,
    render_doctor_sarif,
    render_doctor_sarif_json,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestSarifV160(unittest.TestCase):
    def test_version_is_1_6_0(self):
        self.assertGreaterEqual(tuple(int(x) for x in __version__.split(".")), (1, 6, 0))

    def test_sarif_schema_structure_and_rule_alignment(self):
        report = run_demo()
        sarif = render_doctor_sarif(report)
        self.assertEqual(sarif["$schema"], SARIF_SCHEMA_URL)
        self.assertEqual(sarif["version"], SARIF_VERSION)
        self.assertEqual(len(sarif["runs"]), 1)
        run = sarif["runs"][0]
        driver = run["tool"]["driver"]
        self.assertEqual(driver["name"], "solo-ai-ops")
        self.assertEqual(driver["version"], __version__)
        rules = driver["rules"]
        results = run["results"]
        self.assertGreater(len(results), 0)
        rule_ids = {r["id"] for r in rules}
        for res in results:
            self.assertIn(res["ruleId"], rule_ids)
            self.assertIn(res["level"], {"error", "warning", "note"})
            self.assertTrue(res["message"]["text"])
            loc = res["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
            self.assertNotIn("\\", loc)

    def test_severity_mapping(self):
        synthetic = {
            "health_score": 45,
            "grade": "D",
            "verdict": "Needs attention",
            "sections": {
                "cron": {"source": "C:\\Users\\dev\\ops\\crontab.txt"},
                "prompt": {"files": [{"path": "prompts\\social\\reply.md"}]},
                "log": {"files": ["/var/log/solo-ai/run.log"]},
            },
            "actions": [
                {"severity": "high", "category": "cron", "title": "Stagger colliding cron jobs", "detail": "2 collisions", "command": "solo-ai-ops fix --crontab crontab.txt"},
                {"severity": "medium", "category": "prompt", "title": "Trim prompt noise", "detail": "filler found", "command": "solo-ai-ops fix --prompt a.md"},
                {"severity": "low", "category": "log", "title": "Review repeated log lines", "detail": "minor repeat", "command": "solo-ai-ops logs run.log"},
            ],
        }
        sarif = render_doctor_sarif(synthetic)
        results = sarif["runs"][0]["results"]
        self.assertEqual([r["level"] for r in results], ["error", "warning", "note"])
        uris = [r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] for r in results]
        self.assertEqual(uris, ["Users/dev/ops/crontab.txt", "prompts/social/reply.md", "var/log/solo-ai/run.log"])

    def test_normalize_sarif_uri_cross_platform(self):
        self.assertEqual(normalize_sarif_uri(r"C:\work\prompts\a.md"), "work/prompts/a.md")
        self.assertEqual(normalize_sarif_uri("/tmp/ws//crontab.txt"), "tmp/ws/crontab.txt")
        self.assertEqual(normalize_sarif_uri("examples/sample-workspace/crontab.txt"), "examples/sample-workspace/crontab.txt")
        self.assertEqual(normalize_sarif_uri("", "fallback.txt"), "fallback.txt")

    def test_cli_doctor_sarif_end_to_end(self):
        with tempfile.TemporaryDirectory() as td:
            out_sarif = Path(td) / "reports" / "doctor.sarif"
            proc = subprocess.run(
                [
                    sys.executable, "-m", "solo_ai_ops", "doctor",
                    "--auto", "--root", str(REPO_ROOT / "examples" / "sample-workspace"),
                    "--sarif", str(out_sarif),
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertTrue(out_sarif.is_file())
            parsed = json.loads(out_sarif.read_text(encoding="utf-8"))
            self.assertEqual(parsed["version"], "2.1.0")
            self.assertGreater(len(parsed["runs"][0]["results"]), 0)
            self.assertIn("SARIF 2.1.0 report written to:", proc.stdout)

    def test_render_doctor_sarif_json_valid(self):
        text = render_doctor_sarif_json(run_demo())
        data = json.loads(text)
        self.assertEqual(data["version"], "2.1.0")


if __name__ == "__main__":
    unittest.main()
