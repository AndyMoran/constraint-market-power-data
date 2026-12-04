"""Relief-side actions, R, and the periods they are measured in (PLAN §5.1, §5.2).

R is the energy NESO accepted on a group's relief side in a half-hour, in
MWh: the energy above PN of accepted offers that carry the system-action
flag. Acceptances in the opposite direction (below PN) are not subtracted;
whether a period holds any is recorded, so their share can be reported.

At each instant a unit's level is that of its acceptance in force: the
highest-numbered acceptance covering the instant, as the event audit reads
BOALF (PLAN v2.1.18). An instant counts towards R when that acceptance is
flagged. The integral is exact: the half-hour is split at every point where
an acceptance or PN changes slope.

Near-limit periods come from the event audit's `near_limit_periods`, so both
parts of the study read the forecast through one function. This module adds
the count of half-hours with no forecast row, which §5.1 treats as missing
data.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from fractions import Fraction
from itertools import pairwise
from typing import Any

from cmpd.coverage import SlotStatus, assess, parse_slot
from cmpd.event_audit import near_limit_periods
from cmpd.offered import Incomplete, OfferedError, Ramp, clipped_mean, gap_in
from cmpd.pull import TIME
from cmpd.quantities import MWh

HALF_HOUR = timedelta(minutes=30)
UNBOUNDED = float("inf")


@dataclass(frozen=True)
class Action:
    """One bid-offer acceptance: its number, system-action flag and profile."""

    number: int
    so_flag: bool
    ramps: tuple[Ramp, ...]


@dataclass(frozen=True)
class UnitActions:
    """One relief-side unit's acceptances and PN around one half-hour."""

    bm_unit: str
    actions: tuple[Action, ...]
    pn: tuple[Ramp, ...]


@dataclass(frozen=True)
class ReliefPeriod:
    """R for one half-hour, and whether it held an opposing action (§5.2)."""

    start: datetime
    r_mwh: MWh
    opposing: bool


def _governing(actions: Sequence[Action], a: datetime, b: datetime) -> Ramp | None:
    """The ramp of the highest-numbered acceptance covering a to b, if any.

    Returns None when no acceptance covers the piece, or when the one in
    force lacks the flag; only flagged acceptances count (§5.2).
    """
    best: tuple[Action, Ramp] | None = None
    for action in actions:
        for ramp in action.ramps:
            if (
                ramp.start <= a
                and ramp.end >= b
                and (best is None or action.number > best[0].number)
            ):
                best = (action, ramp)
    if best is None or not best[0].so_flag:
        return None
    return best[1]


def _covering(ramps: Sequence[Ramp], a: datetime, b: datetime) -> Ramp:
    for ramp in ramps:
        if ramp.start <= a and ramp.end >= b:
            return ramp
    raise OfferedError(f"no PN ramp covers {a} to {b}")


def accepted_mwh(
    unit: UnitActions, start: datetime, end: datetime
) -> tuple[MWh, MWh] | Incomplete:
    """PLAN §5.2: flagged energy above PN, and below PN, for one unit.

    Returns (relief, opposing) in MWh. A unit with an acceptance touching
    the half-hour needs PN over all of it; without PN it is incomplete.
    """
    touching = [
        a for a in unit.actions if any(r.start < end and r.end > start for r in a.ramps)
    ]
    if not touching:
        return MWh(0.0), MWh(0.0)
    gap = gap_in(unit.pn, start, end)
    if gap is not None:
        return Incomplete(unit.bm_unit, start, f"PN {gap}")
    cuts = {start, end}
    for ramp in (*unit.pn, *(r for a in touching for r in a.ramps)):
        cuts.update(t for t in (ramp.start, ramp.end) if start < t < end)
    relief = opposing = 0.0
    for a, b in pairwise(sorted(cuts)):
        level = _governing(touching, a, b)
        if level is None:
            continue
        pn = _covering(unit.pn, a, b)
        d0, d1 = level.at(a) - pn.at(a), level.at(b) - pn.at(b)
        hours = (b - a).total_seconds() / 3600
        relief += clipped_mean(d0, d1, UNBOUNDED) * hours
        opposing += clipped_mean(-d0, -d1, UNBOUNDED) * hours
    return MWh(relief), MWh(opposing)


def relief_period(
    units: Iterable[UnitActions], start: datetime
) -> ReliefPeriod | Incomplete:
    """PLAN §5.2: R for one half-hour over the relief side's units.

    The first incomplete unit, in unit order, makes the period incomplete.
    """
    end = start + HALF_HOUR
    total = 0.0
    opposing = False
    for unit in sorted(units, key=lambda u: u.bm_unit):
        if not unit.bm_unit:
            raise OfferedError("a record without a BM unit ID")  # CODING §2.6
        result = accepted_mwh(unit, start, end)
        if isinstance(result, Incomplete):
            return result
        total += result[0]
        opposing = opposing or result[1] > 0
    return ReliefPeriod(start, MWh(total), opposing)


@dataclass(frozen=True)
class ForecastCount:
    """A window's UTC half-hours by what the forecast says of them (§5.1)."""

    near_limit: tuple[datetime, ...]
    expected: int
    missing: int
    duplicated: int
    autumn_hour: int
    limit_not_positive: int
    below: int


def forecast_count(
    group: str,
    rows: Sequence[Mapping[str, Any]],
    first: date,
    last: date,
    ratio: Fraction,
) -> ForecastCount:
    """PLAN §5.1: near-limit half-hours in a window, with every exclusion counted.

    `rows` are one group's forecast rows for the window. Each row's local
    time is classified by `cmpd.coverage`, as at Gate 0: a half-hour with no
    row is missing, one with more than one row is duplicated, and both copies
    of the repeated autumn hour are excluded. Only half-hours with exactly
    one row are tested against the limit.
    """
    counts = Counter(parse_slot(row[TIME]) for row in rows)
    report = assess(group, counts, first, last, Fraction(1))
    single = {s.local_time for s in report.slots if s.status is SlotStatus.COVERED}
    periods = near_limit_periods(
        (row for row in rows if parse_slot(row[TIME]) in single), ratio
    )
    return ForecastCount(
        near_limit=periods.near_limit,
        expected=report.expected_half_hours,
        missing=report.half_hours(SlotStatus.MISSING),
        duplicated=report.half_hours(SlotStatus.DUPLICATED),
        autumn_hour=report.half_hours(SlotStatus.AUTUMN_HOUR),
        limit_not_positive=periods.limit_not_positive,
        below=periods.below,
    )
