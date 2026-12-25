import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import log_noise_summary as lns  # noqa: E402


def run(argv, stdin_text=""):
    out, err = io.StringIO(), io.StringIO()
    old = sys.stdin
    sys.stdin = io.StringIO(stdin_text)
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = lns.main(argv)
    finally:
        sys.stdin = old
    return code, out.getvalue(), err.getvalue()


SAMPLE = "".join(
    f"2026-12-2{i % 9} 10:0{i % 6}:00 WARNING retry 'job {i}' failed after {i} attempts\n"
    f"2026-12-2{i % 9} 10:0{i % 6}:01 INFO heartbeat ok\n"
    for i in range(6)
) + "2026-12-26 11:00:00 ERROR disk full on /dev/sda1\n\n"


class NormalizeTests(unittest.TestCase):
    def test_timestamps_and_numbers_masked(self):
        a = lns.normalize_line("2026-12-26 10:00:00 WARNING retry 'a' failed after 3 attempts")
        b = lns.normalize_line("2026-12-27T11:22:33Z WARNING retry 'b' failed after 9 attempts")
        self.assertEqual(a, b)
        self.assertIn("<ts>", a)

    def test_syslog_timestamp(self):
        self.assertTrue(lns.normalize_line("Dec 26 10:00:00 host cron[12]: run").startswith("<ts>"))

    def test_uuid_and_hex(self):
        s = lns.normalize_line("req 123e4567-e89b-12d3-a456-426614174000 at 0xDEADBEEF")
        self.assertIn("<uuid>", s)
        self.assertIn("<hex>", s)

    def test_levels(self):
        self.assertEqual(lns.level_of("x WARN y"), "WARNING")
        self.assertEqual(lns.level_of("x FATAL y"), "CRITICAL")
        self.assertEqual(lns.level_of("plain line"), None)


class SummaryTests(unittest.TestCase):
    def summary(self, text, *extra):
        code, out, _ = run(["--json", *extra], text)
        self.assertEqual(code, 0)
        return json.loads(out)

    def test_counts(self):
        data = self.summary(SAMPLE)
        self.assertEqual(data["total_lines"], 14)
        self.assertEqual(data["blank_lines"], 1)
        self.assertEqual(data["content_lines"], 13)
        self.assertEqual(data["levels"]["WARNING"], 6)
        self.assertEqual(data["levels"]["ERROR"], 1)

    def test_repeated_patterns_grouped(self):
        data = self.summary(SAMPLE)
        top = data["top_patterns"][0]
        self.assertEqual(top["count"], 6)
        self.assertEqual(data["repeated_patterns"], 2)

    def test_repeated_warnings_only(self):
        data = self.summary(SAMPLE)
        self.assertEqual(len(data["repeated_warnings"]), 1)
        self.assertIn("WARNING", data["repeated_warnings"][0]["pattern"])

    def test_min_repeat(self):
        data = self.summary("a\nb\n", "--min-repeat", "2")
        self.assertEqual(data["top_patterns"], [])
        data = self.summary("a\nb\n", "--min-repeat", "1")
        self.assertEqual(len(data["top_patterns"]), 2)

    def test_top_limit(self):
        text = "".join(f"kind{k} happened\n" * 2 for k in range(5))
        data = self.summary(text, "--top", "3")
        self.assertEqual(len(data["top_patterns"]), 3)

    def test_empty_input(self):
        data = self.summary("")
        self.assertEqual(data["total_lines"], 0)
        self.assertEqual(data["repetition_ratio"], 0.0)

    def test_text_output(self):
        code, out, _ = run([], SAMPLE)
        self.assertEqual(code, 0)
        self.assertIn("Most repeated patterns", out)
        self.assertIn("Repeated warnings/errors", out)

    def test_no_repeats_text(self):
        code, out, _ = run([], "one\ntwo\n")
        self.assertIn("No repeated patterns", out)

    def test_files_and_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d) / "a.log"
            b = Path(d) / "b.log"
            a.write_text(SAMPLE, encoding="utf-8")
            b.write_text(SAMPLE, encoding="utf-8")
            before = (a.read_bytes(), a.stat().st_mtime_ns)
            code, out, _ = run([str(a), str(b), "--json"])
            self.assertEqual(code, 0)
            data = json.loads(out)
            self.assertEqual(data["total_lines"], 28)
            self.assertEqual(data["sources"], [str(a), str(b)])
            self.assertEqual((a.read_bytes(), a.stat().st_mtime_ns), before)

    def test_invalid_utf8_is_replaced(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.log"
            p.write_bytes(b"\xff\xfe broken\n\xff\xfe broken\n")
            code, out, _ = run([str(p), "--json"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["top_patterns"][0]["count"], 2)

    def test_missing_file(self):
        code, _, err = run(["/nonexistent/x.log"])
        self.assertEqual(code, 2)
        self.assertIn("not found", err)

    def test_bad_options(self):
        for argv in (["--top", "0"], ["--min-repeat", "0"], ["--encoding", "no-such-codec"]):
            code, _, err = run(argv, "x\n")
            self.assertEqual(code, 2, argv)


if __name__ == "__main__":
    unittest.main()
