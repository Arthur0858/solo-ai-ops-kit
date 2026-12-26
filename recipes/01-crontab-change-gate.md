# Recipe 01: Wrap Crontab AI Jobs with `change_gate`

**Problem:** An hourly AI summarizer runs 24 times a day even when the source folder or feed only changes twice. That is 22 idle API calls wasted every day.

## Copy-paste crontab pattern

```cron
# Run at minute 17 (avoiding :00 collisions), skip if ./inputs/ did not change
17 * * * * solo-ai-ops gate --state ~/.cache/digest.gate.json /srv/work/inputs/ && /srv/work/run_ai_digest.sh
```

Or without installing the package (direct script invocation):

```cron
17 * * * * python3 /opt/solo-ai-ops-kit/tools/change_gate.py --state ~/.cache/digest.gate.json /srv/work/inputs/ && /srv/work/run_ai_digest.sh
```

## Gate on a command's stdout (e.g., an RSS feed or git log)

```bash
solo-ai-ops gate \
  --state ~/.cache/feed.gate.json \
  --cmd -- curl -fsSL https://example.com/feed.xml \
  && ./summarize_feed.py
```

**Exit codes:**
- `0` — Input changed (state updated) -> downstream AI script runs.
- `10` — Input unchanged -> `&&` short-circuits; zero tokens spent.
- `2` — Error (missing file, failed command) -> downstream script does not run.
