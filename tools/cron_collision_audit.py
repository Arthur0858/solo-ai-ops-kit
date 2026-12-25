#!/usr/bin/env python3
"""cron_collision_audit.py - find jobs that fire in the same minute.

Parses a standard 5-field crontab (user crontab format, plus the @daily style
shortcuts), simulates the schedule over a window of days, and reports:

* minutes where two or more jobs start together (collisions)
* crowded clock hours (peak periods)
* a per-job run count, so very frequent jobs stand out

Follows Vixie cron day matching: when both day-of-month and day-of-week are
restricted, a job runs when either one matches.

Exit codes:
  0  no collisions
  1  collisions found (only with --fail-on-collision)
  2  usage, read, or parse error

Only the Python standard library is used.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

__version__ = "1.0.0"

MONTH_NAMES = {n: i for i, n in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
DOW_NAMES = {n: i for i, n in enumerate(["sun", "mon", "tue", "wed", "thu", "fri", "sat"])}

SHORTCUTS = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}


class CronParseError(Exception):
    def __init__(self, line_no: int, message: str):
        super().__init__(f"line {line_no}: {message}")
        self.line_no = line_no
        self.message = message


@dataclass
class Job:
    line_no: int
    schedule: str
    command: str
    minutes: set = field(default_factory=set)
    hours: set = field(default_factory=set)
    doms: set = field(default_factory=set)
    months: set = field(default_factory=set)
    dows: set = field(default_factory=set)
    dom_restricted: bool = False
    dow_restricted: bool = False

    @property
    def label(self) -> str:
        cmd = self.command if len(self.command) <= 60 else self.command[:57] + "..."
        return f"L{self.line_no}: {cmd}"


def _parse_value(token: str, names: dict | None, lo: int, hi: int, what: str) -> int:
    t = token.strip().lower()
    if names and t in names:
        return names[t]
    if not t.isdigit():
        raise ValueError(f"invalid {what} value '{token}'")
    v = int(t)
    if not lo <= v <= hi:
        raise ValueError(f"{what} value {v} out of range {lo}-{hi}")
    return v


def parse_field(text: str, lo: int, hi: int, what: str, names: dict | None = None) -> tuple[set, bool]:
    """Return (set of allowed values, restricted?) for one cron field."""
    text = text.strip()
    if not text:
        raise ValueError(f"empty {what} field")
    values: set = set()
    restricted = True
    for part in text.split(","):
        if not part:
            raise ValueError(f"empty list item in {what} field '{text}'")
        step = 1
        if "/" in part:
            base, step_text = part.split("/", 1)
            if not step_text.isdigit() or int(step_text) == 0:
                raise ValueError(f"invalid step '{step_text}' in {what} field")
            step = int(step_text)
        else:
            base = part
        if base == "*":
            start, end = lo, hi
            if step == 1 and "," not in text:
                restricted = False
        elif "-" in base[1:]:
            a, b = base.split("-", 1)
            start = _parse_value(a, names, lo, hi, what)
            end = _parse_value(b, names, lo, hi, what)
            if start > end:
                raise ValueError(f"reversed range '{base}' in {what} field")
        else:
            start = _parse_value(base, names, lo, hi, what)
            end = hi if "/" in part else start
        values.update(range(start, end + 1, step))
    return values, restricted


def parse_line(line_no: int, raw: str) -> Job | None:
    line = raw.strip()
    if not line or line.startswith("#"):
        return None
    # environment assignment, e.g. MAILTO="" or PATH=/usr/bin
    first = line.split(None, 1)[0]
    if "=" in first and not first.startswith("@") and not first[0].isdigit() and not first.startswith("*"):
        return None
    if line.lower().startswith("@reboot"):
        return None
    schedule_text = line
    for name, repl in SHORTCUTS.items():
        if line.lower().startswith(name):
            rest = line[len(name):].strip()
            if not rest:
                raise CronParseError(line_no, "missing command")
            return _build_job(line_no, repl, rest, display=line.split(None, 1)[0])
    if line.startswith("@"):
        raise CronParseError(line_no, f"unknown shortcut '{first}'")
    parts = schedule_text.split(None, 5)
    if len(parts) < 6:
        raise CronParseError(line_no, "expected 5 schedule fields followed by a command")
    return _build_job(line_no, " ".join(parts[:5]), parts[5])


def _build_job(line_no: int, schedule: str, command: str, display: str | None = None) -> Job:
    f = schedule.split()
    try:
        minutes, _ = parse_field(f[0], 0, 59, "minute")
        hours, _ = parse_field(f[1], 0, 23, "hour")
        doms, dom_r = parse_field(f[2], 1, 31, "day-of-month")
        months, _ = parse_field(f[3], 1, 12, "month", MONTH_NAMES)
        dows, dow_r = parse_field(f[4], 0, 7, "day-of-week", DOW_NAMES)
    except ValueError as exc:
        raise CronParseError(line_no, str(exc)) from exc
    if 7 in dows:
        dows = (dows - {7}) | {0}
    return Job(
        line_no=line_no,
        schedule=display or schedule,
        command=command.strip(),
        minutes=minutes,
        hours=hours,
        doms=doms,
        months=months,
        dows=dows,
        dom_restricted=dom_r,
        dow_restricted=dow_r,
    )


def parse_crontab(text: str, strict: bool = False) -> tuple[list[Job], list[str]]:
    jobs: list[Job] = []
    warnings: list[str] = []
    for i, raw in enumerate(text.splitlines(), start=1):
        try:
            job = parse_line(i, raw)
        except CronParseError as exc:
            if strict:
                raise
            warnings.append(str(exc))
            continue
        if job is not None:
            jobs.append(job)
    return jobs, warnings


def day_matches(job: Job, dt: datetime) -> bool:
    if dt.month not in job.months:
        return False
    dom_ok = dt.day in job.doms
    cron_dow = (dt.weekday() + 1) % 7  # Python Mon=0 -> cron Sun=0
    dow_ok = cron_dow in job.dows
    if job.dom_restricted and job.dow_restricted:
        return dom_ok or dow_ok
    return dom_ok and dow_ok


def simulate(jobs: list[Job], start: datetime, days: int) -> dict[datetime, list[Job]]:
    """Map each minute in the window to the jobs that start then."""
    start = start.replace(hour=0, minute=0, second=0, microsecond=0)
    slots: dict[datetime, list[Job]] = defaultdict(list)
    day_cache: dict[tuple[int, int], list[Job]] = {}
    for d in range(days):
        day = start + timedelta(days=d)
        key = (day.month, day.day, day.weekday())
        if key not in day_cache:
            day_cache[key] = [j for j in jobs if day_matches(j, day)]
        active = day_cache[key]
        if not active:
            continue
        for hour in range(24):
            hour_jobs = [j for j in active if hour in j.hours]
            if not hour_jobs:
                continue
            for minute in range(60):
                firing = [j for j in hour_jobs if minute in j.minutes]
                if firing:
                    slots[day.replace(hour=hour, minute=minute)] = firing
    return slots


def audit(jobs: list[Job], start: datetime, days: int, peak_threshold: int, top: int) -> dict:
    slots = simulate(jobs, start, days)
    collisions = {t: js for t, js in slots.items() if len(js) >= 2}
    runs = Counter()
    for js in slots.values():
        for j in js:
            runs[j.line_no] += 1

    hour_starts = Counter()
    hour_collision_minutes = Counter()
    for t, js in slots.items():
        hour_starts[t.hour] += len(js)
        if len(js) >= 2:
            hour_collision_minutes[t.hour] += 1

    pair_counter = Counter()
    for js in collisions.values():
        labels = sorted(j.line_no for j in js)
        for a_i in range(len(labels)):
            for b_i in range(a_i + 1, len(labels)):
                pair_counter[(labels[a_i], labels[b_i])] += 1

    by_line = {j.line_no: j for j in jobs}
    worst = sorted(collisions.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:top]
    # A frequent job (e.g. */5) adds the same load to every hour, so peaks are
    # measured against the typical hour: an hour stands out when it has more
    # starts than the median hour, or when it holds more collision minutes.
    start_counts = sorted(hour_starts[h] for h in range(24))
    coll_counts = sorted(hour_collision_minutes[h] for h in range(24))
    median_starts = (start_counts[11] + start_counts[12]) / 2
    median_coll = (coll_counts[11] + coll_counts[12]) / 2
    peaks = []
    for h in range(24):
        stands_out = hour_starts[h] > median_starts or hour_collision_minutes[h] > median_coll
        if hour_starts[h] >= peak_threshold and stands_out:
            peaks.append({"hour": h, "job_starts": hour_starts[h],
                          "collision_minutes": hour_collision_minutes[h]})
    peaks.sort(key=lambda p: (-p["collision_minutes"], -p["job_starts"], p["hour"]))

    return {
        "window": {"start": start.strftime("%Y-%m-%d"), "days": days},
        "jobs": [
            {"line": j.line_no, "schedule": j.schedule, "command": j.command, "runs": runs[j.line_no]}
            for j in jobs
        ],
        "total_job_starts": sum(runs.values()),
        "collision_minutes": len(collisions),
        "max_jobs_in_one_minute": max((len(js) for js in collisions.values()), default=0),
        "worst_collisions": [
            {"time": t.strftime("%Y-%m-%d %H:%M"), "count": len(js), "jobs": [j.label for j in js]}
            for t, js in worst
        ],
        "colliding_pairs": [
            {"lines": list(pair), "shared_minutes": n,
             "jobs": [by_line[pair[0]].label, by_line[pair[1]].label]}
            for pair, n in sorted(pair_counter.items(), key=lambda kv: (-kv[1], kv[0]))[:top]
        ],
        "peak_threshold": peak_threshold,
        "median_hour_starts": median_starts,
        "peak_hours": peaks,
        "hour_histogram": {f"{h:02d}": hour_starts[h] for h in range(24)},
    }


def render_text(report: dict, warnings: list[str]) -> str:
    out: list[str] = []
    w = report["window"]
    out.append(f"Cron collision audit: {len(report['jobs'])} job(s), window {w['start']} + {w['days']} day(s)")
    out.append(f"Total job starts: {report['total_job_starts']}")
    out.append(f"Collision minutes (2+ jobs): {report['collision_minutes']}"
               f"  | max jobs in one minute: {report['max_jobs_in_one_minute']}")
    if report["worst_collisions"]:
        out.append("")
        out.append("Worst collisions:")
        for c in report["worst_collisions"]:
            out.append(f"  {c['time']}  x{c['count']}")
            for j in c["jobs"]:
                out.append(f"      {j}")
    if report["colliding_pairs"]:
        out.append("")
        out.append("Job pairs that share start minutes:")
        for p in report["colliding_pairs"]:
            out.append(f"  {p['shared_minutes']:>5} min  {p['jobs'][0]}  <->  {p['jobs'][1]}")
    out.append("")
    if report["peak_hours"]:
        out.append(f"Peak hours (>= {report['peak_threshold']} job starts and above the typical hour, "
                   f"median {report['median_hour_starts']:g} starts/hour):")
        for p in report["peak_hours"]:
            out.append(f"  {p['hour']:02d}:00  starts={p['job_starts']}  collision_minutes={p['collision_minutes']}")
    else:
        out.append(f"Peak hours: none stand out (threshold {report['peak_threshold']} starts, "
                   f"median {report['median_hour_starts']:g} starts/hour).")
    out.append("")
    out.append("Runs per job:")
    for j in report["jobs"]:
        out.append(f"  {j['runs']:>6}  L{j['line']}  {j['schedule']}  {j['command'][:60]}")
    if warnings:
        out.append("")
        out.append("Skipped lines:")
        for msg in warnings:
            out.append(f"  {msg}")
    return "\n".join(out)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="cron_collision_audit.py",
        description="Detect crontab entries that start in the same minute and crowded hours.",
    )
    p.add_argument("crontab", nargs="?", default="-", help="crontab file, or - for stdin (default)")
    p.add_argument("--days", type=int, default=7, help="days to simulate (default 7)")
    p.add_argument("--start", default=None, help="first day, YYYY-MM-DD (default: today)")
    p.add_argument("--peak-threshold", type=int, default=None,
                   help="minimum job starts per clock hour for a peak (default: max(3, jobs))")
    p.add_argument("--top", type=int, default=10, help="how many collisions/pairs to list (default 10)")
    p.add_argument("--json", action="store_true", help="print JSON instead of text")
    p.add_argument("--strict", action="store_true", help="fail on the first unparsable line")
    p.add_argument("--fail-on-collision", action="store_true", help="exit 1 when collisions are found")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.days < 1 or args.days > 3660:
            raise ValueError("--days must be between 1 and 3660")
        if args.top < 1:
            raise ValueError("--top must be at least 1")
        if args.start:
            try:
                start = datetime.strptime(args.start, "%Y-%m-%d")
            except ValueError as exc:
                raise ValueError("--start must be YYYY-MM-DD") from exc
        else:
            start = datetime.now()
        if args.crontab == "-":
            text = sys.stdin.read()
        else:
            path = Path(args.crontab)
            if not path.is_file():
                raise ValueError(f"file not found: {args.crontab}")
            text = path.read_text(encoding="utf-8", errors="replace")
        try:
            jobs, warnings = parse_crontab(text, strict=args.strict)
        except CronParseError as exc:
            raise ValueError(str(exc)) from exc
        threshold = args.peak_threshold if args.peak_threshold is not None else max(3, len(jobs))
        if threshold < 1:
            raise ValueError("--peak-threshold must be at least 1")
        report = audit(jobs, start, args.days, threshold, args.top)
        report["warnings"] = warnings
    except (ValueError, OSError) as exc:
        print(f"cron_collision_audit.py: error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
    else:
        print(render_text(report, warnings))
    if args.fail_on_collision and report["collision_minutes"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
