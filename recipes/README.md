# Practical Recipes（即抄即用實戰食譜）

Copy-paste workflows designed for solo AI builders who want to stop burning API quota on idle runs, colliding schedules, noisy prompts, and chatty logs — without deploying Docker, Redis, or a cloud proxy.

| Recipe | Problem Solved | Tool Used |
| --- | --- | --- |
| [01 — Crontab Change Gate](01-crontab-change-gate.md) | Stop scheduled AI scripts from running when input files or RSS feeds have not changed. | `solo-ai-ops gate` |
| [02 — Pre-Run Prompt Audit](02-pre-run-prompt-audit.md) | Catch duplicated rules, filler separators, and bloated prompts before sending them to an LLM. | `solo-ai-ops prompt` |
| [03 — Weekly Log Diet](03-weekly-log-diet.md) | Collapse repetitive warnings and heartbeats into a compact weekly digest. | `solo-ai-ops logs` |
| [04 — Pre-Deploy Doctor Gate in CI](04-pre-deploy-doctor-ci.md) | Generate an offline HTML Poka-Yoke report and enforce a minimum health score in GitHub Actions. | `solo-ai-ops doctor` |
