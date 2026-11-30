"""Gate 0 forecast coverage: how many half-hours have exactly one forecast row.

PLAN §8, Gate 0, and §5.1. Over a window, every half-hour must carry exactly
one row for the group. The check reads timestamps and row counts only, never a
flow or limit. Half-hours are counted in UTC, so a spring clock-change day has
46 and an autumn one 50.

Each half-hour is one of:

- covered: exactly one row;
- missing: no row (PLAN §5.1, "missing rows");
- duplicated: more than one row at a time that occurs once;
- autumn hour: the repeated local hour on an autumn clock-change day. Both of
  its UTC half-hours are excluded whatever the row count, because nothing in
  the timestamp says which copy is summer time (CODING §2.4).

Missing and excluded half-hours are listed with their reason, never filled
(PIPELINE_RULES §2 and §3).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import Enum
from fractions import Fraction
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

UK = ZoneInfo("Europe/London")
HALF_HOUR = timedelta(minutes=30)


class CoverageError(Exception):
    """A reply or config that the coverage check cannot use."""


class NonexistentLocalTime(CoverageError):
    """A timestamp names a local time skipped by the spring clock change."""


class SlotStatus(Enum):
    """What a half-hour's row count means for Gate 0."""

    COVERED = "covered"
    MISSING = "missing"
    DUPLICATED = "duplicated"
    AUTUMN_HOUR = "autumn_hour"


@dataclass(frozen=True)
class Slot:
    """One local timestamp, the UTC half-hours it stands for, and its rows."""

    local_time: datetime
    half_hours: int
    n_rows: int
    status: SlotStatus


@dataclass(frozen=True)
class CoverageReport:
    """PLAN §8, Gate 0: forecast coverage of one group over whole days."""

    group: str
    first: date
    last: date
    slots: tuple[Slot, ...]
    min_share: Fraction

    def half_hours(self, status: SlotStatus) -> int:
        """UTC half-hours whose slot has this status."""
        return sum(s.half_hours for s in self.slots if s.status is status)

    @property
    def expected_half_hours(self) -> int:
        """Every UTC half-hour from the first day's start to the last day's end."""
        return sum(s.half_hours for s in self.slots)

    @property
    def share(self) -> Fraction:
        """Covered half-hours over expected half-hours, exactly."""
        return Fraction(self.half_hours(SlotStatus.COVERED), self.expected_half_hours)

    @property
    def passes(self) -> bool:
        """True if the covered share reaches the Gate 0 minimum."""
        return self.share >= self.min_share


def local_slots(first: date, last: date) -> Counter[datetime]:
    """Each naive UK local half-hour start from first to last, with multiplicity.

    Built by stepping in UTC, so a repeated autumn time appears twice and a
    skipped spring time does not appear.
    """
    if last < first:
        raise CoverageError(f"last day {last} before first day {first}")
    start = datetime(first.year, first.month, first.day, tzinfo=UK).astimezone(UTC)
    after = last + timedelta(days=1)
    end = datetime(after.year, after.month, after.day, tzinfo=UK).astimezone(UTC)
    n_steps = int((end - start) / HALF_HOUR)
    slots: Counter[datetime] = Counter()
    for step in range(n_steps):
        local = (start + step * HALF_HOUR).astimezone(UK)
        slots[local.replace(tzinfo=None)] += 1
    return slots


def parse_slot(raw: object) -> datetime:
    """Parse a reply's timestamp as a naive UK local half-hour start.

    CODING §2.4. Raises CoverageError for a time with a zone, seconds, or a
    minute other than 0 or 30.
    """
    try:
        parsed = datetime.fromisoformat(str(raw))
    except ValueError as err:
        raise CoverageError(f"not a timestamp: {raw!r}") from err
    if parsed.tzinfo is not None:
        raise CoverageError(f"timestamp carries a zone, expected local: {raw!r}")
    if parsed.minute not in (0, 30) or parsed.second or parsed.microsecond:
        raise CoverageError(f"timestamp is not a half-hour start: {raw!r}")
    return parsed


def _is_nonexistent(local: datetime) -> bool:
    """True if a naive UK local time is skipped by a spring clock change."""
    aware = local.replace(tzinfo=UK)
    return aware.astimezone(UTC).astimezone(UK).replace(tzinfo=None) != local


def count_rows(records: Sequence[Mapping[str, object]]) -> Counter[datetime]:
    """Rows per local timestamp from one or more HalfHourCounts replies."""
    rows: Counter[datetime] = Counter()
    for record in records:
        slot = parse_slot(record.get("slot"))
        n_rows = int(str(record.get("n_rows")))
        if n_rows < 1:
            raise CoverageError(f"{slot}: a row count below 1: {n_rows}")
        rows[slot] += n_rows
    return rows


def _status(half_hours: int, n_rows: int) -> SlotStatus:
    if half_hours > 1:
        return SlotStatus.AUTUMN_HOUR
    if n_rows == 0:
        return SlotStatus.MISSING
    if n_rows == 1:
        return SlotStatus.COVERED
    return SlotStatus.DUPLICATED


def assess(
    group: str,
    rows: Counter[datetime],
    first: date,
    last: date,
    min_share: Fraction,
) -> CoverageReport:
    """Classify every half-hour from first to last. PLAN §8, Gate 0.

    Raises NonexistentLocalTime for a row at a skipped spring time, and
    CoverageError for a row outside the days asked for.
    """
    expected = local_slots(first, last)
    for local in sorted(rows):
        if local in expected:
            continue
        if _is_nonexistent(local):
            raise NonexistentLocalTime(f"{group}: row at skipped time {local}")
        raise CoverageError(f"{group}: row at {local}, outside {first} to {last}")
    slots = tuple(
        Slot(local, n, rows.get(local, 0), _status(n, rows.get(local, 0)))
        for local, n in sorted(expected.items())
    )
    return CoverageReport(group, first, last, slots, min_share)


def read_min_share(config_path: Path) -> Fraction:
    """Read Gate 0's minimum forecast coverage from the config, as a fraction.

    PLAN §8: at least 95% of half-hours. The value lives in
    `gate0.forecast_coverage_min_share`.
    """
    loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    block = loaded.get("gate0") if isinstance(loaded, dict) else None
    raw = block.get("forecast_coverage_min_share") if isinstance(block, dict) else None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise CoverageError(f"{config_path}: gate0.forecast_coverage_min_share")
    share = Fraction(str(raw))
    if not 0 < share <= 1:
        raise CoverageError(f"{config_path}: coverage share out of range: {raw}")
    return share


def _whole_days_absent(report: CoverageReport) -> set[date]:
    present: set[date] = set()
    for slot in report.slots:
        if slot.n_rows:
            present.add(slot.local_time.date())
    days = {slot.local_time.date() for slot in report.slots}
    return days - present


def format_report(report: CoverageReport) -> list[str]:
    """The report as tab-separated lines: totals, then every excluded half-hour.

    Missing half-hours on a day with no rows at all are listed once, as the
    day. Sorted, with the share given as an exact fraction and to four places.
    """
    share = report.share
    lines = [
        f"group\t{report.group}",
        f"days\t{report.first.isoformat()}\t{report.last.isoformat()}",
        f"expected_half_hours\t{report.expected_half_hours}",
    ]
    for status in SlotStatus:
        lines.append(f"{status.value}\t{report.half_hours(status)}")
    lines.extend(
        [
            f"share\t{share.numerator}/{share.denominator}\t{float(share):.4f}",
            f"min_share\t{float(report.min_share):.4f}",
            f"result\t{'pass' if report.passes else 'fail'}",
        ]
    )
    absent = _whole_days_absent(report)
    for day in sorted(absent):
        n = sum(s.half_hours for s in report.slots if s.local_time.date() == day)
        lines.append(f"absent_day\t{day.isoformat()}\t{n} half-hours")
    for slot in report.slots:
        if slot.status is SlotStatus.COVERED:
            continue
        if slot.status is SlotStatus.MISSING and slot.local_time.date() in absent:
            continue
        lines.append(
            f"{slot.status.value}\t{slot.local_time.isoformat()}"
            f"\t{slot.n_rows} rows\t{slot.half_hours} half-hours"
        )
    return lines
