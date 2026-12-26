"""Allow running `python3 -m solo_ai_ops` without installation."""

from solo_ai_ops.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
