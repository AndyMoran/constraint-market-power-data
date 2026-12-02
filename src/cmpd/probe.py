"""Read metadata only: time ranges, rows per day, field names or file lists.

Replaces the two query scripts of 28 November 2026 (PLAN §8, Gate 0). Reads
through the access module, so it can return only codes, times, counts, field
names and file names and dates.

Run from the repository root:

    uv run python -m cmpd.probe groups
    uv run python -m cmpd.probe days SEIMPPR23 2024-11-06 2025-03-31
    uv run python -m cmpd.probe coverage SEIMPPR23 2025-11-06 2026-03-31
    uv run python -m cmpd.probe fields <resource-id>
    uv run python -m cmpd.probe files <dataset-id>
    uv run python -m cmpd.probe skip-constraints
    uv run python -m cmpd.probe tec
    uv run python -m cmpd.probe unit-assignment SEIMPPR23
    uv run python -m cmpd.probe bmrs-coverage BOD 2024-11-06 2025-03-31
    uv run python -m cmpd.probe bmrs-units E_TAYL2G E_TAYL3G E_CROYD-2
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TextIO
from zoneinfo import ZoneInfo

from cmpd.access import (
    BMRS_STATUS_DATASETS,
    CONSTRAINT_FLOWS,
    SKIPS_BEHIND_CONSTRAINTS,
    TEC_REGISTER,
    BmrsDataStatus,
    BmrsUnits,
    DailyCounts,
    DatasetFiles,
    FieldNames,
    HalfHourCounts,
    ReferenceRows,
    ResourceSchema,
    TimeRangeByCode,
    Transport,
    query,
    read_policy,
    urllib_transport,
)
from cmpd.coverage import assess, count_rows, format_report, read_min_share
from cmpd.unit_assignment import (
    GROUP_SIDES,
    read_hand_table,
    read_settings,
)
from cmpd.unit_assignment import assess as assess_units
from cmpd.unit_assignment import format_report as format_units

CONFIG = Path("config/preregistration.yaml")
RANGE_KEYS = ("Constraint Group", "first_time", "last_time", "n_rows")
SKIP_RANGE_KEYS = ("constraint", "first_time", "last_time", "n_rows")
FILE_KEYS = ("name", "created", "last_modified", "id")
TEC_KEYS = (
    "Connection Site",
    "Project Name",
    "Customer Name",
    "Plant Type",
    "Project Status",
    "Stage",
    "MW Connected",
    "Cumulative Total Capacity (MW)",
    "MW Effective From",
    "HOST TO",
    "Project ID",
)
BMRS_UNIT_KEYS = (
    "elexonBmUnit",
    "nationalGridBmUnit",
    "leadPartyName",
    "leadPartyId",
    "fuelType",
    "bmUnitType",
    "generationCapacity",
    "gspGroupId",
)
UK = ZoneInfo("Europe/London")
TIME = "Date_ Time GMT_BST"


def format_rows(
    records: Sequence[Mapping[str, object]], keys: tuple[str, ...]
) -> list[str]:
    """Format records as tab-separated lines with a header, sorted.

    A backslash, tab, carriage return or line feed inside a value is escaped
    as \\\\, \\t, \\r or \\n, so every record stays on one line with its
    columns in place.
    """
    rows = sorted(
        tuple(escape_field(str(record.get(k))) for k in keys) for record in records
    )
    return ["\t".join(keys), *("\t".join(r) for r in rows)]


def escape_field(text: str) -> str:
    """Escape backslash, tab, carriage return and line feed for TSV output."""
    return (
        text.replace("\\", "\\\\")
        .replace("\t", "\\t")
        .replace("\r", "\\r")
        .replace("\n", "\\n")
    )


def half_hours_in(day: date) -> int:
    """Settlement periods in a UK local day: 46, 48 or 50 at the clock changes."""
    start = datetime(day.year, day.month, day.day, tzinfo=UK)
    following = day + timedelta(days=1)
    end = datetime(following.year, following.month, following.day, tzinfo=UK)
    # Subtract in UTC: aware datetimes sharing a zone subtract as wall time.
    elapsed = end.astimezone(UTC) - start.astimezone(UTC)
    return int(elapsed.total_seconds() // 1800)


def summarise_days(
    records: Sequence[Mapping[str, object]], first: date, last: date
) -> list[str]:
    """Classify every day from first to last as complete, partial or absent.

    PLAN §8, Gate 0 coverage. A day's expected count allows for the clock
    changes. Counts only; no flow or limit is read.
    """
    counts: dict[date, int] = {}
    for record in records:
        day = date.fromisoformat(str(record.get("day"))[:10])
        counts[day] = counts.get(day, 0) + int(str(record.get("n_rows")))
    kinds = ("complete", "partial", "absent", "over")
    listed: dict[str, list[str]] = {k: [] for k in kinds}
    day = first
    while day <= last:
        expected, seen = half_hours_in(day), counts.get(day, 0)
        if seen == 0:
            kind = "absent"
        elif seen < expected:
            kind = "partial"
        elif seen == expected:
            kind = "complete"
        else:
            kind = "over"
        listed[kind].append(f"{kind}\t{day.isoformat()}\t{seen} of {expected}")
        day += timedelta(days=1)
    lines = [f"{k}\t{len(listed[k])}" for k in kinds]
    for kind in ("partial", "absent", "over"):
        lines.extend(listed[kind])
    return lines


def summarise_bmrs_status(
    records: Sequence[Mapping[str, object]], first: date, last: date
) -> list[str]:
    """Classify each settlement date by how many periods hold any BMRS record.

    PLAN §5.7 step 1 and §12: whether BMRS serves a dataset for a window,
    from market-wide counts per settlement period. A period counts when its
    data-point count is above zero; a day is complete when every period of
    that UK local day counts. Counts only; no value is read.
    """
    periods: dict[date, set[int]] = {}
    for record in records:
        count = int(str(record.get("dataPointCount")))
        if count < 0:
            raise ValueError(f"negative data-point count in {dict(record)}")
        if count > 0:
            day = date.fromisoformat(str(record.get("settlementDate"))[:10])
            periods.setdefault(day, set()).add(int(str(record.get("settlementPeriod"))))
    per_day = [
        {"day": day.isoformat(), "n_rows": len(found)}
        for day, found in sorted(periods.items())
    ]
    return summarise_days(per_day, first, last)


def select_units(
    records: Sequence[Mapping[str, object]], wanted: Sequence[str]
) -> list[str]:
    """Format BM unit reference rows, keeping the named units if any are named.

    A unit matches on its Elexon or National Grid ID. Each named unit that
    matches neither is listed as missing, never dropped silently.
    """
    names = set(wanted)
    kept = [
        r
        for r in records
        if not names
        or str(r.get("elexonBmUnit")) in names
        or str(r.get("nationalGridBmUnit")) in names
    ]
    found = {
        str(r.get(k)) for r in kept for k in ("elexonBmUnit", "nationalGridBmUnit")
    }
    missing = [f"missing\t{name}" for name in sorted(names - found)]
    return [*format_rows(kept, BMRS_UNIT_KEYS), *missing]


def day_list(first: date, last: date) -> list[date]:
    """Every date from first to last inclusive; at most a century of days."""
    if last < first:
        raise ValueError(f"last day {last} before first day {first}")
    count = (last - first).days + 1
    if count > 366 * 100:
        raise ValueError(f"{first} to {last}: more than a century of days")
    return [first + timedelta(days=i) for i in range(count)]


def month_segments(first: date, last: date) -> list[tuple[date, date]]:
    """Split first to last into calendar-month segments (CODING §5.4)."""
    if last < first:
        raise ValueError(f"last day {last} before first day {first}")
    segments: list[tuple[date, date]] = []
    start = first
    for _ in range(12 * 100):  # bounded: a century of months
        if start > last:
            return segments
        next_month = date(start.year + start.month // 12, start.month % 12 + 1, 1)
        end = min(last, next_month - timedelta(days=1))
        segments.append((start, end))
        start = next_month
    raise ValueError(f"{first} to {last}: more than a century of months")


def main(
    argv: Sequence[str] | None = None,
    repo_root: Path = Path("."),
    transport: Transport = urllib_transport,
    out: TextIO = sys.stdout,
) -> int:
    """Print metadata, or run Gate 0's unit-assignment check from the hand tables."""
    parser = argparse.ArgumentParser(prog="cmpd.probe")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("groups", help="time range and row count per group")
    days = commands.add_parser("days", help="rows per day for one group")
    days.add_argument("group")
    days.add_argument("first", type=date.fromisoformat)
    days.add_argument("last", type=date.fromisoformat)
    coverage = commands.add_parser(
        "coverage", help="Gate 0: half-hours with exactly one row, for one group"
    )
    coverage.add_argument("group")
    coverage.add_argument("first", type=date.fromisoformat)
    coverage.add_argument("last", type=date.fromisoformat)
    fields = commands.add_parser("fields", help="a NESO file's field names")
    fields.add_argument("resource_id")
    files = commands.add_parser("files", help="a NESO dataset's file names and dates")
    files.add_argument("dataset_id")
    commands.add_parser(
        "tec", help="NESO's TEC register: sites, projects and registered MW"
    )
    units = commands.add_parser(
        "unit-assignment",
        help="Gate 0: the 95% assigned check from a group's hand table (no network)",
    )
    units.add_argument("group", choices=sorted(GROUP_SIDES))
    commands.add_parser(
        "skip-constraints",
        help="constraint names in NESO's skips-behind-constraints file, with months",
    )
    bmrs_coverage = commands.add_parser(
        "bmrs-coverage",
        help="settlement periods with any BMRS record, market-wide (counts only)",
    )
    bmrs_coverage.add_argument("dataset", choices=sorted(BMRS_STATUS_DATASETS))
    bmrs_coverage.add_argument("first", type=date.fromisoformat)
    bmrs_coverage.add_argument("last", type=date.fromisoformat)
    bmrs_units = commands.add_parser(
        "bmrs-units", help="BMRS reference data: lead party, fuel type, capacity"
    )
    bmrs_units.add_argument("units", nargs="*", help="BM unit IDs; all if none")
    args = parser.parse_args(argv)

    if args.command == "unit-assignment":
        settings = read_settings(repo_root / CONFIG, args.group, repo_root)
        unit_report = assess_units(read_hand_table(settings), settings)
        for line in format_units(unit_report):
            print(line, file=out)
        return 0
    policy = read_policy(repo_root / CONFIG, repo_root)
    if args.command == "groups":
        request = TimeRangeByCode(CONSTRAINT_FLOWS, "Constraint Group", TIME)
        lines = format_rows(query(request, policy, transport).records, RANGE_KEYS)
    elif args.command == "days":
        counted = DailyCounts(
            CONSTRAINT_FLOWS,
            "Constraint Group",
            args.group,
            TIME,
            args.first,
            args.last,
        )
        records = query(counted, policy, transport).records
        lines = summarise_days(records, args.first, args.last)
    elif args.command == "coverage":
        slot_records: list[Mapping[str, object]] = []
        for start, end in month_segments(args.first, args.last):
            counted_slots = HalfHourCounts(
                CONSTRAINT_FLOWS, "Constraint Group", args.group, TIME, start, end
            )
            slot_records.extend(query(counted_slots, policy, transport).records)
        min_share = read_min_share(repo_root / CONFIG)
        report = assess(
            args.group, count_rows(slot_records), args.first, args.last, min_share
        )
        lines = format_report(report)
    elif args.command == "bmrs-coverage":
        status: list[Mapping[str, object]] = []
        # One request per settlement date (CODING §5.4): Elexon's
        # specification states no limit on the range a status request covers.
        for day in day_list(args.first, args.last):
            counted_status = BmrsDataStatus(args.dataset, day, day)
            status.extend(query(counted_status, policy, transport).records)
        lines = summarise_bmrs_status(status, args.first, args.last)
    elif args.command == "bmrs-units":
        lines = select_units(query(BmrsUnits(), policy, transport).records, args.units)
    elif args.command == "fields":
        schema = ResourceSchema(args.resource_id, args.resource_id, {})
        lines = list(query(FieldNames(schema), policy, transport).fields)
    elif args.command == "files":
        result = query(DatasetFiles(args.dataset_id), policy, transport)
        lines = format_rows(result.records, FILE_KEYS)
    elif args.command == "tec":
        result = query(ReferenceRows(TEC_REGISTER, TEC_KEYS), policy, transport)
        lines = format_rows(result.records, TEC_KEYS)
    else:
        ranged = TimeRangeByCode(SKIPS_BEHIND_CONSTRAINTS, "constraint", "month")
        records = query(ranged, policy, transport).records
        lines = format_rows(records, SKIP_RANGE_KEYS)
    for line in lines:
        print(line, file=out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
