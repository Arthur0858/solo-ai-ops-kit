# Contributing

Thanks for taking a look. Small, focused changes are easiest to review.

## Ground rules

- Keep the tools **standard-library only**. No `pip install` should be needed.
- Keep the tools **offline**. They should not make network requests on their own (a command you pass to `change_gate.py` is your own choice).
- Keep existing exit codes stable, and document any new ones in the README.
- Update both [README.md](README.md) and [README.zh-TW.md](README.zh-TW.md) when behaviour changes.

## Development

```bash
git clone https://github.com/Arthur0858/solo-ai-ops-kit.git
cd solo-ai-ops-kit
python3 -m unittest discover -s tests -v
```

Please add or update tests for any behaviour change, including edge cases and error inputs.

## Reporting a bug

Open an issue with:

1. The command you ran.
2. What you expected and what happened (include the exit code).
3. Your Python version (`python3 --version`) and operating system.

Please remove private data from sample prompts, logs, or crontabs before sharing them.
