import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import prompt_audit_cli as pac  # noqa: E402


def run(argv, stdin_text=""):
    out, err = io.StringIO(), io.StringIO()
    old = sys.stdin
    sys.stdin = io.TextIOWrapper(io.BytesIO(stdin_text.encode("utf-8")))
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = pac.main(argv)
    finally:
        sys.stdin = old
    return code, out.getvalue(), err.getvalue()


class PromptAuditTests(unittest.TestCase):
    def audit(self, text, *extra):
        code, out, _ = run(["--json", *extra], text)
        self.assertEqual(code, 0)
        return json.loads(out)

    def test_clean_prompt_is_low_noise(self):
        data = self.audit("Summarize the attached meeting notes in five bullet points.\n")
        self.assertEqual(data["noise_level"], "low")
        self.assertEqual(data["duplicate_paragraphs"], [])
        self.assertEqual(data["suggestions"], [])

    def test_duplicate_paragraphs_detected(self):
        text = "Write a summary of the report.\n\nAdd three action items.\n\nWrite a summary of the report.\n"
        data = self.audit(text)
        self.assertEqual(len(data["duplicate_paragraphs"]), 1)
        self.assertEqual(data["duplicate_paragraphs"][0]["count"], 2)
        self.assertGreater(data["duplicate_paragraph_ratio"], 0)

    def test_duplicates_ignore_case_and_spacing(self):
        text = "Write a summary of the report.\n\nwrite   a SUMMARY of the report.\n"
        data = self.audit(text)
        self.assertEqual(data["duplicate_paragraphs"][0]["count"], 2)

    def test_short_duplicates_ignored(self):
        data = self.audit("Yes.\n\nYes.\n")
        self.assertEqual(data["duplicate_paragraphs"], [])

    def test_duplicate_lines_inside_paragraph(self):
        text = "Rules for the assistant:\nAlways answer politely please.\nAlways answer politely please.\n"
        data = self.audit(text)
        self.assertEqual(data["duplicate_lines"][0]["count"], 2)

    def test_blank_line_runs(self):
        data = self.audit("First paragraph here.\n\n\n\nSecond paragraph here.\n")
        self.assertEqual(data["noise"]["blank_line_runs"], 1)

    def test_single_blank_line_is_fine(self):
        data = self.audit("First paragraph here.\n\nSecond paragraph here.\n")
        self.assertEqual(data["noise"]["blank_line_runs"], 0)

    def test_trailing_whitespace(self):
        data = self.audit("Line with trailing spaces   \nNext line\n")
        self.assertEqual(data["noise"]["trailing_whitespace_lines"], [1])

    def test_repeated_punctuation(self):
        data = self.audit("Please be very careful!!!\n")
        self.assertEqual(data["noise"]["repeated_punctuation_lines"], [1])

    def test_separator_lines(self):
        data = self.audit("Intro text\n----------\nBody text\n")
        self.assertEqual(data["noise"]["separator_lines"], [2])

    def test_long_lines(self):
        data = self.audit("x" * 50 + "\n", "--long-line", "20")
        self.assertEqual(data["noise"]["long_lines"], [1])

    def test_high_noise_level(self):
        text = ("Repeat this instruction now.\n\n" * 3) + "Wow!!!   \n\n\n\n----------\n"
        data = self.audit(text)
        self.assertEqual(data["noise_level"], "high")

    def test_token_range_english(self):
        data = self.audit("a" * 100)
        t = data["estimated_tokens"]
        self.assertLessEqual(t["low"], t["high"])
        self.assertEqual(t["low"], 20)
        self.assertEqual(t["high"], 34)

    def test_token_range_cjk(self):
        data = self.audit("請用繁體中文回答")
        self.assertEqual(data["size"]["cjk_characters"], 8)
        t = data["estimated_tokens"]
        self.assertEqual(t["low"], 4)
        self.assertEqual(t["high"], 15)

    def test_empty_input(self):
        data = self.audit("")
        self.assertEqual(data["size"]["characters"], 0)
        self.assertEqual(data["estimated_tokens"]["high"], 0)
        self.assertEqual(data["noise_level"], "low")

    def test_crlf_normalized(self):
        data = self.audit("Same paragraph text.\r\n\r\nSame paragraph text.\r\n")
        self.assertEqual(data["duplicate_paragraphs"][0]["count"], 2)

    def test_fail_on(self):
        noisy = "Repeat this instruction now.\n\n" * 3
        code, _, _ = run(["--fail-on", "medium"], noisy)
        self.assertEqual(code, 1)
        code, _, _ = run(["--fail-on", "high"], "A perfectly clean prompt.\n")
        self.assertEqual(code, 0)

    def test_text_output(self):
        code, out, _ = run([], "Repeat this instruction now.\n\nRepeat this instruction now.\n")
        self.assertEqual(code, 0)
        self.assertIn("Estimated tokens", out)
        self.assertIn("Duplicated paragraphs", out)

    def test_file_input(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "prompt.txt"
            p.write_text("請整理這份文件的重點。\n", encoding="utf-8")
            code, out, _ = run([str(p), "--json"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["source"], str(p))

    def test_missing_file(self):
        code, _, err = run(["/nonexistent/prompt.txt"])
        self.assertEqual(code, 2)
        self.assertIn("not found", err)

    def test_bad_options(self):
        for argv in (["--long-line", "0"], ["--min-dup-length", "-3"]):
            code, _, err = run(argv, "text")
            self.assertEqual(code, 2, argv)


if __name__ == "__main__":
    unittest.main()
