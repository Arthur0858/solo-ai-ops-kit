import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import change_gate  # noqa: E402


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = change_gate.main(argv)
    return code, out.getvalue(), err.getvalue()


class ChangeGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.state = str(self.dir / "state.json")
        self.f = self.dir / "input.txt"
        self.f.write_text("hello\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def gate(self, *extra):
        return run(["--state", self.state, *extra])

    def test_first_run_is_changed(self):
        code, out, _ = self.gate(str(self.f))
        self.assertEqual(code, 0)
        self.assertIn("first-run", out)
        self.assertTrue(Path(self.state).exists())

    def test_unchanged_returns_skip_code(self):
        self.gate(str(self.f))
        code, out, _ = self.gate(str(self.f))
        self.assertEqual(code, 10)
        self.assertIn("unchanged", out)

    def test_modified_file_is_changed_again(self):
        self.gate(str(self.f))
        self.f.write_text("hello world\n", encoding="utf-8")
        code, out, _ = self.gate(str(self.f))
        self.assertEqual(code, 0)
        self.assertIn("changed", out)
        self.assertEqual(self.gate(str(self.f))[0], 10)

    def test_custom_skip_code(self):
        self.gate(str(self.f))
        self.assertEqual(self.gate("--skip-code", "99", str(self.f))[0], 99)

    def test_invalid_skip_codes(self):
        for bad in ("0", "2", "200", "-1"):
            code, _, err = self.gate("--skip-code", bad, str(self.f))
            self.assertEqual(code, 2, bad)
            self.assertIn("skip-code", err)

    def test_keys_are_independent(self):
        self.gate("--key", "a", str(self.f))
        code, out, _ = self.gate("--key", "b", str(self.f))
        self.assertEqual(code, 0)
        self.assertIn("first-run", out)
        self.assertEqual(self.gate("--key", "a", str(self.f))[0], 10)

    def test_peek_does_not_record(self):
        code, _, _ = self.gate("--peek", str(self.f))
        self.assertEqual(code, 0)
        self.assertFalse(Path(self.state).exists())
        self.assertIn("first-run", self.gate(str(self.f))[1])

    def test_peek_after_change_keeps_old_hash(self):
        self.gate(str(self.f))
        self.f.write_text("new\n", encoding="utf-8")
        self.assertEqual(self.gate("--peek", str(self.f))[0], 0)
        self.assertEqual(self.gate(str(self.f))[0], 0)
        self.assertEqual(self.gate(str(self.f))[0], 10)

    def test_reset_forgets_key(self):
        self.gate(str(self.f))
        code, out, _ = self.gate("--reset")
        self.assertEqual(code, 0)
        self.assertIn("removed", out)
        self.assertIn("first-run", self.gate(str(self.f))[1])

    def test_directory_tree_detects_nested_change(self):
        sub = self.dir / "tree" / "nested"
        sub.mkdir(parents=True)
        (sub / "a.txt").write_text("1", encoding="utf-8")
        d = str(self.dir / "tree")
        self.assertEqual(self.gate(d)[0], 0)
        self.assertEqual(self.gate(d)[0], 10)
        (sub / "a.txt").write_text("2", encoding="utf-8")
        self.assertEqual(self.gate(d)[0], 0)

    def test_directory_ignores_pycache(self):
        d = self.dir / "tree"
        d.mkdir()
        (d / "a.txt").write_text("1", encoding="utf-8")
        self.gate(str(d))
        (d / "__pycache__").mkdir()
        (d / "__pycache__" / "x.pyc").write_bytes(b"junk")
        self.assertEqual(self.gate(str(d))[0], 10)

    def test_multiple_files_order_independent(self):
        g = self.dir / "b.txt"
        g.write_text("b", encoding="utf-8")
        self.gate(str(self.f), str(g))
        self.assertEqual(self.gate(str(g), str(self.f))[0], 10)

    def test_missing_file_is_error(self):
        code, _, err = self.gate(str(self.dir / "nope.txt"))
        self.assertEqual(code, 2)
        self.assertIn("not found", err)

    def test_no_input_is_error(self):
        code, _, err = self.gate()
        self.assertEqual(code, 2)
        self.assertIn("exactly one input", err)

    def test_stdin_mode(self):
        old = sys.stdin
        try:
            sys.stdin = io.TextIOWrapper(io.BytesIO(b"same data"))
            self.assertEqual(self.gate("--stdin")[0], 0)
            sys.stdin = io.TextIOWrapper(io.BytesIO(b"same data"))
            self.assertEqual(self.gate("--stdin")[0], 10)
            sys.stdin = io.TextIOWrapper(io.BytesIO(b"other data"))
            self.assertEqual(self.gate("--stdin")[0], 0)
        finally:
            sys.stdin = old

    def test_command_output(self):
        self.assertEqual(self.gate("--", sys.executable, "-c", "print('v1')")[0], 0)
        self.assertEqual(self.gate("--", sys.executable, "-c", "print('v1')")[0], 10)
        self.assertEqual(self.gate("--", sys.executable, "-c", "print('v2')")[0], 0)

    def test_command_return_code_counts_as_change(self):
        self.gate("--", sys.executable, "-c", "pass")
        code = self.gate("--", sys.executable, "-c", "import sys; sys.exit(3)")[0]
        self.assertEqual(code, 0)

    def test_command_not_found(self):
        code, _, err = self.gate("--", "definitely-not-a-command-xyz")
        self.assertEqual(code, 2)
        self.assertIn("command not found", err)

    def test_empty_command(self):
        code, _, err = self.gate("--")
        self.assertEqual(code, 2)
        self.assertIn("no command", err)

    def test_command_timeout(self):
        code, _, err = self.gate("--timeout", "0.2", "--", sys.executable, "-c", "import time; time.sleep(5)")
        self.assertEqual(code, 2)
        self.assertIn("timed out", err)

    def test_corrupt_state_is_error(self):
        Path(self.state).write_text("{not json", encoding="utf-8")
        code, _, err = self.gate(str(self.f))
        self.assertEqual(code, 2)
        self.assertIn("state file", err)

    def test_json_output(self):
        code, out, _ = self.gate("--json", str(self.f))
        data = json.loads(out)
        self.assertEqual(data["status"], "first-run")
        self.assertEqual(data["exit_code"], 0)
        self.assertEqual(len(data["sha256"]), 64)

    def test_quiet_prints_nothing(self):
        code, out, err = self.gate("--quiet", str(self.f))
        self.assertEqual((code, out, err), (0, "", ""))


if __name__ == "__main__":
    unittest.main()
