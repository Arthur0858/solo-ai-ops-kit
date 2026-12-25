# Solo AI Ops Kit

**Zero-dependency pre-checks and cron guards for solo AI builders.**

[繁體中文說明](README.zh-TW.md)

If you run AI agents or scheduled scripts on your own, a lot of quota and time
goes to runs that had nothing new to look at, jobs that all start in the same
minute, prompts that repeat themselves, and logs that repeat the same warning
thousands of times. Solo AI Ops Kit is four small command-line tools that check
for these problems before you spend anything on them.

- **Zero dependencies.** Python 3.10+ standard library only. No `pip install`.
- **Offline.** Nothing is sent over the network by the tools themselves.
- **Read-only by default.** The only file written is the small state file used by `change_gate.py`.
- **Script friendly.** Clear exit codes, `--json` output on every tool.

## The four tools

| Tool | What it checks | Typical use |
| --- | --- | --- |
| [`tools/change_gate.py`](tools/change_gate.py) | Hashes files, a directory, stdin, or a command's output and compares it with the previous run. Exits `10` when nothing changed. | Skip a scheduled AI run when its inputs are unchanged. |
| [`tools/cron_collision_audit.py`](tools/cron_collision_audit.py) | Parses a standard 5-field crontab and finds minutes where two or more jobs start, plus clock hours that are busier than usual. | Spread out cron jobs that compete for CPU, rate limits, or API quota. |
| [`tools/prompt_audit_cli.py`](tools/prompt_audit_cli.py) | Reports duplicated paragraphs and lines, blank-line runs, trailing whitespace, repeated punctuation, separator lines, and an estimated token range. | Trim prompts before sending them. |
| [`tools/log_noise_summary.py`](tools/log_noise_summary.py) | Groups log lines that differ only by timestamps, numbers, or ids, and lists repeated warnings and errors. | Decide which log messages to reduce or rate-limit. |

## 30-second quick start

```bash
git clone https://github.com/Arthur0858/solo-ai-ops-kit.git
cd solo-ai-ops-kit

# 1. Skip work when inputs did not change
python3 tools/change_gate.py --key inbox data/inbox.csv
echo "exit code: $?"     # 0 = changed or first run, 10 = unchanged

# 2. Find cron jobs that start together
crontab -l | python3 tools/cron_collision_audit.py -

# 3. Check a prompt for repetition and estimate its size
python3 tools/prompt_audit_cli.py prompt.txt

# 4. See which log lines repeat the most
python3 tools/log_noise_summary.py app.log --top 10
```

## How it fits together

```mermaid
flowchart LR
    A[Cron / scheduler fires] --> B{change_gate.py<br/>inputs changed?}
    B -- "exit 10: unchanged" --> S[Skip run<br/>no quota spent]
    B -- "exit 0: changed" --> C[prompt_audit_cli.py<br/>trim repeated text]
    C --> D[AI agent or script runs]
    D --> E[Logs]
    E --> F[log_noise_summary.py<br/>find repeated warnings]
    G[crontab] --> H[cron_collision_audit.py<br/>same-minute collisions<br/>and peak hours]
    H --> A
    F -. reduce noise .-> G
```

## Tool details

### `change_gate.py`

```bash
python3 tools/change_gate.py --key reports reports/        # directory tree
python3 tools/change_gate.py --key feed --stdin < feed.txt    # stdin
python3 tools/change_gate.py --key site -- curl -s https://example.com/feed.xml
python3 tools/change_gate.py --key reports --peek reports/ # compare, do not record
python3 tools/change_gate.py --key reports --reset           # forget stored hash
```

Exit codes: `0` changed or first run, `10` unchanged (change with `--skip-code`), `2` error.

Use it in cron:

```cron
*/30 * * * * cd /path/to/project && (python3 tools/change_gate.py --key inbox --quiet data/inbox.csv; [ $? -eq 0 ] && ./run_agent.sh)
```

Notes:

- Each `--key` keeps its own hash in the state file (default `.change-gate.json`).
- For commands, the exit status of the command is part of the hash, so a command that starts failing counts as a change. Add `--include-stderr` to hash stderr too.
- Directory scans skip `.git`, `__pycache__`, `.venv`, and `node_modules`.

### `cron_collision_audit.py`

```bash
python3 tools/cron_collision_audit.py /etc/crontab --days 31
crontab -l | python3 tools/cron_collision_audit.py - --json
crontab -l | python3 tools/cron_collision_audit.py - --fail-on-collision   # exit 1 if collisions exist
```

Supported syntax: `*`, lists, ranges, steps (`*/5`, `1-10/2`), month and weekday names (`JAN`, `MON-FRI`), and the `@daily`, `@hourly`, `@weekly`, `@monthly`, `@yearly` shortcuts. Environment lines, comments, and `@reboot` are skipped. Day-of-month / day-of-week follow Vixie cron: when both are restricted, either match is enough.

The tool looks at start times only. It does not know how long each job runs.

### `prompt_audit_cli.py`

```bash
python3 tools/prompt_audit_cli.py prompt.txt --json
cat prompt.txt | python3 tools/prompt_audit_cli.py - --fail-on high   # exit 1 if noise level is high
```

The token range is a rough heuristic (CJK characters and other characters are weighted differently). It is not a tokenizer, and real counts differ by model.

### `log_noise_summary.py`

```bash
python3 tools/log_noise_summary.py app.log worker.log --top 20
journalctl -u my-service --since today | python3 tools/log_noise_summary.py - --json
```

Lines are grouped after masking ISO and syslog timestamps, dates, times, UUIDs, hex ids, quoted strings, and numbers.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

CI runs the same command on Python 3.10, 3.11, and 3.12.

## Related lists

- [Awesome Solo AI Ops](AWESOME_SOLO_AI_OPS.md): a short list of established open-source projects for low-cost automation and self-hosted AI.

## Contributing

Bug reports and small pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). Please keep the tools standard-library only.

## License

[MIT](LICENSE) © 2026 Arthur Chan / Xiaobu Studio

---

Built by [Xiaobu Studio](https://xiaobu-studio.pages.dev/), a small studio run from Taiwan.
If you prefer clicking to typing, the same ideas are available as free browser tools:
[free tools](https://xiaobu-studio.pages.dev/tools/) · [free checklist](https://xiaobu-studio.pages.dev/free-checklist/)
