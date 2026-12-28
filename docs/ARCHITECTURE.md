# Architecture

[Back to README](../README.md) · [Quick Start](QUICKSTART.md)

Solo AI Ops Kit is a **pre-flight** checker: it looks at the files that decide whether an AI job runs at all (crontab, prompts, logs) **before** any model call happens. It uses only the Python standard library and makes no network calls.

## Data flow

```mermaid
flowchart LR
    subgraph Inputs["Your workspace (local files only)"]
        C["crontab.txt<br/>or system crontab"]
        P["prompts/*.md"]
        L["logs/*.log"]
        R["whole repo<br/>(--repo)"]
    end

    R --> RS["repo_scan<br/>find workflows, crontabs, prompts"]
    RS --> C
    RS --> P

    C --> CRON["cron_collision_audit<br/>colliding minutes, peak hours, ungated AI jobs"]
    P --> PA["prompt_audit_cli<br/>duplicate paragraphs, noise, token estimate"]
    L --> LN["log_noise_summary<br/>repeated lines, warning bursts"]

    CRON --> DOC["doctor<br/>0-100 Poka-Yoke Health Score"]
    PA --> DOC
    LN --> DOC

    DOC --> TXT["text report"]
    DOC --> JSON["--json snapshot"]
    DOC --> HTML["--html offline report"]
    DOC --> MD["--markdown / github-summary"]
    DOC --> SARIF["--sarif (SARIF 2.1.0)"]
    DOC --> BADGE["--badge SVG"]

    JSON --> CMP["doctor --compare<br/>before vs. after"]

    P --> FIX["fix --prompt<br/>writes a new cleaned file"]
    C --> FIXC["fix --crontab<br/>writes a new staggered file"]
    GATE["gate (change_gate)<br/>exit 10 when inputs unchanged"]
```

## Modules

| Module | Role |
| --- | --- |
| `solo_ai_ops/cli.py` | Unified `solo-ai-ops` entry point and subcommands (`doctor`, `fix`, `init`, `demo`, `gate`, `cron`, `prompt`, `logs`). |
| `solo_ai_ops/doctor.py` | Combines cron, prompt, and log findings into one 0–100 score with prioritized actions. |
| `solo_ai_ops/repo_scan.py` | `doctor --repo`: recursively finds workflows, crontabs, and prompts, then prints the Top 3 ROI fixes. |
| `tools/cron_collision_audit.py` | Parses 5-field crontabs and simulates start times to find colliding minutes. |
| `tools/prompt_audit_cli.py` | Deterministic prompt hygiene checks and token-range estimate. |
| `tools/log_noise_summary.py` | Normalizes timestamps, IDs, and numbers so repeated log lines group together. |
| `tools/change_gate.py` | Hashes inputs and exits `10` when nothing changed, so the AI job can be skipped. |
| `solo_ai_ops/fixer.py` | Non-destructive `fix` for prompts and crontabs (writes to `--out`). |
| `solo_ai_ops/compare.py` | `doctor --compare BEFORE.json AFTER.json`. |
| `solo_ai_ops/html_report.py`, `markdown_report.py`, `sarif_report.py`, `badge.py` | Report writers (offline HTML, Markdown, SARIF 2.1.0, SVG badge). |
| `solo_ai_ops/init_wizard.py` | Generates the GitHub Actions workflow and pre-commit config (dry-run by default). |

## Typical loop

```mermaid
sequenceDiagram
    participant U as You
    participant D as doctor
    participant F as fix
    participant G as gate (in crontab)
    U->>D: doctor --json > before.json
    D-->>U: score + prioritized actions
    U->>F: fix --prompt / fix --crontab --out new files
    F-->>U: cleaned prompt, staggered crontab (originals untouched)
    U->>D: doctor --json > after.json
    U->>D: doctor --compare before.json after.json
    D-->>U: score change + resolved risks
    U->>G: install reviewed crontab so unchanged inputs skip the AI job
```

## Design limits (honest)

- Prompt checks are **static heuristics**, not model-based evaluation.
- The cost estimate is a transparent formula based on the values you pass (`--cost-per-1k-tokens`, `--tokens-per-run`, `--idle-ratio`); without them it reports `N/A`.
- `fix` suggests changes; you review and install them yourself.
