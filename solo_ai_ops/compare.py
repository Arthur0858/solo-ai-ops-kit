"""Before-vs-after comparison for Solo AI Ops Doctor JSON reports."""

from __future__ import annotations

from typing import Any


def _estimate_idle_runs_30d(report: dict[str, Any], default_idle_ratio: float = 0.5) -> int:
    """Return 30-day estimated idle runs from cost_estimate or crontab section."""
    ce = report.get("cost_estimate")
    if isinstance(ce, dict) and isinstance(ce.get("est_idle_runs_30d"), (int, float)):
        return int(round(ce["est_idle_runs_30d"]))
    sec = report.get("sections") or {}
    cron = sec.get("cron") or sec.get("crontab")
    if not isinstance(cron, dict):
        return 0
    ungated = cron.get("ungated_ai_jobs") or []
    if not ungated:
        return 0
    audit = cron.get("audit") or {}
    days = max(1, int(((audit.get("window") or {}).get("days")) or 7))
    job_count = max(1, int(cron.get("job_count") or len(ungated)))
    total_starts = int(audit.get("total_job_starts") or 0)
    # Estimate ungated share proportionally if per-job counts aren't present
    ungated_starts_window = total_starts * (len(ungated) / job_count)
    est_30d = (ungated_starts_window / days) * 30.0 * default_idle_ratio
    return int(round(est_30d))


def _prompt_tokens_mid(report: dict[str, Any]) -> int:
    prompts = (report.get("sections") or {}).get("prompts")
    if not isinstance(prompts, dict):
        return 0
    tok = prompts.get("total_estimated_tokens") or {}
    low = int(tok.get("low") or 0)
    high = int(tok.get("high") or 0)
    return int(round((low + high) / 2))


def _risk_labels(report: dict[str, Any]) -> list[str]:
    labels: list[str] = []
    for d in report.get("deductions") or []:
        cat = str(d.get("category") or "general")
        reason = str(d.get("reason") or "").strip()
        if reason:
            labels.append(f"[{cat}] {reason}")
    return labels


def compare_doctor_reports(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compare two doctor JSON reports and compute score, risk, and savings deltas."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError("Both before and after reports must be JSON objects.")
    if "health_score" not in before or "health_score" not in after:
        raise ValueError("Input JSON files must be valid solo-ai-ops doctor reports containing 'health_score'.")

    b_score = int(before.get("health_score", 0))
    a_score = int(after.get("health_score", 0))
    score_delta = a_score - b_score

    b_risks = _risk_labels(before)
    a_risks = _risk_labels(after)
    b_set = set(b_risks)
    a_set = set(a_risks)

    resolved_risks = [r for r in b_risks if r not in a_set]
    remaining_risks = [r for r in a_risks if r in b_set]
    new_risks = [r for r in a_risks if r not in b_set]

    b_idle_30d = _estimate_idle_runs_30d(before)
    a_idle_30d = _estimate_idle_runs_30d(after)
    idle_runs_saved_30d = b_idle_30d - a_idle_30d

    b_ce = before.get("cost_estimate")
    a_ce = after.get("cost_estimate")
    savings_usd: float | None = None
    b_usd: float | None = None
    a_usd: float | None = None
    if isinstance(b_ce, dict) and isinstance(a_ce, dict):
        if "est_monthly_idle_burn_usd" in b_ce and "est_monthly_idle_burn_usd" in a_ce:
            b_usd = round(float(b_ce["est_monthly_idle_burn_usd"]), 2)
            a_usd = round(float(a_ce["est_monthly_idle_burn_usd"]), 2)
            savings_usd = round(b_usd - a_usd, 2)

    b_cron = (before.get("sections") or {}).get("cron") or (before.get("sections") or {}).get("crontab") or {}
    a_cron = (after.get("sections") or {}).get("cron") or (after.get("sections") or {}).get("crontab") or {}
    b_coll = int(((b_cron.get("audit") or {}).get("collision_minutes")) or 0)
    a_coll = int(((a_cron.get("audit") or {}).get("collision_minutes")) or 0)
    b_ungated = len(b_cron.get("ungated_ai_jobs") or [])
    a_ungated = len(a_cron.get("ungated_ai_jobs") or [])

    b_tok = _prompt_tokens_mid(before)
    a_tok = _prompt_tokens_mid(after)
    b_high_noise = int(((before.get("sections") or {}).get("prompts") or {}).get("high_noise_files") or 0)
    a_high_noise = int(((after.get("sections") or {}).get("prompts") or {}).get("high_noise_files") or 0)

    return {
        "before_score": b_score,
        "after_score": a_score,
        "score_delta": score_delta,
        "before_grade": str(before.get("grade") or "?"),
        "after_grade": str(after.get("grade") or "?"),
        "resolved_risks": resolved_risks,
        "remaining_risks": remaining_risks,
        "new_risks": new_risks,
        "est_idle_runs_30d_before": b_idle_30d,
        "est_idle_runs_30d_after": a_idle_30d,
        "est_monthly_idle_runs_saved": idle_runs_saved_30d,
        "est_monthly_burn_usd_before": b_usd,
        "est_monthly_burn_usd_after": a_usd,
        "est_monthly_savings_usd": savings_usd,
        "cron": {
            "collision_minutes_before": b_coll,
            "collision_minutes_after": a_coll,
            "collision_minutes_delta": a_coll - b_coll,
            "ungated_ai_before": b_ungated,
            "ungated_ai_after": a_ungated,
            "ungated_ai_delta": a_ungated - b_ungated,
        },
        "prompts": {
            "est_tokens_mid_before": b_tok,
            "est_tokens_mid_after": a_tok,
            "est_tokens_mid_saved": b_tok - a_tok,
            "high_noise_files_before": b_high_noise,
            "high_noise_files_after": a_high_noise,
        },
    }


def _signed(n: int) -> str:
    return f"+{n}" if n > 0 else str(n)


def render_compare_text(diff: dict[str, Any]) -> str:
    lines: list[str] = [
        "=== Solo AI Ops Doctor — Before vs. After Comparison ===",
        f"Health Score: {diff['before_score']}/100 ({diff['before_grade']}) -> {diff['after_score']}/100 ({diff['after_grade']}) [{_signed(diff['score_delta'])} pts]",
        f"Crontab:      collision_mins {diff['cron']['collision_minutes_before']} -> {diff['cron']['collision_minutes_after']} | ungated_ai {diff['cron']['ungated_ai_before']} -> {diff['cron']['ungated_ai_after']}",
        f"Prompts:      est_tokens(mid) {diff['prompts']['est_tokens_mid_before']} -> {diff['prompts']['est_tokens_mid_after']} (saved {diff['prompts']['est_tokens_mid_saved']}) | high_noise {diff['prompts']['high_noise_files_before']} -> {diff['prompts']['high_noise_files_after']}",
        f"Est. 30d idle runs: {diff['est_idle_runs_30d_before']} -> {diff['est_idle_runs_30d_after']} (saved {diff['est_monthly_idle_runs_saved']}/mo)",
    ]
    if diff["est_monthly_savings_usd"] is not None:
        lines.append(
            f"Est. monthly idle burn: ${diff['est_monthly_burn_usd_before']:.2f} -> ${diff['est_monthly_burn_usd_after']:.2f} "
            f"(saved ${diff['est_monthly_savings_usd']:.2f}/mo)"
        )
    else:
        lines.append("Est. monthly idle burn: N/A (run doctor with --cost-per-1k-tokens to compare USD)")

    lines.append("")
    lines.append(f"Resolved risks ({len(diff['resolved_risks'])}):")
    if diff["resolved_risks"]:
        for r in diff["resolved_risks"]:
            lines.append(f"  - [RESOLVED] {r}")
    else:
        lines.append("  (none)")

    if diff["new_risks"]:
        lines.append("")
        lines.append(f"New risks ({len(diff['new_risks'])}):")
        for r in diff["new_risks"]:
            lines.append(f"  - [NEW] {r}")

    return "\n".join(lines)


def render_compare_markdown(
    diff: dict[str, Any],
    title: str = "Solo AI Ops Doctor — Before vs. After Comparison",
) -> str:
    usd_before = f"${diff['est_monthly_burn_usd_before']:.2f}" if diff["est_monthly_burn_usd_before"] is not None else "N/A"
    usd_after = f"${diff['est_monthly_burn_usd_after']:.2f}" if diff["est_monthly_burn_usd_after"] is not None else "N/A"
    usd_saved = f"${diff['est_monthly_savings_usd']:.2f}/mo" if diff["est_monthly_savings_usd"] is not None else "N/A"

    lines = [
        f"## {title}",
        "",
        "| Metric | Before | After | Delta / Saved |",
        "|---|---:|---:|---:|",
        f"| **Health Score** | {diff['before_score']}/100 ({diff['before_grade']}) | {diff['after_score']}/100 ({diff['after_grade']}) | **{_signed(diff['score_delta'])} pts** |",
        f"| **Crontab Collision Minutes** | {diff['cron']['collision_minutes_before']} | {diff['cron']['collision_minutes_after']} | {_signed(diff['cron']['collision_minutes_delta'])} |",
        f"| **Ungated AI Cron Jobs** | {diff['cron']['ungated_ai_before']} | {diff['cron']['ungated_ai_after']} | {_signed(diff['cron']['ungated_ai_delta'])} |",
        f"| **Prompt Est. Tokens (mid)** | {diff['prompts']['est_tokens_mid_before']} | {diff['prompts']['est_tokens_mid_after']} | saved {diff['prompts']['est_tokens_mid_saved']} |",
        f"| **Est. Monthly Idle Runs (30d)** | {diff['est_idle_runs_30d_before']} | {diff['est_idle_runs_30d_after']} | **saved {diff['est_monthly_idle_runs_saved']}/mo** |",
        f"| **Est. Monthly Idle Burn (USD)** | {usd_before} | {usd_after} | **{usd_saved}** |",
        "",
        f"### Resolved Risks ({len(diff['resolved_risks'])})",
    ]
    if diff["resolved_risks"]:
        for r in diff["resolved_risks"]:
            lines.append(f"- [x] {r}")
    else:
        lines.append("- None")

    if diff["remaining_risks"]:
        lines.append("")
        lines.append(f"### Remaining Risks ({len(diff['remaining_risks'])})")
        for r in diff["remaining_risks"]:
            lines.append(f"- [ ] {r}")

    if diff["new_risks"]:
        lines.append("")
        lines.append(f"### New Risks ({len(diff['new_risks'])})")
        for r in diff["new_risks"]:
            lines.append(f"- [!] {r}")

    return "\n".join(lines)
