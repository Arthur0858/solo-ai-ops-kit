import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import cron_collision_audit as cca  # noqa: E402


def run(argv, stdin_text=""):
    out, err = io.StringIO(), io.StringIO()
    old = sys.stdin
    sys.stdin = io.StringIO(stdin_text)
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = cca.main(argv)
    finally:
        sys.stdin = old
    return code, out.getvalue(), err.getvalue()


class FieldParsingTests(unittest.TestCase):
    def test_star(self):
        vals, restricted = cca.parse_field("*", 0, 59, "minute")
        self.assertEqual(len(vals), 60)
        self.assertFalse(restricted)

    def test_step(self):
        vals, restricted = cca.parse_field("*/15", 0, 59, "minute")
        self.assertEqual(vals, {0, 15, 30, 45})
        self.assertTrue(restricted)

    def test_range_and_list(self):
        vals, _ = cca.parse_field("1-5,10", 0, 23, "hour")
        self.assertEqual(vals, {1, 2, 3, 4, 5, 10})

    def test_range_with_step(self):
        vals, _ = cca.parse_field("0-10/5", 0, 59, "minute")
        self.assertEqual(vals, {0, 5, 10})

    def test_value_with_step_means_until_end(self):
        vals, _ = cca.parse_field("50/5", 0, 59, "minute")
        self.assertEqual(vals, {50, 55})

    def test_names(self):
        vals, _ = cca.parse_field("mon-fri", 0, 7, "dow", cca.DOW_NAMES)
        self.assertEqual(vals, {1, 2, 3, 4, 5})
        vals, _ = cca.parse_field("JAN", 1, 12, "month", cca.MONTH_NAMES)
        self.assertEqual(vals, {1})

    def test_invalid_values(self):
        for bad in ("60", "5-1", "*/0", "a", "1,,2", ""):
            with self.assertRaises(ValueError, msg=bad):
                cca.parse_field(bad, 0, 59, "minute")

    def test_sunday_seven_equals_zero(self):
        job = cca.parse_line(1, "0 0 * * 7 x")
        self.assertEqual(job.dows, {0})


class LineParsingTests(unittest.TestCase):
    def test_comments_env_and_blanks_skipped(self):
        jobs, warnings = cca.parse_crontab("# c\n\nMAILTO=\"\"\nPATH=/bin\n@reboot boot.sh\n0 1 * * * a\n")
        self.assertEqual(len(jobs), 1)
        self.assertEqual(warnings, [])

    def test_shortcuts(self):
        job = cca.parse_line(1, "@daily backup.sh")
        self.assertEqual(job.schedule, "@daily")
        self.assertEqual(job.minutes, {0})
        self.assertEqual(job.hours, {0})
        job = cca.parse_line(2, "@hourly h.sh")
        self.assertEqual(len(job.hours), 24)

    def test_bad_lines_warn_or_raise(self):
        jobs, warnings = cca.parse_crontab("nonsense\n0 0 * * * ok\n")
        self.assertEqual(len(jobs), 1)
        self.assertEqual(len(warnings), 1)
        with self.assertRaises(cca.CronParseError):
            cca.parse_crontab("nonsense\n", strict=True)
        with self.assertRaises(cca.CronParseError):
            cca.parse_line(3, "@sometimes x")
        with self.assertRaises(cca.CronParseError):
            cca.parse_line(4, "0 0 * * *")

    def test_dom_dow_or_semantics(self):
        # 2026-12-28 is a Monday; the 1st is a Tuesday in 2027-01? check both rules
        job = cca.parse_line(1, "0 0 1 * 1 x")  # 1st of month OR Monday
        self.assertTrue(cca.day_matches(job, datetime(2026, 12, 28)))  # Monday
        self.assertTrue(cca.day_matches(job, datetime(2027, 1, 1)))    # 1st
        self.assertFalse(cca.day_matches(job, datetime(2026, 12, 29)))  # Tuesday, not 1st
        job2 = cca.parse_line(2, "0 0 * * 1 y")
        self.assertFalse(cca.day_matches(job2, datetime(2026, 12, 29)))


class AuditTests(unittest.TestCase):
    START = "2026-12-28"  # Monday

    def audit_json(self, text, *extra):
        code, out, err = run(["--json", "--start", self.START, *extra], text)
        return code, json.loads(out) if out else None, err

    def test_no_collision(self):
        code, data, _ = self.audit_json("0 1 * * * a\n30 2 * * * b\n")
        self.assertEqual(code, 0)
        self.assertEqual(data["collision_minutes"], 0)

    def test_same_minute_collision(self):
        code, data, _ = self.audit_json("0 9 * * * a\n0 9 * * * b\n0 9 * * * c\n")
        self.assertEqual(data["collision_minutes"], 7)
        self.assertEqual(data["max_jobs_in_one_minute"], 3)
        self.assertEqual(data["worst_collisions"][0]["count"], 3)

    def test_frequent_job_overlaps_hourly(self):
        _, data, _ = self.audit_json("*/5 * * * * poll\n0 * * * * hourly\n")
        self.assertEqual(data["collision_minutes"], 7 * 24)

    def test_weekday_schedule(self):
        _, data, _ = self.audit_json("0 9 * * 1-5 a\n0 9 * * * b\n")
        self.assertEqual(data["collision_minutes"], 5)

    def test_peak_hours_stand_out(self):
        _, data, _ = self.audit_json("*/5 * * * * poll\n0 9 * * * a\n30 9 * * * b\n")
        hours = [p["hour"] for p in data["peak_hours"]]
        self.assertEqual(hours, [9])

    def test_runs_per_job(self):
        _, data, _ = self.audit_json("@hourly h\n@daily d\n")
        runs = {j["command"]: j["runs"] for j in data["jobs"]}
        self.assertEqual(runs, {"h": 168, "d": 7})

    def test_fail_on_collision(self):
        code, _, _ = run(["--start", self.START, "--fail-on-collision"], "0 9 * * * a\n0 9 * * * b\n")
        self.assertEqual(code, 1)
        code, _, _ = run(["--start", self.START, "--fail-on-collision"], "0 9 * * * a\n0 8 * * * b\n")
        self.assertEqual(code, 0)

    def test_text_output(self):
        code, out, _ = run(["--start", self.START], "0 9 * * * a\n0 9 * * * b\n")
        self.assertEqual(code, 0)
        self.assertIn("Collision minutes", out)
        self.assertIn("Worst collisions", out)

    def test_empty_crontab(self):
        code, data, _ = self.audit_json("")
        self.assertEqual(code, 0)
        self.assertEqual(data["jobs"], [])

    def test_strict_error_exit_2(self):
        code, _, err = run(["--strict"], "broken\n")
        self.assertEqual(code, 2)
        self.assertIn("line 1", err)

    def test_bad_options(self):
        for argv in (["--days", "0"], ["--start", "yesterday"], ["--top", "0"], ["--peak-threshold", "0"]):
            code, _, err = run(argv, "")
            self.assertEqual(code, 2, argv)
            self.assertIn("error", err)

    def test_missing_file(self):
        code, _, err = run(["/nonexistent/crontab.txt"])
        self.assertEqual(code, 2)
        self.assertIn("not found", err)

    def test_file_input(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "crontab"
            p.write_text("0 9 * * * a\n0 9 * * * b\n", encoding="utf-8")
            code, out, _ = run([str(p), "--json", "--start", self.START])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["collision_minutes"], 7)


if __name__ == "__main__":
    unittest.main()
