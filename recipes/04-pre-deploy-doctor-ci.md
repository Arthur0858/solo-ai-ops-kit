# Recipe 04: Pre-Deploy Poka-Yoke Doctor Gate (Local + GitHub Actions)

**Problem:** You want one command that checks your crontab, prompt templates, and recent worker logs together, produces a shareable offline HTML report, and blocks deploys if the health score drops too low.

## Local one-liner

```bash
solo-ai-ops doctor \
  --crontab ./ops/crontab.txt \
  --prompts ./prompts/ \
  --logs ./logs/ \
  --html ./reports/poka-yoke-health.html \
  --fail-under 75
```

- Exits `0` if `health_score >= 75`.
- Exits `11` if `health_score < 75`.

## GitHub Actions snippet

```yaml
- name: Run Solo AI Ops Doctor
  run: |
    python -m solo_ai_ops doctor \
      --crontab ops/crontab.txt \
      --prompts prompts/ \
      --html poka-yoke-report.html \
      --fail-under 75
```
