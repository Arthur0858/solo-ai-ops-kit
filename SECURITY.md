# Security Policy

## Security & Privacy Commitments
`solo-ai-ops-kit` is designed from day one as a **supply-chain-minimal, zero-network, offline-first** toolkit:
- **Zero third-party dependencies**: uses Python 3 standard library only (`pyproject.toml` has no runtime dependencies).
- **Zero network requests & zero telemetry**: never phones home, never uploads prompts, crontabs, or logs.
- **Non-destructive by default**: `doctor` is strictly read-only; `fix` and `init` default to preview/separate output files and never overwrite inputs without explicit flags.

## Supported Versions
| Version | Supported |
|---|---|
| 1.7.x | Yes |
| 1.6.x | Security fixes via upgrade to 1.7.x |
| < 1.6.0 | Please upgrade to the latest release |

## Reporting a Vulnerability
If you discover a security issue (for example, path traversal, unsafe file handling, or command injection in a CLI helper):
1. **Preferred**: Open a private report via GitHub Security Advisories on `Arthur0858/solo-ai-ops-kit` (**Security → Advisories → Report a vulnerability**).
2. **Alternative**: If the issue is low-risk and non-exploitable, open a GitHub Issue with minimal reproduction steps.

Please do not include private credentials, personal logs, or production secrets in reports. We aim to acknowledge reports within 72 hours and ship a verified patch with unit tests.
