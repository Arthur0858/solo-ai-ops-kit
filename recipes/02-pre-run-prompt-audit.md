# Recipe 02: Pre-Run Prompt Audit Before Publishing or Calling an LLM

**Problem:** Prompts grow organically over weeks. Copied rules, decorative `====` dividers, and repeated paragraphs quietly inflate every single API call.

## Local pre-flight check

```bash
solo-ai-ops prompt prompts/daily-digest.md
```

## Fail a script if noise level is `high`

```bash
python3 -c '
import json, subprocess, sys
out = subprocess.check_output(["solo-ai-ops", "prompt", "prompts/daily-digest.md", "--json"])
data = json.loads(out)
if data["noise_level"] == "high":
    print("Blocked: high prompt noise:", data["suggestions"])
    sys.exit(1)
print("Prompt OK. Est. tokens:", data["estimated_tokens"])
'
```
