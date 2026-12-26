# Recipe 03: Weekly Log Diet (Collapse Heartbeats & 429 Bursts)

**Problem:** Solo worker logs fill up with thousands of identical heartbeat or retry lines, burying the few real failures you need to fix.

## Generate a weekly plain-text summary

```bash
solo-ai-ops logs /var/log/my-ai-worker/*.log --top 10 --min-repeat 3
```

## Export structured JSON for a weekly digest script

```bash
solo-ai-ops logs /var/log/my-ai-worker/worker.log --json > /tmp/weekly-log-noise.json
```

Look at `repetition_ratio` and `repeated_warnings`:
- If `repetition_ratio >= 0.7`, rate-limit or silence routine heartbeat logs.
- If a single `WARN`/`ERROR` template fires repeatedly (e.g. HTTP 429), pair this with `solo-ai-ops cron` to stagger overlapping jobs.
