<p align="center">
  <img src="assets/banner.svg" alt="Solo AI Ops Kit — Zero-dependency Poka-Yoke pre-checks for solo AI builders" width="100%">
</p>

<p align="center">
  <strong>Zero-dependency Poka-Yoke (mistake-proofing) pre-checks, cron guards, and offline Japanese-style HTML health reports for solo AI builders.</strong>
</p>

<p align="center">
  <a href="README.zh-TW.md">繁體中文說明</a> ·
  <a href="https://xiaobu-studio.pages.dev/tools/">Free Browser Tools (Xiaobu Studio)</a> ·
  <a href="https://xiaobu-studio.pages.dev/free-checklist/">Free Solo AI Checklist</a> ·
  <a href="recipes/README.md">Copy-Paste Recipes</a> ·
  <a href="AWESOME_SOLO_AI_OPS.md">Curated Resource List</a>
</p>

---

## Why this exists

Most LLM ops tools act **during** or **after** you spend quota—and demand Docker, databases, or external APIs.

For solo builders on a laptop or small VPS, most wasted quota leaks **before** any API call:

1. **Idle cron runs** that fire every hour even when the input files or feed did not change.
2. **Colliding schedules** where multiple jobs start at `:00` and trip provider rate limits (`429`).
3. **Noisy prompts** with duplicated rules, repeated paragraphs, and decorative dividers.
4. **Chatty logs** where heartbeats and retry storms bury real failures.

**Solo AI Ops Kit** catches all four **offline, in seconds, using only the Python 3.10+ standard library**.

- **Zero dependencies:** No `pip install` required; optional `pyproject.toml` supports `pipx` / `uvx` / `pip install -e .`.
- **100% offline & private:** Your crontab, prompts, and logs never leave your machine.
- **Poka-Yoke Health Score + Offline HTML Report:** One command produces a transparent 0–100 score and a single-file Washi-paper (`#f8f6f1`) & forest-green (`#3d6b5e`) interactive HTML report with zero external CDNs or tracking.
- **Backward compatible:** Use the unified `solo-ai-ops` CLI, `python3 -m solo_ai_ops`, or any of the four standalone `tools/*.py` scripts directly.

---

## 5-Second Demo (No Setup Needed)

Clone and run the bundled sample workspace right away:

```bash
git clone https://github.com/Arthur0858/solo-ai-ops-kit.git
cd solo-ai-ops-kit
python3 -m solo_ai_ops demo --html demo-report.html
```

Actual terminal output:

```text
=== Solo AI Ops Doctor (Poka-Yoke Health Audit) ===
Score : 30/100  Grade D  [#######-----------------]
Status: High bleed risk — apply stop-bleeding guards before scaling
Scope : cron, prompts, logs

[CRON]   jobs=5 | starts=861 (7d) | collision_mins=175 (max 4/min) | ungated_ai=4
[PROMPT] files=2 | est_tokens=101-171 | high_noise=1 | dup_paragraphs=1
[LOGS]   files=1 | content_lines=13 | repetition=92.3% | repeated_warnings=1

Score deductions:
  -22 pts [cron  ] 175 collision minute(s) detected (up to 4 jobs in the same minute).
  -14 pts [cron  ] 4 likely AI/automation cron job(s) run without a change_gate or flock guard.
  - 8 pts [prompt] 1 prompt file(s) flagged as high noise.
  - 5 pts [prompt] 1 repeated prompt paragraph(s) across scanned files.
  -15 pts [log   ] Log repetition ratio is 92.3% (>= 70%), indicating noisy loops or chatty heartbeats.
  - 6 pts [log   ] 1 repeated warning/error template(s); top pattern fired 5x.

Stop-bleeding actions (priority order):
  1. [HIGH  ][cron] Stagger 175 colliding cron minute(s) (peak 4 concurrent jobs)
     -> Move jobs off :00/:30 to prime-offset minutes (e.g. :07, :19, :37) to avoid API rate-limit spikes and CPU contention.
     $ solo-ai-ops cron examples/sample-workspace/crontab.txt --days 7
  2. [HIGH  ][cron] Wrap 4 ungated AI job(s) with change_gate
     -> Example ungated job: `/usr/local/bin/python3 /srv/bots/daily_ai_digest.py`. Skipping unchanged inputs stops idle token burn.
     $ solo-ai-ops gate --state ~/.cache/job.state.json ./inputs/ && ./your-ai-job.sh
  3. [HIGH  ][log] Rate-limit repetitive log spam (92.3% repeated lines)
     -> Collapse heartbeat messages or deduplicate identical retry lines so real incidents stay visible.
     $ solo-ai-ops logs examples/sample-workspace/logs/agent-worker.log --top 10
  4. [HIGH  ][log] Stop repeated warning/error burst (5x occurrences)
     -> Top template: <ts> WARN provider=openai status=<n> retry_after_sec=<n> req_id=<n>
     $ solo-ai-ops logs examples/sample-workspace/logs/agent-worker.log --top 5
  5. [HIGH  ][prompt] Trim high-noise prompt(s), starting with daily-digest.md (8 noise pts)
     -> Remove repeated paragraphs; one copy carries the same instruction. Collapse runs of blank lines to a single blank line.
     $ solo-ai-ops prompt examples/sample-workspace/prompts/daily-digest.md

Demo HTML report written to: demo-report.html
```

Open `demo-report.html` in any browser (even offline) to filter findings by category, inspect the 24-hour cron load chart, and copy fix commands with one click.

---

## Install & Run Options

| Way to run | Command |
| --- | --- |
| Zero install (from repo) | `python3 -m solo_ai_ops doctor --crontab ./crontab.txt --prompts ./prompts/ --logs ./logs/ --html report.html` |
| Editable install (`solo-ai-ops` CLI) | `pip install -e .` then `solo-ai-ops --help` |
| Standalone single-file scripts | `python3 tools/change_gate.py`, `tools/cron_collision_audit.py`, `tools/prompt_audit_cli.py`, `tools/log_noise_summary.py` |

---

## Commands & Tools

| Subcommand | Standalone Script | What it does |
| --- | --- | --- |
| `solo-ai-ops doctor` | `solo_ai_ops/doctor.py` | Integrated Poka-Yoke audit across crontab, prompts, and logs; outputs 0–100 score, `--json`, `--html`, and `--fail-under` CI gate (exit `11`). |
| `solo-ai-ops demo` | `solo_ai_ops/demo.py` | Runs `doctor` on the bundled sample workspace in 5 seconds. |
| `solo-ai-ops gate` | [`tools/change_gate.py`](tools/change_gate.py) | Hashes files, a directory, stdin, or a command's stdout and compares with the previous run. Exits `10` when unchanged. |
| `solo-ai-ops cron` | [`tools/cron_collision_audit.py`](tools/cron_collision_audit.py) | Parses a standard 5-field crontab and finds colliding minutes and busy clock hours. |
| `solo-ai-ops prompt` | [`tools/prompt_audit_cli.py`](tools/prompt_audit_cli.py) | Detects duplicate paragraphs/lines, blank runs, trailing whitespace, separators, and estimates token range. |
| `solo-ai-ops logs` | [`tools/log_noise_summary.py`](tools/log_noise_summary.py) | Normalizes timestamps/IDs/numbers to group repetitive log lines and repeated warning/error bursts. |

---

## Honest Architectural Trade-offs

We are not trying to replace production LLM gateways or distributed schedulers. Choose the right tool for your stage:

| Category | Typical Heavyweight Approach | Solo AI Ops Kit (This Repo) |
| --- | --- | --- |
| **When it acts** | Runtime proxy / post-run alerting | **Pre-flight & Poka-Yoke** (before quota is spent) |
| **Infrastructure** | Docker, Redis/PostgreSQL, Web server, or SaaS | **None** — Python 3.10+ stdlib only |
| **Data privacy** | Prompts/logs routed through proxy or cloud | **100% local & offline** (zero network calls) |
| **Prompt hygiene** | LLM-based evals or PyTorch compression models | **Deterministic static heuristics** (runs in milliseconds) |
| **Best for** | Multi-team production gateways & enterprise billing | **Solo builders, indie hackers, local cron/agent rigs** |

---

## Copy-Paste Recipes

See [`recipes/README.md`](recipes/README.md) for ready-to-use templates:
- [01 — Wrap crontab AI jobs with `change_gate`](recipes/01-crontab-change-gate.md)
- [02 — Pre-run prompt audit gate](recipes/02-pre-run-prompt-audit.md)
- [03 — Weekly log diet](recipes/03-weekly-log-diet.md)
- [04 — Pre-deploy `doctor` gate in CI](recipes/04-pre-deploy-doctor-ci.md)

---

## Related Free Tools & Resources

- **Free browser-based tools (no install):** [Xiaobu Studio Free Tools](https://xiaobu-studio.pages.dev/tools/) — quick online calculators and prompt hygiene utilities.
- **Free checklist:** [Solo AI Automation Pre-Flight Checklist](https://xiaobu-studio.pages.dev/free-checklist/).
- **Curated directory:** [`AWESOME_SOLO_AI_OPS.md`](AWESOME_SOLO_AI_OPS.md) — verified open-source and free-tier tools for solo AI operations.

## Testing & Contributing

```bash
python3 -m unittest discover -s tests -v
```

Contributions are welcome — see [`CONTRIBUTING.md`](CONTRIBUTING.md). Licensed under the [MIT License](LICENSE).


## GitHub Action & pre-commit (3-Line Ecosystem Integration — New in v1.3.0)

Embed Poka-Yoke audits automatically into every PR and local commit with zero manual setup:

```yaml
# .github/workflows/solo-ai-ops.yml (or generate via: solo-ai-ops init --all --write)
- uses: Arthur0858/solo-ai-ops-kit@v1.3.0
  with:
    root: "."
    fail-under: "70"
    write-summary: "true"
```

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/Arthur0858/solo-ai-ops-kit
    rev: v1.3.0
    hooks:
      - id: solo-ai-ops-prompt-audit
      - id: solo-ai-ops-cron-audit
```

Need a GitHub Step Summary Markdown card locally? Run `solo-ai-ops doctor --auto --format github-summary`.
