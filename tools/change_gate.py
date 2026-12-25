#!/usr/bin/env python3
"""change_gate.py - skip scheduled work when nothing changed.

Hashes files, a directory tree, stdin, or the output of a command, and compares
the hash with the one stored from the previous run. If nothing changed, the
gate exits with a dedicated "skip" code so a cron job or AI agent can stop
before doing expensive work.

Exit codes:
  0   changed (or first run)  -> do the work
  10  unchanged               -> skip the work (configurable with --skip-code)
  2   usage or input error

Only the Python standard library is used.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

__version__ = "1.0.0"

EXIT_CHANGED = 0
EXIT_ERROR = 2
DEFAULT_SKIP_CODE = 10
DEFAULT_STATE = ".change-gate.json"
STATE_VERSION = 1
CHUNK = 1 << 16

IGNORED_DIRS = {".git", "__pycache__", ".venv", "node_modules"}


class GateError(Exception):
    """Input problem that should end with exit code 2."""


def _hash_stream(hasher: "hashlib._Hash", stream) -> None:
    while True:
        chunk = stream.read(CHUNK)
        if not chunk:
            break
        hasher.update(chunk)


def hash_files(paths: list[str]) -> tuple[str, dict]:
    """Hash a list of files/directories. Order of the arguments does not matter."""
    entries: list[tuple[str, str]] = []
    missing: list[str] = []
    for raw in paths:
        p = Path(raw)
        if not p.exists():
            missing.append(raw)
            continue
        if p.is_dir():
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
                for name in sorted(files):
                    fp = Path(root) / name
                    if fp.is_symlink() or not fp.is_file():
                        continue
                    entries.append((fp.as_posix(), _file_digest(fp)))
        elif p.is_file():
            entries.append((p.as_posix(), _file_digest(p)))
        else:
            raise GateError(f"not a regular file or directory: {raw}")
    if missing:
        raise GateError("path not found: " + ", ".join(missing))
    entries.sort()
    h = hashlib.sha256()
    for name, digest in entries:
        h.update(name.encode("utf-8", "surrogateescape"))
        h.update(b"\0")
        h.update(digest.encode("ascii"))
        h.update(b"\n")
    return h.hexdigest(), {"files": len(entries)}


def _file_digest(path: Path) -> str:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            _hash_stream(h, fh)
    except OSError as exc:
        raise GateError(f"cannot read {path}: {exc.strerror}") from exc
    return h.hexdigest()


def hash_stdin() -> tuple[str, dict]:
    h = hashlib.sha256()
    data = sys.stdin.buffer.read()
    h.update(data)
    return h.hexdigest(), {"bytes": len(data)}


def hash_command(cmd: list[str], include_stderr: bool, timeout: float | None) -> tuple[str, dict]:
    if not cmd:
        raise GateError("no command given after --")
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE if include_stderr else subprocess.DEVNULL,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise GateError(f"command not found: {cmd[0]}") from exc
    except PermissionError as exc:
        raise GateError(f"command not executable: {cmd[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise GateError(f"command timed out after {timeout}s: {cmd[0]}") from exc
    h = hashlib.sha256()
    h.update(b"rc=" + str(proc.returncode).encode("ascii") + b"\n")
    h.update(proc.stdout)
    if include_stderr and proc.stderr:
        h.update(b"\n--stderr--\n")
        h.update(proc.stderr)
    return h.hexdigest(), {"returncode": proc.returncode, "bytes": len(proc.stdout)}


def load_state(path: Path) -> dict:
    if not path.exists():
        return {"version": STATE_VERSION, "entries": {}}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise GateError(f"state file is unreadable or corrupt: {path} ({exc})") from exc
    if not isinstance(data, dict) or not isinstance(data.get("entries"), dict):
        raise GateError(f"state file has an unexpected format: {path}")
    return data


def save_state(path: Path, data: dict) -> None:
    parent = path.parent if str(path.parent) else Path(".")
    try:
        parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".change-gate-", dir=str(parent))
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, path)
    except OSError as exc:
        raise GateError(f"cannot write state file {path}: {exc.strerror}") from exc


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="change_gate.py",
        description="Exit 0 when inputs changed since the last run, or a skip code "
        f"(default {DEFAULT_SKIP_CODE}) when they did not. Standard library only.",
        epilog="Examples:\n"
        "  change_gate.py --key inbox files/inbox.csv\n"
        "  change_gate.py --key feed --stdin < feed.txt\n"
        "  change_gate.py --key site -- curl -s https://example.com/feed.xml\n"
        "  change_gate.py --key inbox --peek files/   # compare without recording",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--key", default="default", help="name of this check in the state file (default: default)")
    p.add_argument("--state", default=DEFAULT_STATE, help=f"state file path (default: {DEFAULT_STATE})")
    p.add_argument("--stdin", action="store_true", help="hash data read from standard input")
    p.add_argument("--peek", action="store_true", help="compare only; do not record the new hash")
    p.add_argument("--reset", action="store_true", help="forget the stored hash for --key, then exit")
    p.add_argument("--include-stderr", action="store_true", help="also hash stderr of the command")
    p.add_argument("--timeout", type=float, default=None, help="seconds before the command is killed")
    p.add_argument(
        "--skip-code",
        type=int,
        default=DEFAULT_SKIP_CODE,
        help=f"exit code used for 'unchanged' (default {DEFAULT_SKIP_CODE}; must not be 0 or 2)",
    )
    p.add_argument("--json", action="store_true", help="print a JSON result")
    p.add_argument("--quiet", "-q", action="store_true", help="print nothing; rely on the exit code")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("inputs", nargs="*", help="files/directories, or a command after --")
    return p


def _emit(args, payload: dict, text: str) -> None:
    if args.quiet:
        return
    if args.json:
        print(json.dumps(payload, sort_keys=True))
    else:
        print(text)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    command: list[str] | None = None
    if "--" in argv:
        idx = argv.index("--")
        command = argv[idx + 1 :]
        argv = argv[:idx]
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.skip_code in (EXIT_CHANGED, EXIT_ERROR) or not (1 <= args.skip_code <= 125):
            raise GateError("--skip-code must be between 1 and 125, and not 2")
        state_path = Path(args.state)

        if args.reset:
            state = load_state(state_path)
            existed = state["entries"].pop(args.key, None) is not None
            save_state(state_path, state)
            _emit(args, {"key": args.key, "reset": existed}, f"reset {args.key}: {'removed' if existed else 'nothing stored'}")
            return EXIT_CHANGED

        modes = sum([bool(args.inputs), bool(args.stdin), command is not None])
        if modes != 1:
            raise GateError("choose exactly one input: files/directories, --stdin, or a command after --")

        if args.stdin:
            digest, meta = hash_stdin()
            source = "stdin"
        elif command is not None:
            digest, meta = hash_command(command, args.include_stderr, args.timeout)
            source = "command"
        else:
            digest, meta = hash_files(args.inputs)
            source = "files"

        state = load_state(state_path)
        previous = state["entries"].get(args.key)
        previous_hash = previous.get("sha256") if isinstance(previous, dict) else None
        if previous_hash is None:
            status = "first-run"
        elif previous_hash == digest:
            status = "unchanged"
        else:
            status = "changed"

        recorded = False
        if status != "unchanged" and not args.peek:
            state["entries"][args.key] = {
                "sha256": digest,
                "source": source,
                "updated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            }
            save_state(state_path, state)
            recorded = True

        code = args.skip_code if status == "unchanged" else EXIT_CHANGED
        payload = {
            "key": args.key,
            "status": status,
            "sha256": digest,
            "previous_sha256": previous_hash,
            "recorded": recorded,
            "exit_code": code,
            **meta,
        }
        _emit(args, payload, f"{status}: {args.key} ({digest[:12]}) -> exit {code}")
        return code
    except GateError as exc:
        print(f"change_gate.py: error: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
