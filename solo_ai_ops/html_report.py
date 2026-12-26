#!/usr/bin/env python3
"""Offline single-file Japanese-aesthetic HTML report renderer for solo-ai-ops doctor.

Palette: Washi off-white (#f8f6f1) + Forest green (#3d6b5e).
Zero external CDNs, zero external fonts, zero network requests, zero tracking.
"""

from __future__ import annotations

import html
import json


def _esc(val: object) -> str:
    return html.escape(str(val), quote=True)


def _severity_badge(sev: str) -> str:
    s = sev.lower()
    cls = {"high": "badge-high", "medium": "badge-med", "low": "badge-low"}.get(s, "badge-low")
    label = {"high": "HIGH", "medium": "MEDIUM", "low": "LOW"}.get(s, s.upper())
    return f'<span class="badge {cls}">{_esc(label)}</span>'


def _render_hour_chart(histogram: dict[str, int]) -> str:
    if not histogram:
        return ""
    max_val = max(histogram.values()) or 1
    bars = []
    for h in range(24):
        key = f"{h:02d}"
        val = histogram.get(key, 0)
        pct = round((val / max_val) * 100) if val else 0
        hot = " hot" if val >= max_val * 0.75 and val > 0 else ""
        bars.append(
            f'<div class="hbar-col" title="{key}:00 — {val} starts">'
            f'<div class="hbar-track"><div class="hbar-fill{hot}" style="height:{pct}%"></div></div>'
            f'<span class="hbar-lbl">{key}</span>'
            f"</div>"
        )
    return '<div class="hbar-chart" aria-label="24-hour cron start distribution">' + "".join(bars) + "</div>"


def _render_cron_panel(cron: dict) -> str:
    audit = cron["audit"]
    worst_rows = []
    for w in audit.get("worst_collisions", [])[:6]:
        jobs_str = ", ".join(_esc(j) for j in w["jobs"])
        worst_rows.append(
            f"<tr><td><code>{_esc(w['time'])}</code></td><td><strong>{w['count']}</strong></td><td>{jobs_str}</td></tr>"
        )
    worst_html = (
        '<table><thead><tr><th>Minute</th><th>Concurrent</th><th>Jobs</th></tr></thead><tbody>'
        + "".join(worst_rows)
        + "</tbody></table>"
        if worst_rows
        else '<p class="muted">No colliding minutes detected in this simulation window.</p>'
    )

    ungated = cron.get("ungated_ai_jobs", [])
    ungated_html = ""
    if ungated:
        items = "".join(
            f"<li><code>L{j['line']}</code> <code>{_esc(j['schedule'])}</code> — <code>{_esc(j['command'])}</code></li>"
            for j in ungated[:8]
        )
        ungated_html = f'<div class="subblock"><h4>Ungated AI / Automation Jobs ({len(ungated)})</h4><ul class="mono-list">{items}</ul></div>'

    return f"""
    <details class="panel" open>
      <summary>
        <span>Crontab Audit</span>
        <span class="pill">{cron['job_count']} jobs · {audit['collision_minutes']} collision mins</span>
      </summary>
      <div class="panel-body">
        <p class="muted">Source: <code>{_esc(cron['source'])}</code> · Window: {audit['window']['start']} ({audit['window']['days']} days) · Total starts: <strong>{audit['total_job_starts']}</strong></p>
        <h4>24-Hour Start Load</h4>
        {_render_hour_chart(audit.get('hour_histogram', {}))}
        <div class="subblock">
          <h4>Top Colliding Minutes</h4>
          {worst_html}
        </div>
        {ungated_html}
      </div>
    </details>
    """


def _render_prompts_panel(prompts: dict) -> str:
    rows = []
    for f in prompts.get("files", []):
        lvl = f["noise_level"]
        badge = _severity_badge("high" if lvl == "high" else ("medium" if lvl == "medium" else "low"))
        tok = f["estimated_tokens"]
        rows.append(
            f"<tr>"
            f"<td><code>{_esc(f['name'])}</code></td>"
            f"<td>{badge}</td>"
            f"<td>{f['noise_points']}</td>"
            f"<td>{tok['low']}–{tok['high']}</td>"
            f"<td>{f['duplicate_paragraphs']}</td>"
            f"</tr>"
        )
    table = (
        '<table><thead><tr><th>File</th><th>Noise</th><th>Points</th><th>Est. Tokens</th><th>Dup Paragraphs</th></tr></thead><tbody>'
        + "".join(rows)
        + "</tbody></table>"
        if rows
        else '<p class="muted">No prompt files matched.</p>'
    )
    tok_tot = prompts["total_estimated_tokens"]
    return f"""
    <details class="panel" open>
      <summary>
        <span>Prompt Noise Audit</span>
        <span class="pill">{prompts['file_count']} files · {tok_tot['low']}–{tok_tot['high']} est. tokens</span>
      </summary>
      <div class="panel-body">
        {table}
      </div>
    </details>
    """


def _render_logs_panel(logs: dict) -> str:
    s = logs["summary"]
    rows = []
    for p in s.get("top_patterns", [])[:8]:
        rows.append(
            f"<tr>"
            f"<td><strong>{p['count']}</strong></td>"
            f"<td>{p['share'] * 100:.1f}%</td>"
            f"<td><code>{_esc(p['pattern'])}</code></td>"
            f"</tr>"
        )
    table = (
        '<table><thead><tr><th>Count</th><th>Share</th><th>Normalized Pattern</th></tr></thead><tbody>'
        + "".join(rows)
        + "</tbody></table>"
        if rows
        else '<p class="muted">No repeated log patterns detected.</p>'
    )
    return f"""
    <details class="panel" open>
      <summary>
        <span>Log Noise Summary</span>
        <span class="pill">{s['content_lines']} lines · {s['repetition_ratio'] * 100:.1f}% repeated</span>
      </summary>
      <div class="panel-body">
        <p class="muted">Files: {logs['file_count']} · Unique patterns: {s['unique_patterns']} · Repeated warning templates: <strong>{len(s['repeated_warnings'])}</strong></p>
        {table}
      </div>
    </details>
    """


def render_doctor_html(report: dict, title: str = "Solo AI Ops Doctor — Poka-Yoke Health Report") -> str:
    """Render a self-contained offline Japanese-aesthetic HTML report."""
    score = int(report["health_score"])
    grade = _esc(report["grade"])
    verdict = _esc(report["verdict"])
    generated = _esc(report.get("generated_at", ""))
    sec = report.get("sections", {})

    # SVG ring stroke-dashoffset (circumference = 2 * pi * 42 ~= 263.89)
    circ = 263.89
    offset = round(circ * (1 - max(0, min(100, score)) / 100), 2)
    ring_color = "#3d6b5e" if score >= 75 else ("#c07a28" if score >= 55 else "#b84a39")

    # Summary KPI cards
    kpis = []
    if "cron" in sec:
        c = sec["cron"]
        kpis.append(
            f'<div class="kpi"><div class="kpi-label">Crontab Collisions</div>'
            f'<div class="kpi-val">{c["audit"]["collision_minutes"]}</div>'
            f'<div class="kpi-sub">{c["job_count"]} jobs · {len(c["ungated_ai_jobs"])} ungated AI</div></div>'
        )
    if "prompts" in sec:
        p = sec["prompts"]
        tok = p["total_estimated_tokens"]
        kpis.append(
            f'<div class="kpi"><div class="kpi-label">Prompt Noise</div>'
            f'<div class="kpi-val">{p["high_noise_files"]} high</div>'
            f'<div class="kpi-sub">{p["file_count"]} files · {tok["low"]}–{tok["high"]} tokens</div></div>'
        )
    if "logs" in sec:
        s = sec["logs"]["summary"]
        kpis.append(
            f'<div class="kpi"><div class="kpi-label">Log Repetition</div>'
            f'<div class="kpi-val">{s["repetition_ratio"] * 100:.1f}%</div>'
            f'<div class="kpi-sub">{s["content_lines"]} lines · {len(s["repeated_warnings"])} warn bursts</div></div>'
        )

    if report.get("cost_estimate"):
        ce = report["cost_estimate"]
        kpis.append(
            f'<div class="kpi" data-mode="{_esc(ce.get("mode", ""))}"><div class="kpi-label">Est. Monthly Idle Burn</div>'
            f'<div class="kpi-val">${ce["est_monthly_idle_burn_usd"]:.2f}</div>'
            f'<div class="kpi-sub">~{ce["est_idle_runs_30d"]} idle runs/30d · ${ce["cost_per_1k_tokens_usd"]}/1k tok</div></div>'
        )

    # Per-check PASS / WARN / FAIL status strip
    status_pills = []
    for sec_key, sec_label in (("cron", "Crontab Guard"), ("prompts", "Prompt SNR"), ("logs", "Log Hygiene")):
        if sec_key not in sec:
            continue
        pts = int(sec[sec_key].get("deduction_points", 0))
        if pts == 0:
            st, scls = "PASS", "badge-low"
        elif pts <= 15:
            st, scls = "WARN", "badge-med"
        else:
            st, scls = "FAIL", "badge-high"
        status_pills.append(
            f'<div class="status-chip"><span class="badge {scls}">{st}</span>'
            f'<span>{_esc(sec_label)}</span><span class="muted">(-{pts} pts)</span></div>'
        )
    status_strip_html = (
        '<div class="check-status-grid" aria-label="Audit check status">' + "".join(status_pills) + "</div>"
        if status_pills else ""
    )

    # Action cards
    action_cards = []
    for idx, act in enumerate(report.get("actions", []), 1):
        cmd_attr = _esc(act["command"])
        action_cards.append(
            f'<article class="action-card" data-cat="{_esc(act["category"])}" data-sev="{_esc(act["severity"])}">'
            f'<div class="action-head">'
            f'{_severity_badge(act["severity"])}'
            f'<span class="cat-tag">{_esc(act["category"].upper())}</span>'
            f'<h3>{idx}. {_esc(act["title"])}</h3>'
            f'</div>'
            f'<p class="action-detail">{_esc(act["detail"])}</p>'
            f'<div class="cmd-row">'
            f'<code>{_esc(act["command"])}</code>'
            f'<button type="button" class="copy-btn" data-cmd="{cmd_attr}">Copy</button>'
            f'</div>'
            f'</article>'
        )
    actions_html = (
        "".join(action_cards)
        if action_cards
        else '<div class="empty-state">All checked Poka-Yoke guards passed cleanly. No stop-bleeding actions needed.</div>'
    )

    # Deductions list
    ded_items = "".join(
        f'<li><span class="ded-pts">-{d["points"]} pts</span> <span class="cat-tag">{_esc(d["category"].upper())}</span> {_esc(d["reason"])}</li>'
        for d in report.get("deductions", [])
    )
    ded_html = (
        f'<ul class="ded-list">{ded_items}</ul>'
        if ded_items
        else '<p class="muted">Zero score deductions.</p>'
    )

    panels = []
    if "cron" in sec:
        panels.append(_render_cron_panel(sec["cron"]))
    if "prompts" in sec:
        panels.append(_render_prompts_panel(sec["prompts"]))
    if "logs" in sec:
        panels.append(_render_logs_panel(sec["logs"]))

    safe_json_meta = _esc(json.dumps({"score": score, "grade": report["grade"], "sections": report["checked_sections"]}))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)}</title>
<style>
  :root {{
    --bg: #f8f6f1;
    --surface: #ffffff;
    --surface-soft: #f1ede4;
    --ink: #252a27;
    --muted: #5d6660;
    --accent: #3d6b5e;
    --accent-soft: #e6efe9;
    --border: #ddd6c8;
    --high: #b84a39;
    --high-bg: #faebe8;
    --med: #b56e1d;
    --med-bg: #fcf2e3;
    --low: #3d6b5e;
    --low-bg: #e6efe9;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Hiragino Sans", "Noto Sans TC", sans-serif;
    line-height: 1.6;
  }}
  .wrap {{ max-width: 960px; margin: 0 auto; padding: 32px 20px 56px; }}
  header.hero {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 28px;
    display: grid;
    grid-template-columns: 120px 1fr;
    gap: 24px;
    align-items: center;
    box-shadow: 0 2px 10px rgba(37, 42, 39, 0.04);
  }}
  .eyebrow {{
    font-size: 12px;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--accent);
    font-weight: 700;
  }}
  h1 {{ margin: 4px 0 6px; font-size: 24px; line-height: 1.25; }}
  h2 {{ margin: 32px 0 12px; font-size: 18px; color: var(--ink); }}
  h3 {{ margin: 0; font-size: 15px; }}
  h4 {{ margin: 16px 0 8px; font-size: 13px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); }}
  .muted {{ color: var(--muted); font-size: 14px; margin: 4px 0; }}
  .ring-wrap {{ position: relative; width: 112px; height: 112px; }}
  .ring-text {{
    position: absolute; inset: 0;
    display: flex; flex-direction: column; align-items: center; justify-content: center;
  }}
  .ring-score {{ font-size: 28px; font-weight: 800; line-height: 1; color: {ring_color}; }}
  .ring-grade {{ font-size: 12px; color: var(--muted); margin-top: 3px; font-weight: 600; }}
  .check-status-grid {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 14px; }}
  .status-chip {{ display: inline-flex; align-items: center; gap: 8px; background: var(--surface); border: 1px solid var(--border); border-radius: 999px; padding: 6px 12px; font-size: 13px; font-weight: 600; }}
  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: 14px;
    margin-top: 18px;
  }}
  .kpi {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 16px 18px;
  }}
  .kpi-label {{ font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }}
  .kpi-val {{ font-size: 24px; font-weight: 700; color: var(--accent); margin: 4px 0 2px; }}
  .kpi-sub {{ font-size: 13px; color: var(--muted); }}
  .filter-bar {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 14px; }}
  .filter-btn {{
    background: var(--surface);
    border: 1px solid var(--border);
    color: var(--ink);
    padding: 6px 13px;
    border-radius: 999px;
    font-size: 13px;
    cursor: pointer;
  }}
  .filter-btn.active {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  .action-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-left: 4px solid var(--accent);
    border-radius: 12px;
    padding: 16px 18px;
    margin-bottom: 12px;
  }}
  .action-card[data-sev="high"] {{ border-left-color: var(--high); }}
  .action-card[data-sev="medium"] {{ border-left-color: var(--med); }}
  .action-head {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 6px; }}
  .action-detail {{ margin: 4px 0 10px; font-size: 14px; color: var(--muted); }}
  .badge {{
    display: inline-block; padding: 2px 8px; border-radius: 999px;
    font-size: 11px; font-weight: 700; letter-spacing: 0.04em;
  }}
  .badge-high {{ background: var(--high-bg); color: var(--high); }}
  .badge-med {{ background: var(--med-bg); color: var(--med); }}
  .badge-low {{ background: var(--low-bg); color: var(--low); }}
  .cat-tag {{
    font-size: 11px; font-weight: 600; color: var(--muted);
    background: var(--surface-soft); padding: 2px 8px; border-radius: 6px;
  }}
  .cmd-row {{
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    background: var(--surface-soft); border-radius: 8px; padding: 8px 12px;
    overflow-x: auto;
  }}
  .cmd-row code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; white-space: nowrap; }}
  .copy-btn {{
    flex-shrink: 0; background: var(--surface); border: 1px solid var(--border);
    border-radius: 6px; padding: 4px 10px; font-size: 12px; cursor: pointer; color: var(--ink);
  }}
  .copy-btn:hover {{ border-color: var(--accent); color: var(--accent); }}
  .ded-list {{ list-style: none; padding: 0; margin: 0; background: var(--surface); border: 1px solid var(--border); border-radius: 12px; }}
  .ded-list li {{ padding: 10px 16px; border-bottom: 1px solid var(--surface-soft); font-size: 14px; }}
  .ded-list li:last-child {{ border-bottom: none; }}
  .ded-pts {{ font-weight: 700; color: var(--high); margin-right: 6px; }}
  details.panel {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    margin-bottom: 14px;
    overflow: hidden;
  }}
  details.panel summary {{
    cursor: pointer; padding: 14px 18px; font-weight: 700;
    display: flex; justify-content: space-between; align-items: center;
    background: var(--surface-soft);
  }}
  .pill {{ font-size: 12px; font-weight: 500; color: var(--muted); }}
  .panel-body {{ padding: 16px 18px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; margin-top: 8px; }}
  th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--surface-soft); vertical-align: top; }}
  th {{ font-size: 12px; text-transform: uppercase; color: var(--muted); }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; }}
  .hbar-chart {{
    display: grid; grid-template-columns: repeat(24, 1fr); gap: 4px;
    align-items: end; height: 96px; padding: 10px 4px 0;
  }}
  .hbar-col {{ display: flex; flex-direction: column; align-items: center; height: 100%; }}
  .hbar-track {{ flex: 1; width: 100%; display: flex; align-items: flex-end; background: var(--surface-soft); border-radius: 4px; overflow: hidden; }}
  .hbar-fill {{ width: 100%; background: var(--accent); border-radius: 4px 4px 0 0; min-height: 2px; }}
  .hbar-fill.hot {{ background: var(--high); }}
  .hbar-lbl {{ font-size: 10px; color: var(--muted); margin-top: 4px; }}
  .mono-list {{ padding-left: 18px; font-size: 13px; }}
  .empty-state {{
    background: var(--accent-soft); color: var(--accent);
    border-radius: 12px; padding: 16px 18px; font-weight: 600;
  }}
  footer {{
    margin-top: 36px; padding-top: 16px; border-top: 1px solid var(--border);
    font-size: 12.5px; color: var(--muted);
    display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px;
  }}
  @media (max-width: 640px) {{
    header.hero {{ grid-template-columns: 1fr; text-align: center; justify-items: center; }}
  }}
  @media print {{
    body {{ background: #fff; }}
    .filter-bar, .copy-btn {{ display: none; }}
  }}
</style>
</head>
<body data-report-meta="{safe_json_meta}">
<div class="wrap">
  <header class="hero">
    <div class="ring-wrap" aria-label="Poka-Yoke Health Score {score} out of 100">
      <svg width="112" height="112" viewBox="0 0 112 112">
        <circle cx="56" cy="56" r="42" fill="none" stroke="#e9e4d9" stroke-width="10" />
        <circle cx="56" cy="56" r="42" fill="none" stroke="{ring_color}" stroke-width="10"
          stroke-linecap="round" stroke-dasharray="{circ}" stroke-dashoffset="{offset}"
          transform="rotate(-90 56 56)" />
      </svg>
      <div class="ring-text">
        <span class="ring-score">{score}</span>
        <span class="ring-grade">Grade {grade}</span>
      </div>
    </div>
    <div>
      <div class="eyebrow">Solo AI Ops Kit · Poka-Yoke Offline Audit</div>
      <h1>{_esc(title)}</h1>
      <p class="muted">{verdict}</p>
      <p class="muted">Generated offline at <code>{generated}</code> · Scope: <strong>{_esc(", ".join(report["checked_sections"]))}</strong></p>
    </div>
  </header>

  {status_strip_html}
  <section class="kpi-grid">
    {"".join(kpis)}
  </section>

  <h2>Stop-Bleeding Actions</h2>
  <div class="filter-bar" role="group" aria-label="Filter actions by category">
    <button type="button" class="filter-btn active" data-filter="all">All</button>
    <button type="button" class="filter-btn" data-filter="cron">Cron</button>
    <button type="button" class="filter-btn" data-filter="prompt">Prompt</button>
    <button type="button" class="filter-btn" data-filter="log">Log</button>
  </div>
  <section id="actions">
    {actions_html}
  </section>

  <h2>Score Breakdown</h2>
  {ded_html}

  <h2>Section Details</h2>
  {"".join(panels)}

  <footer>
    <span>100% Offline Static Report · Zero CDN · Zero Tracking · Python Stdlib Only</span>
    <span>Solo AI Ops Kit v{_esc(report.get("version", "1.1.0"))} · Xiaobu Studio</span>
  </footer>
</div>
<script>
(function() {{
  document.querySelectorAll(".filter-btn").forEach(function(btn) {{
    btn.addEventListener("click", function() {{
      document.querySelectorAll(".filter-btn").forEach(function(b) {{ b.classList.remove("active"); }});
      btn.classList.add("active");
      var f = btn.getAttribute("data-filter");
      document.querySelectorAll(".action-card").forEach(function(card) {{
        card.style.display = (f === "all" || card.getAttribute("data-cat") === f) ? "" : "none";
      }});
    }});
  }});
  document.querySelectorAll(".copy-btn").forEach(function(btn) {{
    btn.addEventListener("click", function() {{
      var cmd = btn.getAttribute("data-cmd") || "";
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(cmd).then(function() {{
          var old = btn.textContent;
          btn.textContent = "Copied";
          setTimeout(function() {{ btn.textContent = old; }}, 1400);
        }});
      }}
    }});
  }});
}})();
</script>
</body>
</html>
"""
