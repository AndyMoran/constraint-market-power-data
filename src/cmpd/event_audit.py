"""The event audit, run on saved data (PLAN §5.7, steps 7 and 9).

Reads what `cmpd.pull method-window` saved for the method window (step 7),
or what `cmpd.pull relief-side --window confirmatory` saves for the scoring
run (step 9): the same folder layout. It finds SEIMPPR23's near-limit
half-hours (§5.1), forms the events (*t*, *p*) of §5.7, runs tests E1-E4 for
each passed-over battery, and counts the results under the rules in the
config's `event_audit` block. E4's declared energy is MDO at gate closure
for a battery adopted by then, else MEL x 0.5 h (§5.3, §5.6); E4's second
result compares it with the gas energy over the whole acceptance. E5, E6
and E8 cannot be tested; E7's day mark needs NESO's Constraint Breakdown,
reported as not computed when it is not saved.

Two commands:

    python -m cmpd.event_audit prices   # acceptance prices for candidate periods
    python -m cmpd.event_audit run      # events, tests and counts

Both take `--raw` (default data/raw/method_window) and `run` takes `--out`.
`run` also writes `run_info.json`: the commit and one hash over its inputs.
Its public counts are `counts_public.tsv`, with PLAN §10's floors applied
(`cmpd.audit_disclosure`); every other file it writes is internal. Without
a saved BM unit list there are no lead parties, so no public file is written
and `run_info.json` says so.

`prices` reads through `cmpd.access`, like the pull. `run` reads only local
files and writes to `data/interim/event_audit/`.

Method choices this module makes that §5.7 does not spell out, each to be
checked in the worked examples (step 7):

- A forecast row's timestamp is the start of its half-hour.
- At any instant, a unit's accepted level is the level of its latest
  acceptance (highest acceptance number) whose profile covers that instant.
- MEL at an instant is the latest notification made at or before that
  instant that covers it. MEL arrives as a rolling series of short segments,
  each notified minutes before it starts (checked on the method window's
  data, 3 December 2026), so a cutoff at the start of the half-hour would
  drop the segments notified during it.
- *p* "rose from zero" at the latest instant, within 24 hours before *t*,
  when its instructed level (governing acceptance, else PN) went from zero
  or below to above zero, and only if an acceptance governed that rise.
  MNZTs seen in the window are 6 to 10 hours, inside the 24-hour lookback.
- Energies integrate piecewise-linear levels by the midpoint rule on 10-second
  steps.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from enum import Enum
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Any, TextIO
from zoneinfo import ZoneInfo

from cmpd.access import (
    AcceptancePrices,
    AccessError,
    Sleeper,
    Transport,
    query,
    read_policy,
    run_git,
    urllib_transport,
)
from cmpd.definitions import read_definitions, read_event_audit
from cmpd.offered import mdo_at_gate_closure
from cmpd.pull import (
    CONFIG,
    HAND_TABLE,
    OUT_DIR,
    REFERENCE_PATH,
    TIME,
    AuditUnit,
    UnitRole,
    read_audit_units,
)

if TYPE_CHECKING:  # cmpd.window imports this module at run time
    from cmpd.disclosure import Published
    from cmpd.window import Declaration

LOGGER = logging.getLogger(__name__)

UK = ZoneInfo("Europe/London")
HALF_HOUR = timedelta(minutes=30)
STEP = timedelta(seconds=10)
STEP_H = STEP.total_seconds() / 3600
RESULTS_DIR = Path("data/interim/event_audit")
FORMAT_VERSION = 1
PRICES = "acceptance_prices"
NO_PUBLIC = "not written: no saved BM unit list, so no lead parties (PLAN §10)"


class Result(Enum):
    """One test's result for one (t, p, b)."""

    RULED_OUT = "ruled_out"
    NOT_RULED_OUT = "not_ruled_out"
    CANNOT = "cannot_be_tested"


# --- Time ----------------------------------------------------------------------


def settlement_of(start: datetime) -> tuple[date, int]:
    """The settlement date and period of a half-hour starting at `start`."""
    local = start.astimezone(UK)
    day = local.date()
    midnight = datetime(day.year, day.month, day.day, tzinfo=UK).astimezone(UTC)
    period = int((start - midnight) / HALF_HOUR) + 1
    return day, period


def _utc(text: str) -> datetime:
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError(f"time without a zone: {text!r}")
    return value.astimezone(UTC)


def _samples(start: datetime, end: datetime) -> Iterator[datetime]:
    """Midpoints of 10-second steps from start to end."""
    t = start + STEP / 2
    while t < end:
        yield t
        t += STEP


# --- Levels --------------------------------------------------------------------


@dataclass(frozen=True)
class Segment:
    """A straight-line level from start to end, in MW."""

    start: datetime
    end: datetime
    level_from: float
    level_to: float

    def covers(self, t: datetime) -> bool:
        return self.start <= t < self.end

    def at(self, t: datetime) -> float:
        span = (self.end - self.start).total_seconds()
        if span <= 0:
            return self.level_from
        share = (t - self.start).total_seconds() / span
        return self.level_from + (self.level_to - self.level_from) * share


def _segment(row: Mapping[str, Any]) -> Segment:
    return Segment(
        _utc(str(row["timeFrom"])),
        _utc(str(row["timeTo"])),
        float(row["levelFrom"]),
        float(row["levelTo"]),
    )


def level_at(segments: Sequence[Segment], t: datetime) -> float | None:
    """The level of the last segment covering t, or None."""
    found = None
    for segment in segments:
        if segment.covers(t):
            found = segment.at(t)
    return found


@dataclass(frozen=True)
class MelNotice:
    """One MEL segment and when it was notified."""

    segment: Segment
    notified: datetime
    sequence: int


def mel_at(notices: Sequence[MelNotice], t: datetime, cutoff: datetime) -> float | None:
    """MEL at t from the latest notice made at or before cutoff that covers t."""
    best: MelNotice | None = None
    for notice in notices:
        if notice.notified > cutoff or not notice.segment.covers(t):
            continue
        if best is None or (notice.notified, notice.sequence) > (
            best.notified,
            best.sequence,
        ):
            best = notice
    return None if best is None else best.segment.at(t)


@dataclass(frozen=True)
class Acceptance:
    """One bid-offer acceptance: its number, time, flags and level profile."""

    number: int
    issued: datetime
    so_flag: bool
    segments: tuple[Segment, ...]

    @property
    def start(self) -> datetime:
        return min(s.start for s in self.segments)

    @property
    def end(self) -> datetime:
        return max(s.end for s in self.segments)

    def overlaps(self, start: datetime, end: datetime) -> bool:
        return any(s.start < end and s.end > start for s in self.segments)


def governing(acceptances: Sequence[Acceptance], t: datetime) -> Acceptance | None:
    """The acceptance in force at t: the highest-numbered one covering it."""
    best = None
    for acceptance in acceptances:
        if any(s.covers(t) for s in acceptance.segments) and (
            best is None or acceptance.number > best.number
        ):
            best = acceptance
    return best


def _flag(value: object) -> bool:
    return value is True or str(value).strip().lower() in {"true", "t", "1"}


def acceptances_from(rows: Iterable[Mapping[str, Any]]) -> tuple[Acceptance, ...]:
    """Group BOALF rows into acceptances by acceptance number."""
    grouped: dict[int, list[Mapping[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(int(row["acceptanceNumber"]), []).append(row)
    result = []
    for number, group in sorted(grouped.items()):
        result.append(
            Acceptance(
                number,
                _utc(str(group[0]["acceptanceTime"])),
                any(_flag(r.get("soFlag")) for r in group),
                tuple(sorted((_segment(r) for r in group), key=lambda s: s.start)),
            )
        )
    return tuple(result)


# --- Per-unit data -------------------------------------------------------------


@dataclass(frozen=True)
class OfferPair:
    """One BOD pair for one settlement period."""

    pair_id: int
    level: float
    offer: float
    bid: float


@dataclass
class UnitData:
    """Everything saved for one unit, indexed for the audit."""

    unit: AuditUnit
    pn: list[Segment] = field(default_factory=list)
    mel: list[MelNotice] = field(default_factory=list)
    bod: dict[tuple[date, int], list[OfferPair]] = field(default_factory=dict)
    acceptances: tuple[Acceptance, ...] = ()
    mnzt: list[tuple[datetime, float]] = field(default_factory=list)
    declarations: tuple[Declaration, ...] = ()  # MDO and MDB, from 25 June 2026

    def offer_pairs(self, settlement: tuple[date, int]) -> list[OfferPair]:
        """Offer pairs (positive pair numbers) with a level above zero."""
        return [
            p for p in self.bod.get(settlement, []) if p.pair_id > 0 and p.level > 0
        ]

    def mnzt_minutes(self, at: datetime) -> float | None:
        """The latest MNZT published at or before `at`, in minutes."""
        known = [m for when, m in self.mnzt if when <= at]
        return known[-1] if known else None


def view(data: UnitData, start: datetime, end: datetime) -> UnitData:
    """The same unit, keeping only levels and acceptances that touch start to end."""
    return replace(
        data,
        pn=[s for s in data.pn if s.start < end and s.end > start],
        mel=[m for m in data.mel if m.segment.start < end and m.segment.end > start],
        acceptances=tuple(a for a in data.acceptances if a.overlaps(start, end)),
    )


def _read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def _rows(folder: Path) -> Iterator[dict[str, Any]]:
    if folder.is_dir():
        for path in sorted(folder.glob("*.jsonl")):
            yield from _read_jsonl(path)


def read_rows(folder: Path) -> Iterator[dict[str, Any]]:
    """Every saved row in a folder's JSON Lines files, file by file in name order."""
    return _rows(folder)


def load_unit(raw: Path, unit: AuditUnit) -> UnitData:
    """Read one unit's saved BOD, BOALF, PN, MELS, MNZT, MDO and MDB."""
    # Imported here: cmpd.window imports this module for settlement_of.
    from cmpd.window import declarations_from

    data = UnitData(unit)
    bmrs = raw / "bmrs"
    data.pn = sorted(
        (_segment(r) for r in _rows(bmrs / "PN" / unit.bm_unit)), key=lambda s: s.start
    )
    data.mel = [
        MelNotice(
            _segment(r),
            _utc(str(r["notificationTime"])),
            int(r.get("notificationSequence") or 0),
        )
        for r in _rows(bmrs / "MELS" / unit.bm_unit)
    ]
    for r in _rows(bmrs / "BOD" / unit.bm_unit):
        key = (date.fromisoformat(str(r["settlementDate"])), int(r["settlementPeriod"]))
        data.bod.setdefault(key, []).append(
            OfferPair(
                int(r["pairId"]),
                float(r["levelFrom"]),
                float(r["offer"]),
                float(r["bid"]),
            )
        )
    data.acceptances = acceptances_from(_rows(bmrs / "BOALF" / unit.bm_unit))
    mnzt_file = bmrs / "MNZT" / f"{unit.bm_unit}.jsonl"
    if mnzt_file.exists():
        data.mnzt = sorted(
            (_utc(str(r["time"])), float(r["periodMin"]))
            for r in _read_jsonl(mnzt_file)
        )
    data.declarations = tuple(
        declarations_from("MDO", _rows(bmrs / "MDO" / unit.bm_unit))
        + declarations_from("MDB", _rows(bmrs / "MDB" / unit.bm_unit))
    )
    return data


# --- Near-limit half-hours -----------------------------------------------------


@dataclass(frozen=True)
class Periods:
    """Near-limit half-hours, with every exclusion counted (§5.1)."""

    near_limit: tuple[datetime, ...]
    rows: int
    duplicated: int
    limit_not_positive: int
    below: int


def near_limit_periods(rows: Iterable[Mapping[str, Any]], ratio: Fraction) -> Periods:
    """Half-hours whose forecast flow is at least `ratio` of a positive limit."""
    seen: Counter[datetime] = Counter()
    values: dict[datetime, tuple[Fraction, Fraction]] = {}
    for row in rows:
        local = datetime.fromisoformat(str(row[TIME]))
        if local.tzinfo is None:
            local = local.replace(tzinfo=UK)
        start = local.astimezone(UTC)
        seen[start] += 1
        values[start] = (Fraction(str(row["Flow_MW"])), Fraction(str(row["Limit_MW"])))
    near = []
    duplicated = not_positive = below = 0
    for start in sorted(seen):
        if seen[start] > 1:
            duplicated += 1
            continue
        flow, limit = values[start]
        if limit <= 0:
            not_positive += 1
        elif flow >= ratio * limit:
            near.append(start)
        else:
            below += 1
    return Periods(tuple(near), len(seen), duplicated, not_positive, below)


# --- Tests -----------------------------------------------------------------------


def _flagged_cover(acceptances: Sequence[Acceptance], t: datetime) -> list[Acceptance]:
    """Flagged acceptances covering t, whether or not they are in force."""
    return [
        a for a in acceptances if a.so_flag and any(s.covers(t) for s in a.segments)
    ]


def energy_above_pn(
    data: UnitData,
    start: datetime,
    end: datetime,
    flagged_only: bool,
    covering: bool = False,
) -> float | None:
    """MWh of accepted level above PN from start to end; None if PN is missing.

    The level is always the governing acceptance's. With flagged_only, an
    instant counts when that acceptance is flagged or, with covering, when
    any flagged acceptance covers the instant (PLAN §5.7's labelled run).
    """
    total = 0.0
    for t in _samples(start, end):
        acceptance = governing(data.acceptances, t)
        if acceptance is None:
            continue
        flag_ok = acceptance.so_flag or (
            covering and bool(_flagged_cover(data.acceptances, t))
        )
        if flagged_only and not flag_ok:
            continue
        pn = level_at(data.pn, t)
        if pn is None:
            return None
        level = level_at(acceptance.segments, t)
        if level is not None and level > pn:
            total += (level - pn) * STEP_H
    return total


def offer_acceptances(
    data: UnitData, start: datetime, end: datetime, flagged: bool
) -> tuple[Acceptance, ...]:
    """Acceptances governing some instant of the half-hour above PN, by flag."""
    found: dict[int, Acceptance] = {}
    for t in _samples(start, end):
        acceptance = governing(data.acceptances, t)
        if acceptance is None or acceptance.so_flag is not flagged:
            continue
        pn = level_at(data.pn, t)
        level = level_at(acceptance.segments, t)
        if pn is not None and level is not None and level > pn:
            found[acceptance.number] = acceptance
    return tuple(found[n] for n in sorted(found))


def covered_acceptances(
    data: UnitData, start: datetime, end: datetime
) -> tuple[Acceptance, ...]:
    """Unflagged acceptances in force above PN while a flagged one covers t.

    Returns those governing acceptances and the flagged ones covering them,
    for the labelled run that counts a flagged acceptance replaced by a later
    unflagged one.
    """
    found: dict[int, Acceptance] = {}
    for t in _samples(start, end):
        acceptance = governing(data.acceptances, t)
        if acceptance is None or acceptance.so_flag:
            continue
        cover = _flagged_cover(data.acceptances, t)
        pn = level_at(data.pn, t)
        level = level_at(acceptance.segments, t)
        if cover and pn is not None and level is not None and level > pn:
            for a in (acceptance, *cover):
                found[a.number] = a
    return tuple(found[n] for n in sorted(found))


def battery_status(data: UnitData, start: datetime, end: datetime) -> str:
    """'passed_over', 'instructed_opposite', 'instructed' or 'no_offer'."""
    covering = [a for a in data.acceptances if a.overlaps(start, end)]
    if covering:
        for t in _samples(start, end):
            acceptance = governing(data.acceptances, t)
            pn = level_at(data.pn, t)
            if acceptance and pn is not None:
                level = level_at(acceptance.segments, t)
                if level is not None and level < pn:
                    return "instructed_opposite"
        return "instructed"
    if data.offer_pairs(settlement_of(start)):
        return "passed_over"
    return "no_offer"


def headroom(data: UnitData, start: datetime, end: datetime) -> float | None:
    """§5.3 offer headroom in MWh; None if PN or MEL is missing."""
    offered = sum(p.level for p in data.offer_pairs(settlement_of(start)))
    total = 0.0
    for t in _samples(start, end):
        pn = level_at(data.pn, t)
        mel = mel_at(data.mel, t, t)
        if pn is None or mel is None:
            return None
        total += max(0.0, min(offered, mel - pn)) * STEP_H
    return total


def declared_energy(data: UnitData, start: datetime, end: datetime) -> float | None:
    """MEL x 0.5 h, as the integral of MEL over the half-hour (method window)."""
    total = 0.0
    for t in _samples(start, end):
        mel = mel_at(data.mel, t, t)
        if mel is None:
            return None
        total += max(0.0, mel) * STEP_H
    return total


def e4_declared_energy(
    data: UnitData, start: datetime, end: datetime, gate_closure: timedelta
) -> tuple[float | None, str]:
    """E4's declared energy in MWh, and its basis (PLAN §5.3, §5.6, §5.7).

    A battery adopted by gate closure (a non-default MDO or MDB published by
    then) declares the latest MDO published by gate closure that covers the
    half-hour's start; with none, the energy is unknown and E4 cannot be
    tested. Before adoption, and so throughout the method window, which ends
    before MDO began, it is MEL x 0.5 h (`declared_energy`).
    """
    # Imported here: cmpd.window imports this module for settlement_of.
    from cmpd.window import adopted_by, mdo_notices

    cutoff = start - gate_closure
    if adopted_by(data.declarations, cutoff):
        notices = mdo_notices(data.declarations, start, cutoff)
        mdo = mdo_at_gate_closure(notices, start, gate_closure)
        return (None, "mdo_missing") if mdo is None else (float(mdo), "mdo")
    mel = declared_energy(data, start, end)
    return mel, "mel_half_hour" if mel is not None else "mel_missing"


def lowest_offer_price(data: UnitData, start: datetime) -> float | None:
    pairs = data.offer_pairs(settlement_of(start))
    return min((p.offer for p in pairs), default=None)


RISE_LOOKBACK = timedelta(hours=24)
RISE_STEP = timedelta(minutes=1)


def output_level(data: UnitData, t: datetime) -> tuple[float | None, Acceptance | None]:
    """p's instructed level at t: its governing acceptance's level, else its PN."""
    acceptance = governing(data.acceptances, t)
    if acceptance is not None:
        level = level_at(acceptance.segments, t)
        if level is not None:
            return level, acceptance
    return level_at(data.pn, t), None


def last_rise(
    data: UnitData, before: datetime
) -> tuple[str, datetime | None, Acceptance | None]:
    """The latest rise from zero before `before`, within 24 hours.

    Walks back minute by minute over p's instructed level (the governing
    acceptance's level, else PN). Returns ("rise", time, acceptance) for a
    rise under an acceptance, ("self", time, None) for a rise on PN alone,
    ("none", None, None) if the level stayed above zero for 24 hours, and
    ("unknown", None, None) if a level is missing before a zero is found.
    """
    data = view(data, before - RISE_LOOKBACK, before)
    after: tuple[datetime, Acceptance | None] | None = None
    t = before - RISE_STEP / 2
    while t > before - RISE_LOOKBACK:
        level, acceptance = output_level(data, t)
        if level is None:
            return "unknown", None, None
        if level <= 0:
            if after is None:
                return "none", None, None
            rise_time, rise_acceptance = after
            if rise_acceptance is None:
                return "self", rise_time, None
            return "rise", rise_time, rise_acceptance
        after = (t, acceptance)
        t -= RISE_STEP
    return "none", None, None


def e2_result(
    gas: UnitData,
    accepted: Sequence[Acceptance],
    start: datetime,
    gate_closure: timedelta,
) -> tuple[Result, str]:
    """E2: not ruled out if p is inside an MNZT run from zero, or called early.

    The rise is found by walking back over p's instructed level, so a unit
    run all day on successive acceptances, with PN at zero, rose once, at
    the start of the run, not at the start of each acceptance.
    """
    if any(a.issued < start - gate_closure for a in accepted):
        return Result.NOT_RULED_OUT, "issued_before_battery_gate_closure"
    kind, rise_time, acceptance = last_rise(gas, start)
    if kind == "unknown":
        return Result.CANNOT, "level_missing_before_t"
    if kind != "rise" or rise_time is None or acceptance is None:
        return Result.RULED_OUT, ""
    minutes = gas.mnzt_minutes(acceptance.issued)
    if minutes is None:
        return Result.CANNOT, "mnzt_missing"
    if start < rise_time + timedelta(minutes=minutes):
        return Result.NOT_RULED_OUT, "inside_mnzt_after_rise_from_zero"
    return Result.RULED_OUT, ""


def _compare(margin: float | None, tolerance: float) -> Result:
    if margin is None:
        return Result.CANNOT
    return Result.RULED_OUT if margin >= tolerance - 1e-9 else Result.NOT_RULED_OUT


# --- Events ------------------------------------------------------------------------


@dataclass(frozen=True)
class BatteryTests:
    """E1, E3 and E4 for one passed-over battery in one event."""

    bm_unit: str
    pn_sign: str
    e1: Result
    e3: Result
    e4: Result
    headroom_mwh: float | None
    declared_mwh: float | None
    offer_price: float | None
    declared_basis: str = "mel_half_hour"
    e4_whole: Result = Result.CANNOT  # E4's second result: whole acceptance


@dataclass(frozen=True)
class Event:
    """One (t, p) with its batteries and per-event results."""

    start: datetime
    gas_unit: str
    peaker: bool
    gas_energy_mwh: float | None
    gas_energy_whole_acceptance_mwh: float | None
    gas_price: float | None
    e2: Result
    e2_reason: str
    batteries: tuple[BatteryTests, ...]

    def any_result(self, test: str) -> Result:
        """Per-explanation rule: ruled out if ruled out for at least one battery."""
        if test == "E2":
            return self.e2
        results = [getattr(b, test.lower()) for b in self.batteries]
        if Result.RULED_OUT in results:
            return Result.RULED_OUT
        if Result.NOT_RULED_OUT in results:
            return Result.NOT_RULED_OUT
        return Result.CANNOT

    def headline_result(self) -> Result:
        """One battery with all of E1-E4 ruled out; CANNOT if one still could be."""
        if self.e2 is Result.NOT_RULED_OUT:
            return Result.NOT_RULED_OUT
        allowed = {Result.RULED_OUT, Result.CANNOT}
        complete = any(b.e1 is b.e3 is b.e4 is Result.RULED_OUT for b in self.batteries)
        if complete and self.e2 is Result.RULED_OUT:
            return Result.RULED_OUT
        if complete or any({b.e1, b.e3, b.e4} <= allowed for b in self.batteries):
            return Result.CANNOT
        return Result.NOT_RULED_OUT

    @property
    def headline(self) -> bool:
        """True only when the headline rule is met on known values."""
        return self.headline_result() is Result.RULED_OUT

    def pooled_result(self, tolerance: float) -> Result:
        """E2 ruled out, and batteries with E1 ruled out together cover E3 and E4.

        A cheap battery whose headroom or declared energy is unknown, or a
        battery whose E1 cannot be tested, makes a short pool CANNOT, not NOT.
        """
        if self.e2 is Result.NOT_RULED_OUT:
            return Result.NOT_RULED_OUT
        if self.gas_energy_mwh is None:
            return Result.CANNOT
        cheap = [b for b in self.batteries if b.e1 is Result.RULED_OUT]
        need = self.gas_energy_mwh + tolerance - 1e-9
        room = sum(b.headroom_mwh for b in cheap if b.headroom_mwh is not None)
        declared = sum(b.declared_mwh for b in cheap if b.declared_mwh is not None)
        if cheap and room >= need and declared >= need:
            return Result.RULED_OUT if self.e2 is Result.RULED_OUT else Result.CANNOT
        unknown = any(
            b.headroom_mwh is None or b.declared_mwh is None for b in cheap
        ) or any(b.e1 is Result.CANNOT for b in self.batteries)
        return Result.CANNOT if unknown else Result.NOT_RULED_OUT

    def pooled(self, tolerance: float) -> bool:
        """True only when the pooled rule is met on known values."""
        return self.pooled_result(tolerance) is Result.RULED_OUT


@dataclass(frozen=True)
class RunSpec:
    """Which units play p and b in one run."""

    name: str
    gas_roles: frozenset[UnitRole]
    battery_roles: frozenset[UnitRole]
    include_unassigned: bool
    drop_pv: bool = False
    require_so_flag: bool = True
    flag_covers: bool = False


def run_specs() -> tuple[RunSpec, ...]:
    """The primary runs and §5.7's labelled sensitivities, Enfield both ways."""
    gas = frozenset({UnitRole.GAS})
    battery = frozenset({UnitRole.BATTERY})
    specs = []
    for enfield, inside in (("enfield_inside", True), ("enfield_outside", False)):
        specs += [
            RunSpec(f"primary_{enfield}", gas, battery, inside),
            RunSpec(f"mixed_as_gas_{enfield}", gas | {UnitRole.MIXED}, battery, inside),
            RunSpec(f"pv_left_out_{enfield}", gas, battery, inside, drop_pv=True),
            RunSpec(
                f"untyped_as_battery_{enfield}",
                gas,
                battery | {UnitRole.UNTYPED},
                inside,
            ),
            RunSpec(
                f"unflagged_gas_{enfield}", gas, battery, inside, require_so_flag=False
            ),
            RunSpec(
                f"flagged_covering_{enfield}", gas, battery, inside, flag_covers=True
            ),
        ]
    return tuple(specs)


def _pn_sign(data: UnitData, start: datetime) -> str:
    pn = level_at(data.pn, start + HALF_HOUR / 2)
    if pn is None:
        return "unknown"
    return "negative" if pn < 0 else "zero" if pn == 0 else "positive"


def build_events(
    spec: RunSpec,
    periods: Sequence[datetime],
    units: Mapping[str, UnitData],
    prices: Mapping[tuple[date, int], Sequence[Mapping[str, Any]]],
    energy_tol: float,
    price_tol: float,
    gate_closure: timedelta,
) -> tuple[tuple[Event, ...], Counter[str]]:
    """Every event of one run, and counts reported beside the events."""
    gas_units = [
        d
        for d in units.values()
        if d.unit.role in spec.gas_roles
        and (d.unit.side == "inside" or spec.include_unassigned)
    ]
    batteries = [
        d
        for d in units.values()
        if d.unit.role in spec.battery_roles
        and d.unit.side == "inside"
        and not (spec.drop_pv and d.unit.lists_pv)
    ]
    beside: Counter[str] = Counter()
    events = []
    for start in periods:
        end = start + HALF_HOUR
        near = {d.unit.bm_unit: view(d, start, end) for d in gas_units + batteries}
        status = {
            b.unit.bm_unit: battery_status(near[b.unit.bm_unit], start, end)
            for b in batteries
        }
        beside.update(f"battery_{s}" for s in status.values())
        passed = [
            near[b.unit.bm_unit]
            for b in batteries
            if status[b.unit.bm_unit] == "passed_over"
        ]
        for full in gas_units:
            gas = near[full.unit.bm_unit]
            flagged = offer_acceptances(gas, start, end, flagged=True)
            unflagged = offer_acceptances(gas, start, end, flagged=False)
            if unflagged:
                beside["gas_acceptances_without_so_flag"] += 1
            accepted = flagged if spec.require_so_flag else flagged + unflagged
            if spec.require_so_flag and spec.flag_covers:
                both = {a.number: a for a in accepted}
                both |= {a.number: a for a in covered_acceptances(gas, start, end)}
                accepted = tuple(both[n] for n in sorted(both))
            if not accepted or not passed:
                continue
            only_flagged = spec.require_so_flag
            covers = spec.flag_covers
            energy = energy_above_pn(gas, start, end, only_flagged, covers)
            if energy is not None and energy < energy_tol - 1e-9:
                # PLAN §5.7: a gas step within rounding of zero is reported apart.
                beside["gas_energy_below_tolerance"] += 1
                continue
            whole_start = min(a.start for a in accepted)
            whole_end = max(a.end for a in accepted)
            whole = energy_above_pn(
                view(full, whole_start, whole_end),
                whole_start,
                whole_end,
                only_flagged,
                covers,
            )
            numbers = {a.number for a in accepted}
            day, period = settlement_of(start)
            gas_prices = [
                float(r["offerPrice"])
                for r in prices.get((day, period), [])
                if r.get("bmUnit") == gas.unit.bm_unit
                and int(r["acceptanceNumber"]) in numbers
                and int(r["bidOfferPairId"]) > 0
                and r.get("offerPrice") is not None
            ]
            gas_price = max(gas_prices) if gas_prices else None
            e2, reason = e2_result(full, accepted, start, gate_closure)
            tests = []
            for battery in passed:
                room = headroom(battery, start, end)
                declared, basis = e4_declared_energy(battery, start, end, gate_closure)
                price = lowest_offer_price(battery, start)
                e1 = _compare(
                    None if gas_price is None or price is None else gas_price - price,
                    price_tol,
                )
                e3 = _compare(
                    None if room is None or energy is None else room - energy,
                    energy_tol,
                )
                e4 = _compare(
                    None if declared is None or energy is None else declared - energy,
                    energy_tol,
                )
                e4_whole = _compare(
                    None if declared is None or whole is None else declared - whole,
                    energy_tol,
                )
                tests.append(
                    BatteryTests(
                        battery.unit.bm_unit,
                        _pn_sign(battery, start),
                        e1,
                        e3,
                        e4,
                        room,
                        declared,
                        price,
                        basis,
                        e4_whole,
                    )
                )
            events.append(
                Event(
                    start,
                    gas.unit.bm_unit,
                    gas.unit.peaker,
                    energy,
                    whole,
                    gas_price,
                    e2,
                    reason,
                    tuple(tests),
                )
            )
    return tuple(events), beside


def summarise(
    spec: RunSpec,
    periods: Periods,
    events: Sequence[Event],
    beside: Counter[str],
    tol: float,
    marked_days: Mapping[date, bool] | None = None,
) -> dict[str, Any]:
    """The counts one run reports.

    marked_days maps each day the Constraint Breakdown covers to whether it
    carries E7's mark; None when the breakdown has not been pulled.
    """
    tests: dict[str, dict[str, int]] = {}
    for test in ("E1", "E2", "E3", "E4", "E4_whole"):
        counts = Counter(e.any_result(test).value for e in events)
        tests[test] = {r.value: counts.get(r.value, 0) for r in Result}
    pn_signs = Counter(b.pn_sign for e in events for b in e.batteries)
    return {
        "run": spec.name,
        "half_hours_with_rows": periods.rows,
        "excluded_duplicated": periods.duplicated,
        "excluded_limit_not_positive": periods.limit_not_positive,
        "near_limit": len(periods.near_limit),
        "events_t_p": len(events),
        "events_t_p_b": sum(len(e.batteries) for e in events),
        "tests_any_battery": tests,
        "e4_declared_basis_t_p_b": dict(
            sorted(
                Counter(b.declared_basis for e in events for b in e.batteries).items()
            )
        ),
        "e2_reasons": dict(Counter(e.e2_reason or "ruled_out" for e in events)),
        "unexplained_headline": sum(e.headline for e in events),
        "unexplained_pooled": sum(e.pooled(tol) for e in events),
        "headline_results": dict(Counter(e.headline_result().value for e in events)),
        "pooled_results": dict(Counter(e.pooled_result(tol).value for e in events)),
        "peaker_events_not_published": sum(e.peaker for e in events),
        "passed_over_batteries_by_pn_sign": dict(pn_signs),
        "reported_beside": dict(beside),
        "E5_E6_E8": "cannot_be_tested",
        "E7": e7_day_marks(events, marked_days),
    }


def e7_day_marks(
    events: Sequence[Event], marked_days: Mapping[date, bool] | None
) -> dict[str, Any] | str:
    """E7 cannot be tested; count events on days the breakdown marks (§5.7)."""
    if marked_days is None:
        return "not_computed: Constraint Breakdown not yet pulled"
    days = Counter(
        "day_missing"
        if (day := settlement_of(e.start)[0]) not in marked_days
        else "marked"
        if marked_days[day]
        else "unmarked"
        for e in events
    )
    on_marked = [e for e in events if marked_days.get(settlement_of(e.start)[0])]
    return {
        "result": "cannot_be_tested",
        "events_on_marked_days": days.get("marked", 0),
        "events_on_unmarked_days": days.get("unmarked", 0),
        "events_day_missing": days.get("day_missing", 0),
        "unexplained_headline_on_marked_days": sum(e.headline for e in on_marked),
    }


def marked_days_from(rows: Iterable[Mapping[str, Any]]) -> dict[date, bool]:
    """Each breakdown day, marked if a voltage or inertia cost is above zero.

    Inertia is NESO's two categories, reducing largest loss and increasing
    system inertia. A missing cost is not zero: such a day is left out.
    """
    marked: dict[date, bool] = {}
    for row in rows:
        costs = [row.get(f) for f in E7_COST_FIELDS]
        if any(c is None or str(c).strip() == "" for c in costs):
            continue
        day = date.fromisoformat(str(row["Date"])[:10])
        marked[day] = any(float(str(c)) > 0 for c in costs)
    return marked


def _event_rows(events: Sequence[Event]) -> Iterator[dict[str, object]]:
    for e in events:
        for b in e.batteries or ():
            yield {
                "start_utc": e.start.isoformat(),
                "settlement": "{}/{}".format(*settlement_of(e.start)),
                "gas_unit": e.gas_unit,
                "gas_energy_mwh": e.gas_energy_mwh,
                "gas_energy_whole_acceptance_mwh": e.gas_energy_whole_acceptance_mwh,
                "gas_price": e.gas_price,
                "E2": e.e2.value,
                "E2_reason": e.e2_reason,
                "battery": b.bm_unit,
                "battery_pn": b.pn_sign,
                "battery_offer_price": b.offer_price,
                "battery_headroom_mwh": b.headroom_mwh,
                "battery_declared_mwh": b.declared_mwh,
                "E1": b.e1.value,
                "E3": b.e3.value,
                "E4": b.e4.value,
                "E4_declared_basis": b.declared_basis,
                "E4_whole_acceptance": b.e4_whole.value,
                "headline": e.headline_result().value,
            }


# --- Commands ----------------------------------------------------------------------


E7_COST_FIELDS = (
    "Reducing largest loss cost",
    "Increasing system inertia cost",
    "Voltage constraints cost",
)


def _load_marked_days(raw: Path) -> dict[date, bool] | None:
    folder = raw / "constraint_breakdown"
    if not folder.is_dir() or not any(folder.glob("*.jsonl")):
        return None
    return marked_days_from(_rows(folder))


def _load(repo_root: Path, raw: Path) -> tuple[Periods, dict[str, UnitData]]:
    definitions = read_definitions(repo_root / CONFIG)
    group = definitions.primary.code
    if not any((raw / "flows" / group).glob("*.jsonl")):
        raise AccessError(f"{raw}: no saved forecast rows for {group}; check --raw")
    periods = near_limit_periods(
        _rows(raw / "flows" / group), definitions.min_flow_to_limit_ratio
    )
    units = {
        u.bm_unit: load_unit(raw, u) for u in read_audit_units(repo_root / HAND_TABLE)
    }
    return periods, units


def candidate_periods(
    periods: Periods, units: Mapping[str, UnitData]
) -> list[datetime]:
    """Near-limit half-hours in which any gas or mixed unit has an acceptance."""
    gas = [d for d in units.values() if d.unit.role in {UnitRole.GAS, UnitRole.MIXED}]
    return [
        start
        for start in periods.near_limit
        if any(a.overlaps(start, start + HALF_HOUR) for d in gas for a in d.acceptances)
    ]


def pull_prices(
    repo_root: Path,
    raw: Path,
    transport: Transport = urllib_transport,
    sleep: Sleeper = time.sleep,
) -> tuple[int, int]:
    """Save acceptance prices for each candidate period not already saved."""
    policy = read_policy(repo_root / CONFIG, repo_root)
    if policy.method_window is None:
        raise AccessError("the method window is not enabled in the config")
    periods, units = _load(repo_root, raw)
    fetched = skipped = 0
    for start in candidate_periods(periods, units):
        day, period = settlement_of(start)
        target = raw / PRICES / day.isoformat() / f"{period:02d}.jsonl"
        if target.exists():
            skipped += 1
            continue
        result = query(AcceptancePrices(day, period), policy, transport, sleep)
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".partial")
        partial.write_text(
            "".join(json.dumps(dict(r), sort_keys=True) + "\n" for r in result.records),
            encoding="utf-8",
        )
        partial.replace(target)
        fetched += 1
    return fetched, skipped


def _load_prices(raw: Path) -> dict[tuple[date, int], list[dict[str, Any]]]:
    prices: dict[tuple[date, int], list[dict[str, Any]]] = {}
    folder = raw / PRICES
    if folder.is_dir():
        for path in sorted(folder.glob("*/*.jsonl")):
            key = (date.fromisoformat(path.parent.name), int(path.stem))
            prices[key] = list(_read_jsonl(path))
    return prices


def run_audit(repo_root: Path, raw: Path, out_dir: Path) -> list[dict[str, Any]]:
    """Run every spec, write each run's counts and the primary runs' rows.

    The public counts go to counts_public.tsv, with PLAN §10's floors applied
    by `cmpd.audit_disclosure`; everything else written here is internal.
    """
    # Imported here: cmpd.audit_disclosure imports this module.
    from cmpd.audit_disclosure import (
        PUBLIC_FILE,
        owners_for,
        public_counts,
        rules_for,
        write_public,
    )

    rules = read_event_audit(repo_root / CONFIG)
    definitions = read_definitions(repo_root / CONFIG)
    gate = timedelta(minutes=definitions.gate_closure_minutes_before_start)
    periods, units = _load(repo_root, raw)
    prices = _load_prices(raw)
    marked = _load_marked_days(raw)
    energy_tol = float(rules.energy_tolerance_mwh)
    price_tol = float(rules.price_tolerance_gbp_per_mwh)
    summaries = []
    leads = _load_lead_parties(raw)
    public: list[tuple[str, Sequence[Published]]] = []
    out_dir.mkdir(parents=True, exist_ok=True)
    for spec in run_specs():
        events, beside = build_events(
            spec, periods.near_limit, units, prices, energy_tol, price_tol, gate
        )
        summary = summarise(spec, periods, events, beside, energy_tol, marked)
        summary["format_version"] = FORMAT_VERSION
        summaries.append(summary)
        if leads is not None:
            owners = owners_for(spec, units, leads)
            counts = public_counts(
                len(periods.near_limit),
                events,
                owners,
                rules_for(rules),
                energy_tol,
                marked,
            )
            public.append((spec.name, counts))
        if spec.name.startswith("primary_"):
            path = out_dir / f"{spec.name}_t_p_b.csv"
            rows = list(_event_rows(events))
            with path.open("w", encoding="utf-8", newline="") as handle:
                if rows:
                    writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)
    (out_dir / "summary.json").write_text(
        json.dumps(summaries, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    info = run_info(repo_root, raw)
    target = out_dir / PUBLIC_FILE
    if leads is None:
        # PIPELINE_RULES §10: a degraded mode is named, never silent.
        target.unlink(missing_ok=True)
        info["public_counts"] = NO_PUBLIC
        LOGGER.warning("%s: %s", PUBLIC_FILE, NO_PUBLIC)
    else:
        write_public(target, public)
        info["public_counts"] = PUBLIC_FILE
    (out_dir / "run_info.json").write_text(
        json.dumps(info, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return summaries


def _load_lead_parties(raw: Path) -> dict[str, str] | None:
    """Lead party by unit from the saved BM unit list; None when not saved."""
    # Imported here: cmpd.window imports this module for settlement_of.
    from cmpd.window import lead_parties

    if not (raw / REFERENCE_PATH).exists():
        return None
    return lead_parties(raw)


def run_info(repo_root: Path, raw: Path) -> dict[str, object]:
    """What the run read and which code ran it (PIPELINE_RULES §7).

    One SHA-256 over every saved file's path and SHA-256, as the scoring
    run pins its inputs, and the commit with whether tracked files differed
    from it. Acceptance-price files carry no meta record, so files are
    hashed here rather than checked against one.
    """
    listing = "".join(
        f"{path.relative_to(raw).as_posix()}\t"
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}\n"
        for path in sorted(raw.rglob("*.jsonl"))
    )
    try:
        commit = run_git(["rev-parse", "HEAD"], repo_root).strip()
        changed = run_git(["status", "--porcelain", "--untracked-files=no"], repo_root)
    except subprocess.CalledProcessError:
        commit, changed = "none: not a git commit", ""
    return {
        "format_version": FORMAT_VERSION,
        "raw": raw.name,
        "files": listing.count("\n"),
        "inputs_sha256": hashlib.sha256(listing.encode("utf-8")).hexdigest(),
        "code_commit": commit,
        "tracked_files_differ_from_commit": bool(changed.strip()),
    }


def main(
    argv: Sequence[str] | None = None,
    repo_root: Path = Path("."),
    transport: Transport = urllib_transport,
    out: TextIO = sys.stdout,
) -> int:
    """`prices` pulls acceptance prices; `run` writes the audit's counts."""
    parser = argparse.ArgumentParser(prog="cmpd.event_audit")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prices", help="acceptance prices for candidate periods")
    commands.add_parser("run", help="events, tests and counts")
    parser.add_argument("--raw", type=Path, default=OUT_DIR)
    parser.add_argument("--out", type=Path, default=RESULTS_DIR)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raw = repo_root / args.raw
    if args.command == "prices":
        fetched, skipped = pull_prices(repo_root, raw, transport)
        print(
            f"acceptance prices: fetched {fetched}, already saved {skipped}", file=out
        )
        return 0
    for summary in run_audit(repo_root, raw, repo_root / args.out):
        print(
            f"{summary['run']}: near-limit {summary['near_limit']}, events "
            f"{summary['events_t_p']}, headline {summary['unexplained_headline']}, "
            f"pooled {summary['unexplained_pooled']}; headline cannot be tested "
            f"{summary['headline_results'].get('cannot_be_tested', 0)}, pooled "
            f"{summary['pooled_results'].get('cannot_be_tested', 0)}",
            file=out,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
