<p align="center">
  <img src="assets/banner.svg" alt="Solo AI Ops Kit — Zero-dependency Poka-Yoke pre-checks for solo AI builders" width="100%">
</p>

<p align="center">
  <strong>Zero-dependency Poka-Yoke (mistake-proofing) pre-checks, cron guards, and offline Japanese-style HTML health reports for solo AI builders.</strong>
</p>

<p align="center">
  <a href="README.zh-TW.md">繁體中文說明</a> ·
  <a href="https://xiaobu-studio.pages.dev/tools/?utm_source=github&utm_medium=solo_ai_ops_kit&utm_campaign=oss_readme">Free Browser Tools (Xiaobu Studio)</a> ·
  <a href="https://xiaobu-studio.pages.dev/free-checklist/?utm_source=github&utm_medium=solo_ai_ops_kit&utm_campaign=oss_readme">Free Solo AI Checklist</a> ·
  <a href="docs/QUICKSTART.md">Quick Start walkthrough (5 min, verified outputs)</a> ·
  <a href="docs/ARCHITECTURE.md">Architecture diagram</a> ·
  <a href="recipes/README.md">Copy-Paste Recipes</a> ·
  <a href="AWESOME_SOLO_AI_OPS.md">Curated Resource List</a>
</p>

---

## Why This Exists

Most LLM ops tools act **during** or **after** you burn quota—and require Docker, databases, or cloud proxies. For solo builders on a laptop or small VPS, quota leaks **before** any API call: idle cron runs on unchanged inputs, colliding `:00` schedules tripping `429` rate limits, duplicated prompt noise, and chatty heartbeat logs hiding real failures.

**Solo AI Ops Kit** stops all four **100% offline using only the Python 3.10+ standard library** (zero `pip` dependencies, optional `pyproject.toml`), producing a transparent 0–100 Poka-Yoke Health Score and a single-file Washi-paper (`#f8f6f1`) & forest-green (`#3d6b5e`) HTML report.

---

## 5-Second Demo & Run Options

> New here? Follow the step-by-step [Quick Start](docs/QUICKSTART.md) (demo → audit → non-destructive fix → before/after compare), or see the [architecture diagram](docs/ARCHITECTURE.md).

```bash
git clone https://github.com/Arthur0858/solo-ai-ops-kit.git
cd solo-ai-ops-kit
python3 -m solo_ai_ops demo --html demo-report.html
```

<details>
<summary>View sample terminal output (Score 30/100 → 5 prioritized stop-bleeding actions)</summary>

```text
=== Solo AI Ops Doctor (Poka-Yoke Health Audit) ===
Score : 30/100  Grade D  [#######-----------------]
Status: High bleed risk — apply stop-bleeding guards before scaling
Scope : cron, prompts, logs

[CRON]   jobs=5 | starts=861 (7d) | collision_mins=175 (max 4/min) | ungated_ai=4
[PROMPT] files=2 | est_tokens=101-171 | high_noise=1 | dup_paragraphs=1
[LOGS]   files=1 | content_lines=13 | repetition=92.3% | repeated_warnings=1

Stop-bleeding actions (priority order):
  1. [HIGH][cron]   Stagger 175 colliding cron minute(s) (peak 4 concurrent jobs)
  2. [HIGH][cron]   Wrap 4 ungated AI job(s) with change_gate
  3. [HIGH][log]    Rate-limit repetitive log spam (92.3% repeated lines)
  4. [HIGH][log]    Stop repeated warning/error burst (5x occurrences)
  5. [HIGH][prompt] Trim high-noise prompt(s), starting with daily-digest.md (8 noise pts)

Demo HTML report written to: demo-report.html
```

</details>

| Mode | Command |
| --- | --- |
| Zero install (repo) | `python3 -m solo_ai_ops doctor --crontab ./crontab.txt --prompts ./prompts/ --logs ./logs/ --html report.html` |
| Editable CLI install | `pip install -e .` then `solo-ai-ops --help` |
| Standalone scripts | `python3 tools/{change_gate,cron_collision_audit,prompt_audit_cli,log_noise_summary}.py` |

---

## Commands & Tools

| Subcommand | Standalone Script | What it does |
| --- | --- | --- |
| `solo-ai-ops doctor` | `solo_ai_ops/doctor.py` | Integrated Poka-Yoke audit across crontab, prompts, and logs; outputs 0–100 score, `--json`, `--html`, `--format github-summary`, and `--fail-under` CI gate (exit `11`). |
| `solo-ai-ops demo` | `solo_ai_ops/demo.py` | Runs `doctor` on the bundled sample workspace in 5 seconds. |
| `solo-ai-ops gate` | [`tools/change_gate.py`](tools/change_gate.py) | Hashes files, a directory, stdin, or stdout vs. last run; exits `10` when unchanged. |
| `solo-ai-ops cron` | [`tools/cron_collision_audit.py`](tools/cron_collision_audit.py) | Parses standard 5-field crontab and flags colliding minutes & busy clock hours. |
| `solo-ai-ops prompt` | [`tools/prompt_audit_cli.py`](tools/prompt_audit_cli.py) | Flags duplicate paragraphs/lines, blank runs, separators, and estimates token range. |
| `solo-ai-ops logs` | [`tools/log_noise_summary.py`](tools/log_noise_summary.py) | Normalizes timestamps/IDs/numbers to group repetitive log lines & error bursts. |

---

## GitHub Action & pre-commit (v1.7.0)

```yaml
# .github/workflows/solo-ai-ops.yml (or run: solo-ai-ops init --all --write)
- uses: Arthur0858/solo-ai-ops-kit@v1.7.0
  with: { root: ".", fail-under: "70", write-summary: "true" }
```

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/Arthur0858/solo-ai-ops-kit
    rev: v1.7.0
    hooks: [{ id: solo-ai-ops-prompt-audit }, { id: solo-ai-ops-cron-audit }]
```

---

## Honest Architectural Trade-offs

| Category | Heavyweight Gateway | Solo AI Ops Kit |
| --- | --- | --- |
| **When it acts** | Runtime proxy / post-run alerts | **Pre-flight Poka-Yoke** (before quota is spent) |
| **Infrastructure** | Docker, Redis/DB, or SaaS | **None** — Python 3.10+ stdlib only |
| **Data privacy** | Routed through proxy/cloud | **100% local & offline** (zero network calls) |
| **Prompt hygiene** | LLM evals or PyTorch models | **Deterministic static heuristics** (milliseconds) |

---

## Recipes, Resources & Testing

- **Copy-paste recipes** ([`recipes/README.md`](recipes/README.md)): [01 `change_gate` crontab](recipes/01-crontab-change-gate.md) · [02 prompt audit gate](recipes/02-pre-run-prompt-audit.md) · [03 weekly log diet](recipes/03-weekly-log-diet.md) · [04 CI `doctor` gate](recipes/04-pre-deploy-doctor-ci.md)
- **Free Xiaobu Studio tools:** [Browser Tools](https://xiaobu-studio.pages.dev/tools/?utm_source=github&utm_medium=solo_ai_ops_kit&utm_campaign=oss_readme) · [Solo AI Checklist](https://xiaobu-studio.pages.dev/free-checklist/?utm_source=github&utm_medium=solo_ai_ops_kit&utm_campaign=oss_readme) · [`AWESOME_SOLO_AI_OPS.md`](AWESOME_SOLO_AI_OPS.md)
- **Test & contribute:** `python3 -m unittest discover -s tests -v` · [`CONTRIBUTING.md`](CONTRIBUTING.md) · [MIT License](LICENSE)
