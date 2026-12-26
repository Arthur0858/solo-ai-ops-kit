# Changelog

All notable changes to `solo-ai-ops-kit` are documented in this file.

## [1.7.0] - 2026-12-26
### Added
- **One-command repository scanner (`solo-ai-ops doctor --repo <dir>`)**: recursively discovers `.github/workflows/*.yml` high-frequency `cron` triggers, `crontab*`/`*.cron` files, and `prompts/**/*.md` / `*prompt*.md|txt` files while skipping `.git`, `node_modules`, `.venv`, `__pycache__`, `dist`, and `build`. Outputs unified health score, scan counts, and Top 3 high-ROI stop-bleeding recommendations across `--json`, `--markdown`, `--html`, and `--sarif`.
- **Cross-platform package install smoke CI**: added `pip install --no-deps --no-build-isolation .` + `solo-ai-ops --version` + `solo-ai-ops doctor --repo .` verification across Linux, macOS, and Windows.
- **Unit tests**: added `tests/test_repo_scan_v170.py`.

## [1.6.0] - 2026-12-26
### Added
- **SARIF 2.1.0 output (`solo-ai-ops doctor --sarif <path>`)**: exports schema-compliant SARIF 2.1.0 JSON (`rules` + `results` + normalized POSIX artifact URIs) ready for `github/codeql-action/upload-sarif` and GitHub Code Scanning.
- **`SECURITY.md`**: documented vulnerability reporting process and zero-network / zero-telemetry / zero-dependency security guarantees.
- **`CHANGELOG.md`**: concise version history from `v1.0.0` through `v1.6.0`.
- **Unit & CI coverage**: added `tests/test_sarif_v160.py` and cross-platform `--sarif` smoke checks in GitHub Actions CI.

## [1.5.0] - 2026-12-26
### Added
- **Before vs. After comparison (`solo-ai-ops doctor --compare before.json after.json`)**: text, JSON, and Markdown PR/weekly-report deltas.
- **Cross-platform hardening**: Windows CRLF normalization, graceful degradation when `crontab` is unavailable, and Linux / macOS / Windows 3-platform CI matrix.

## [1.4.0] - 2026-12-26
### Added
- **Single-file offline HTML report (`--html`)** with Japanese-minimalist layout and transparent parameterized monthly idle-burn formula estimator (`--cost-per-1k-tokens`).
- Issue and PR templates (`.github/ISSUE_TEMPLATE/`, `PULL_REQUEST_TEMPLATE.md`) and streamlined bilingual README.

## [1.3.0] - 2026-12-26
### Added
- Ecosystem integration: `solo-ai-ops init` (GitHub Actions workflow & pre-commit config generator, dry-run by default), reusable GitHub Action, and SVG health badge (`--badge`).

## [1.2.0] - 2026-12-26
### Added
- Non-destructive auto-fixers (`solo-ai-ops fix --prompt` / `--crontab`), `solo-ai-ops demo` 5-second sample audit, and `--fail-under` CI gate exit code.

## [1.0.0] - 2026-12-25
### Added
- Initial zero-dependency Python toolkit: `change_gate.py`, `cron_collision_audit.py`, `prompt_audit_cli.py`, and `log_noise_summary.py`.
