# Awesome Solo AI Ops

A short, curated list of established open-source projects and free tools that help a solo builder run automation and AI work at low or no cost. It favours tools you can self-host or run locally, and it avoids rankings and superlatives.

[Back to README](README.md) · [繁體中文說明](README.zh-TW.md)

## Contents

- [Workflow automation](#workflow-automation)
- [Scheduling and monitoring](#scheduling-and-monitoring)
- [Change and content watching](#change-and-content-watching)
- [Local and self-hosted AI](#local-and-self-hosted-ai)
- [Data and text processing](#data-and-text-processing)
- [Free browser tools from Xiaobu Studio](#free-browser-tools-from-xiaobu-studio)
- [This repository](#this-repository)

## Workflow automation

- [n8n](https://github.com/n8n-io/n8n) - Workflow automation platform with a visual editor and code nodes. Check its license terms before commercial use.
- [Node-RED](https://github.com/node-red/node-red) - Flow-based programming tool, often used on small servers and single-board computers.
- [Huginn](https://github.com/huginn/huginn) - Self-hosted agents that watch sources and act on events.
- [Activepieces](https://github.com/activepieces/activepieces) - Open-source workflow automation with a no-code builder.
- [Windmill](https://github.com/windmill-labs/windmill) - Turns scripts in several languages into workflows, apps, and scheduled jobs.

## Scheduling and monitoring

- [cron](https://crontab.guru/) - The standard Unix scheduler. crontab.guru helps read and write cron expressions.
- [Healthchecks](https://github.com/Healthchecks/healthchecks) - Cron job monitoring: jobs ping a URL, and you get alerted when a ping is missing.
- [Uptime Kuma](https://github.com/louislam/uptime-kuma) - Self-hosted uptime monitoring with notifications.

## Change and content watching

- [changedetection.io](https://github.com/dgtlmoon/changedetection.io) - Self-hosted website change detection and notification.

## Local and self-hosted AI

- [Ollama](https://github.com/ollama/ollama) - Run open-weight language models locally.
- [llama.cpp](https://github.com/ggml-org/llama.cpp) - LLM inference in C/C++ with minimal setup.
- [LiteLLM](https://github.com/BerriAI/litellm) - Call many LLM APIs through one interface, with proxy features such as budgets and rate limits.
- [LLM](https://github.com/simonw/llm) - Command-line tool for working with language models.

## Data and text processing

- [Python standard library](https://docs.python.org/3/library/) - Enough for many small automation scripts without installing packages.
- [SQLite](https://sqlite.org/) - Serverless SQL database stored in a single file.
- [DuckDB](https://github.com/duckdb/duckdb) - In-process analytical database, handy for querying CSV, JSON, and Parquet files.
- [Datasette](https://github.com/simonw/datasette) - Explore and publish SQLite databases.
- [jq](https://github.com/jqlang/jq) - Command-line JSON processor.
- [ripgrep](https://github.com/BurntSushi/ripgrep) - Fast recursive text search.
- [ShellCheck](https://www.shellcheck.net/) - Finds bugs in shell scripts.

## Free browser tools from Xiaobu Studio

These run in the browser and are free to use:

- [AI energy and free-quota budget calculator](https://xiaobu-studio.pages.dev/tools/ai-energy-budget/) - Plan how to spread work across free quotas.
- [Prompt and workflow signal-to-noise checker](https://xiaobu-studio.pages.dev/tools/snr-prompt-audit/) - Browser version of prompt noise checking.
- [Solo AI tool cost check](https://xiaobu-studio.pages.dev/tools/solo-stack-cost-pokayoke/) - Review a solo tool stack for avoidable costs.
- [Automation stack planner](https://xiaobu-studio.pages.dev/tools/automation-guild-planner/) - Plan a small automation stack (available in three languages).
- [All free tools](https://xiaobu-studio.pages.dev/tools/)
- [Comparisons of free automation options](https://xiaobu-studio.pages.dev/compare/)
- [Free checklist](https://xiaobu-studio.pages.dev/free-checklist/)

## This repository

- [change_gate.py](tools/change_gate.py) - Skip scheduled work when inputs have not changed.
- [cron_collision_audit.py](tools/cron_collision_audit.py) - Find cron jobs that start in the same minute.
- [prompt_audit_cli.py](tools/prompt_audit_cli.py) - Offline prompt noise and duplication check.
- [log_noise_summary.py](tools/log_noise_summary.py) - Summarize repeated log lines and warnings.

## Contributing

Suggestions are welcome if the project is open source or free to use, actively maintained, and useful to solo builders. Please open an issue or pull request with a one-line description.
