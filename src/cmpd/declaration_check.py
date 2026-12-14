"""A records-only rehearsal of the MDO join on seen declarations (PLAN §5.3, §5.6).

The scoring run needs, for every battery adopted by gate closure, an MDO
record published at or before gate closure that covers the half-hour's start
(PLAN §5.3, `cmpd.offered.unit_period`). A battery without one makes its
half-hour incomplete, offering or not, and §8 item 7 needs 95% of near-limit
half-hours complete. Until December 2026 that join had run on fixtures only:
no plan window scored so far reaches 25 June 2026, when MDO began.

This module checks the join on real records without reading the
confirmatory window. It pulls MDO and MDB, and nothing else, for every
battery on either group's relief side or unassigned, over a window the
access module allows. Run on the partly-seen window, it checks 25 June to
4 November 2026 (see `check_window` for why the last day is left out) and
reads declarations that `dispatch-realisation` had already pulled
before the freeze (PLAN §6). It reads no flow, limit, BOD, PN, MEL or
acceptance, and computes no score. It reports, per group:

- when each battery was adopted (§5.6), as a count by month;
- for each half-hour after adoption, whether an MDO was published by gate
  closure, only after gate closure but by the half-hour's start, only later,
  or never;
- the share of half-hours, among those with at least one adopted battery,
  in which every adopted battery has an MDO at gate closure. Below 95%, the
  scoring run's coverage check (§8 item 7) is at risk from MDO alone;
- how far ahead of its delivery each MDO record is published;
- default-valued, negative and repeated records.

Half-hours here are every half-hour of the window, not near-limit ones,
because near-limit periods need flow and limit values.

    python -m cmpd.declaration_check pull --window partly_seen
    python -m cmpd.declaration_check run --window partly_seen

Output goes to data/interim/declaration_check/<window>/: `summary.json`,
aggregate counts only, and `units_internal.tsv`, which names BM units and is
never published (CODING §11).
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from statistics import quantiles
from typing import Any, TextIO
from zoneinfo import ZoneInfo

from cmpd.access import (
    BMRS_MDB,
    BMRS_MDO,
    AccessError,
    BmrsRows,
    DateWindow,
    Transport,
    read_policy,
    urllib_transport,
)
from cmpd.definitions import read_definitions
from cmpd.offered import UnitKind
from cmpd.pull import (
    CONFIG,
    DECLARATIONS_FIRST,
    RAW_ROOT,
    Job,
    month_spans,
    plan_window,
    run,
)
from cmpd.scoring import UNTYPED_STORAGE, verify_inputs
from cmpd.unit_assignment import Side, read_hand_table, read_settings
from cmpd.window import (
    DEFAULT_DECLARATION_MWH,
    HALF_HOUR,
    Declaration,
    declarations_from,
    unit_kind,
    unit_rows,
)

FORMAT_VERSION = 1
UK = ZoneInfo("Europe/London")
OUT_ROOT = Path("data/interim/declaration_check")
COVERAGE_MIN_SHARE = 0.95  # PLAN §8 item 7, for comparison only
DATASETS = (BMRS_MDO, BMRS_MDB)


class DeclarationCheckError(Exception):
    """The check cannot run as asked."""


def raw_folder(name: str) -> Path:
    """Where the rehearsal saves declarations, apart from any window's pull."""
    return RAW_ROOT / "declaration_check" / name


def check_window(config: Path, repo_root: Path, name: str) -> DateWindow:
    """The days to check: from MDO's first day, or the window's, to the day
    before the window's last.

    BMRS reads a declaration request's `to` timestamp as inclusive (R12a in
    `dispatch-realisation`), so a request for the last day would reach the
    first instant of the next day, which may belong to another window. The
    last day is left out instead.
    """
    if name == "method_development":
        raise DeclarationCheckError("the method window ends before MDO began")
    window = plan_window(config, repo_root, name)
    first = max(window.first, DECLARATIONS_FIRST)
    last = window.last - timedelta(days=1)
    if last < first:
        raise DeclarationCheckError(
            f"{name} ends on {window.last}, too soon after MDO began on "
            f"{DECLARATIONS_FIRST}"
        )
    return DateWindow(name, first, last)


def battery_units(config: Path, repo_root: Path) -> dict[str, tuple[str, ...]]:
    """Each group's batteries on its relief side or unassigned, sorted.

    A battery is a unit whose register entry `cmpd.window.unit_kind` reads
    as storage-only, as in scoring. Hutton, the untyped unit a labelled
    sensitivity counts as a battery (§5.3), is included.
    """
    definitions = read_definitions(config)
    found: dict[str, tuple[str, ...]] = {}
    for group in (definitions.primary.code, definitions.negative_control.code):
        settings = read_settings(config, group, repo_root)
        wanted = {
            u.bmu_id
            for u in read_hand_table(settings)
            if u.side in {Side.RELIEF, Side.UNASSIGNED}
        } | set(settings.bracketed)
        with settings.table.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        units = set()
        for row in rows:
            bm_unit = row["bmu_id"].strip()
            if bm_unit not in wanted:
                continue
            kind = unit_kind(row.get("register_plant_type", ""))
            if kind is UnitKind.BATTERY or bm_unit in UNTYPED_STORAGE:
                units.add(bm_unit)
        found[group] = tuple(sorted(units))
    return found


def plan_declaration_jobs(window: DateWindow, units: Sequence[str]) -> tuple[Job, ...]:
    """MDO and MDB for each unit, by month, over the days `check_window` gives."""
    jobs = []
    for schema in DATASETS:
        for unit in units:
            for start, end in month_spans(window.first, window.last):
                request = BmrsRows(schema, (unit,), start, end)
                path = Path("bmrs") / schema.name / unit / f"{start}.jsonl"
                jobs.append(Job(path, request))
    return tuple(jobs)


# --- The check -----------------------------------------------------------------


def half_hours(first: date, last: date) -> Iterator[datetime]:
    """Every half-hour start of the UK days first to last, in UTC."""
    t = datetime.combine(first, time(0), tzinfo=UK).astimezone(UTC)
    stop = datetime.combine(last + timedelta(days=1), time(0), tzinfo=UK).astimezone(
        UTC
    )
    while t < stop:
        yield t
        t += HALF_HOUR


def _grid_starts(start: datetime, end: datetime) -> Iterator[datetime]:
    """Half-hour starts h on the UTC :00/:30 grid with start <= h < end."""
    minute = 0 if start.minute == 0 and start.second == 0 else 30
    h = start.replace(minute=0, second=0, microsecond=0) + timedelta(minutes=minute)
    if h < start:
        h += HALF_HOUR
    while h < end:
        yield h
        h += HALF_HOUR


def is_default(d: Declaration) -> bool:
    """A ±9,999 MWh default, not a declaration (`dispatch-realisation` R13)."""
    return max(abs(d.ramp.from_mw), abs(d.ramp.to_mw)) >= DEFAULT_DECLARATION_MWH


@dataclass(frozen=True)
class UnitCheck:
    """What one battery's declarations show over the window."""

    bm_unit: str
    mdo_rows: int
    mdb_rows: int
    repeated_rows: int
    default_rows: int
    negative_mdo_rows: int
    adopted_at: datetime | None  # first non-default MDO or MDB published
    statuses: Mapping[datetime, str]  # half-hour start -> status, after adoption
    lead_minutes: tuple[float, ...]  # publish to delivery start, non-default MDO


STATUSES = ("at_gate_closure", "after_gate_closure_by_start", "after_start", "none")


def check_unit(
    bm_unit: str,
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    starts: Sequence[datetime],
    gate_closure: timedelta,
) -> UnitCheck:
    """One battery's adoption, MDO timing and odd records (PLAN §5.3, §5.6)."""
    repeated = 0
    decls: list[Declaration] = []
    for dataset in ("MDO", "MDB"):
        seen: Counter[str] = Counter(
            json.dumps(r, sort_keys=True) for r in rows[dataset]
        )
        repeated += sum(n - 1 for n in seen.values())
        unique = [json.loads(k) for k in sorted(seen)]
        decls += declarations_from(dataset, unique)
    real = [d for d in decls if not is_default(d)]
    adopted_at = min((d.published for d in real), default=None)
    mdo = [d for d in real if d.dataset == "MDO"]
    covering: dict[datetime, list[datetime]] = {}
    for d in mdo:
        for h in _grid_starts(d.ramp.start, d.ramp.end):
            covering.setdefault(h, []).append(d.published)
    statuses: dict[datetime, str] = {}
    if adopted_at is not None:
        for h in starts:
            if adopted_at > h - gate_closure:
                continue
            published = covering.get(h, [])
            if any(p <= h - gate_closure for p in published):
                statuses[h] = "at_gate_closure"
            elif any(p <= h for p in published):
                statuses[h] = "after_gate_closure_by_start"
            elif published:
                statuses[h] = "after_start"
            else:
                statuses[h] = "none"
    return UnitCheck(
        bm_unit=bm_unit,
        mdo_rows=len(rows["MDO"]),
        mdb_rows=len(rows["MDB"]),
        repeated_rows=repeated,
        default_rows=sum(is_default(d) for d in decls),
        negative_mdo_rows=sum(min(d.ramp.from_mw, d.ramp.to_mw) < 0 for d in mdo),
        adopted_at=adopted_at,
        statuses=statuses,
        lead_minutes=tuple(
            sorted((d.ramp.start - d.published).total_seconds() / 60 for d in mdo)
        ),
    )


def _lead_summary(leads: Sequence[float]) -> dict[str, object]:
    if not leads:
        return {"records": 0}
    cuts = (
        quantiles(leads, n=20, method="inclusive")
        if len(leads) > 1
        else [leads[0]] * 19
    )
    return {
        "records": len(leads),
        "p05": round(cuts[0], 1),
        "p25": round(cuts[4], 1),
        "median": round(cuts[9], 1),
        "p75": round(cuts[14], 1),
        "p95": round(cuts[18], 1),
        "share_at_least_60": round(sum(x >= 60 for x in leads) / len(leads), 4),
        "share_below_0": round(sum(x < 0 for x in leads) / len(leads), 4),
    }


def group_summary(
    checks: Sequence[UnitCheck], starts: Sequence[datetime]
) -> dict[str, object]:
    """One group's aggregate: adoption, MDO timing and the coverage risk."""
    adopted = [c for c in checks if c.adopted_at is not None]
    status_counts: Counter[str] = Counter(
        s for c in checks for s in c.statuses.values()
    )
    with_adopted = all_at_gc = 0
    for h in starts:
        here = [c.statuses[h] for c in checks if h in c.statuses]
        if not here:
            continue
        with_adopted += 1
        all_at_gc += all(s == "at_gate_closure" for s in here)
    share = all_at_gc / with_adopted if with_adopted else None
    return {
        "batteries": len(checks),
        "batteries_adopted": len(adopted),
        "adopted_by_month": dict(
            sorted(
                Counter(
                    c.adopted_at.strftime("%Y-%m") for c in adopted if c.adopted_at
                ).items()
            )
        ),
        "adopted_battery_half_hours": {s: status_counts.get(s, 0) for s in STATUSES},
        "half_hours_with_an_adopted_battery": with_adopted,
        "half_hours_every_adopted_battery_has_mdo_at_gate_closure": all_at_gc,
        "share_every_adopted_battery_covered": None
        if share is None
        else round(share, 4),
        "below_coverage_minimum": share is not None and share < COVERAGE_MIN_SHARE,
        "mdo_lead_minutes": _lead_summary([x for c in checks for x in c.lead_minutes]),
        "rows": {
            "mdo": sum(c.mdo_rows for c in checks),
            "mdb": sum(c.mdb_rows for c in checks),
            "repeated": sum(c.repeated_rows for c in checks),
            "default_valued": sum(c.default_rows for c in checks),
            "negative_mdo": sum(c.negative_mdo_rows for c in checks),
        },
    }


def unit_row(group: str, c: UnitCheck) -> dict[str, object]:
    """One battery's line in the internal table."""
    counts = Counter(c.statuses.values())
    return {
        "group": group,
        "bm_unit": c.bm_unit,
        "mdo_rows": c.mdo_rows,
        "mdb_rows": c.mdb_rows,
        "adopted_at": c.adopted_at.isoformat() if c.adopted_at else "",
        **{s: counts.get(s, 0) for s in STATUSES},
        "median_lead_minutes": (
            round(c.lead_minutes[len(c.lead_minutes) // 2], 1) if c.lead_minutes else ""
        ),
        "repeated_rows": c.repeated_rows,
        "default_rows": c.default_rows,
        "negative_mdo_rows": c.negative_mdo_rows,
    }


def run_check(
    repo_root: Path, name: str, raw: Path | None = None, out: Path | None = None
) -> dict[str, object]:
    """Check one window's saved declarations; write the summary and unit table.

    Every saved file is checked against its meta record first (CODING §5.6).
    """
    config = repo_root / CONFIG
    window = check_window(config, repo_root, name)
    raw = raw if raw is not None else repo_root / raw_folder(name)
    inputs = verify_inputs(raw)
    definitions = read_definitions(config)
    gate = timedelta(minutes=definitions.gate_closure_minutes_before_start)
    starts = list(half_hours(window.first, window.last))
    groups = battery_units(config, repo_root)
    by_group: dict[str, object] = {}
    summary: dict[str, object] = {
        "format_version": FORMAT_VERSION,
        "window": {"name": name, "first": str(window.first), "last": str(window.last)},
        "half_hours": len(starts),
        "gate_closure_minutes": definitions.gate_closure_minutes_before_start,
        "input_files": len(inputs),
        "groups": by_group,
        "reads": "MDO and MDB only; no flow, limit, BOD, PN, MEL or acceptance",
    }
    rows_out: list[dict[str, object]] = []
    cache: dict[str, UnitCheck] = {}
    for group, units in groups.items():
        checks = []
        for unit in units:
            if unit not in cache:
                rows = {ds: unit_rows(raw, ds, unit) for ds in ("MDO", "MDB")}
                cache[unit] = check_unit(unit, rows, starts, gate)
            checks.append(cache[unit])
            rows_out.append(unit_row(group, cache[unit]))
        by_group[group] = group_summary(checks, starts)
    out = out if out is not None else repo_root / OUT_ROOT / name
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    with (out / "units_internal.tsv").open("w", encoding="utf-8", newline="") as handle:
        if rows_out:
            writer = csv.DictWriter(
                handle, fieldnames=list(rows_out[0]), delimiter="\t"
            )
            writer.writeheader()
            writer.writerows(rows_out)
    return summary


def main(
    argv: Sequence[str] | None = None,
    repo_root: Path = Path("."),
    transport: Transport = urllib_transport,
    out: TextIO = sys.stdout,
) -> int:
    """`pull` saves MDO and MDB for the batteries; `run` writes the check."""
    parser = argparse.ArgumentParser(prog="python -m cmpd.declaration_check")
    parser.add_argument("command", choices=("pull", "run"))
    parser.add_argument("--window", required=True)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    config = repo_root / CONFIG
    if args.command == "run":
        print(
            json.dumps(run_check(repo_root, args.window), indent=2, sort_keys=True),
            file=out,
        )
        return 0
    window = check_window(config, repo_root, args.window)
    policy = read_policy(config, repo_root)
    reason = policy.refusal(window.first, window.last + timedelta(days=1))
    if reason is not None:
        raise AccessError(f"{args.window}: {reason}")
    units = sorted({u for us in battery_units(config, repo_root).values() for u in us})
    jobs = plan_declaration_jobs(window, units)
    print(f"{args.window}: {len(units)} batteries, {len(jobs)} requests", file=out)
    summary = run(jobs, policy, repo_root / raw_folder(args.window), transport)
    print(
        f"fetched {summary.fetched}, already saved {summary.skipped}; "
        f"rows saved {summary.rows}",
        file=out,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
