# Quick Start (about 5 minutes)

[繁體中文版 Quick Start](QUICKSTART.zh-TW.md) · [Back to README](../README.md) · [Architecture](ARCHITECTURE.md)

Everything below runs **offline** with Python 3.10+ and the standard library only. Every command and output on this page was run on the bundled `examples/sample-workspace/` (v1.7.0).

## 0. Get the code

```bash
git clone https://github.com/Arthur0858/solo-ai-ops-kit.git
cd solo-ai-ops-kit
python3 -m solo_ai_ops --version
```

Optional: `pip install -e .` gives you the `solo-ai-ops` command. Without it, use `python3 -m solo_ai_ops` exactly the same way.

## 1. See it work on the sample workspace (5 seconds)

```bash
python3 -m solo_ai_ops demo --html demo-report.html
```

Expected result: a **30/100 (Grade D)** report that lists 5 prioritized stop-bleeding actions, plus a single-file `demo-report.html` you can open in any browser.

## 2. Audit your own workspace

Point the doctor at your crontab, prompt folder, and log folder:

```bash
python3 -m solo_ai_ops doctor \
  --crontab ./crontab.txt \
  --prompts ./prompts/ \
  --logs ./logs/ \
  --html report.html
```

Or let it discover those files for you:

```bash
python3 -m solo_ai_ops doctor --auto --root .
python3 -m solo_ai_ops doctor --repo .          # recursive scan, prints Top 3 ROI fixes
```

Use `--json` to save a machine-readable snapshot (needed for step 4), and `--fail-under 70` to make CI fail when the score is below 70 (exit code `11`).

## 3. Fix without touching your originals

`fix` never overwrites the source file unless you explicitly point `--out` at it.

```bash
# Prompt: remove duplicate paragraphs, separators, and extra blank lines
python3 -m solo_ai_ops fix --prompt examples/sample-workspace/prompts/daily-digest.md \
  --out daily-digest.clean.md --diff

# Crontab: stagger colliding minutes and wrap AI jobs with change_gate
python3 -m solo_ai_ops fix --crontab examples/sample-workspace/crontab.txt \
  --out crontab.fixed.txt
```

Measured on the sample files:

| File | Before | After |
| --- | --- | --- |
| `prompts/daily-digest.md` | 406 chars, ~89 est. tokens, noise 8 (high) | 292 chars, ~64 est. tokens, noise 0 (low) — 28.1% smaller |
| `crontab.txt` | 175 collision minutes (7 days), peak 4 concurrent jobs | 0 collision minutes, 5 jobs staggered, 4 AI jobs gate-wrapped |

Review `crontab.fixed.txt` (paths, `./inputs`) before installing it with `crontab`.

## 4. Prove the improvement (before vs. after)

```bash
W=examples/sample-workspace
python3 -m solo_ai_ops doctor --crontab $W/crontab.txt --prompts $W/prompts --logs $W/logs --json > before.json

mkdir -p after/prompts
cp $W/prompts/social-reply.md after/prompts/
cp daily-digest.clean.md after/prompts/daily-digest.md

python3 -m solo_ai_ops doctor --crontab $W/crontab.txt --prompts after/prompts --logs $W/logs --json > after.json
python3 -m solo_ai_ops doctor --compare before.json after.json
```

Measured result when only the noisy prompt was cleaned:

```text
Health Score: 30/100 (D) -> 43/100 (D) [+13 pts]
Prompts:      est_tokens(mid) 136 -> 111 (saved 25) | high_noise 1 -> 0
Resolved risks (2):
  - [RESOLVED] [prompt] 1 prompt file(s) flagged as high noise.
  - [RESOLVED] [prompt] 1 repeated prompt paragraph(s) across scanned files.
```

Then apply the crontab fix from step 3 and compare again to see the cron deductions disappear.

## 5. Keep it fixed

- Copy-paste recipes: [`recipes/`](../recipes/README.md) (crontab change gate, pre-run prompt audit, weekly log diet, CI doctor gate).
- GitHub Action and pre-commit snippets: see the [README](../README.md#github-action--pre-commit-v170).
- How the pieces fit together: [Architecture](ARCHITECTURE.md).

## Free browser tools (no install)

Prefer clicking over the command line? The same checks exist as free, browser-only tools from Xiaobu Studio:

- [Prompt and workflow signal-to-noise checker](https://xiaobu-studio.pages.dev/tools/snr-prompt-audit/?utm_source=github&utm_medium=solo_ai_ops_kit&utm_campaign=oss_docs)
- [All free tools](https://xiaobu-studio.pages.dev/tools/?utm_source=github&utm_medium=solo_ai_ops_kit&utm_campaign=oss_docs)
- [Free 10-point quota self-check list](https://xiaobu-studio.pages.dev/free-checklist/?utm_source=github&utm_medium=solo_ai_ops_kit&utm_campaign=oss_docs)
