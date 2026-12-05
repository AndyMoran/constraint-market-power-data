"""The window loader: raw BMRS and NESO rows to each half-hour's records.

`cmpd.pull relief-side` saves one window's forecast rows and, for every unit
on either group's relief side or unassigned, its BOD, BOALF, PN and MELS, with
MDO and MDB from 25 June 2026 and BMRS's BM unit list. This module reads
those files and gives `cmpd.score` what it needs: each near-limit half-hour's
records for each unit, as known when that half-hour's decision was made
(PIPELINE_RULES §17).

How each record enters a half-hour:

- **BOD:** the pairs for the half-hour's settlement period. BMRS publishes the
  submission fixed at gate closure, so no later version exists to leak in.
  A level is constant in the half-hour (BSC Section Q, 4.1.3); a pair whose
  level changes, or a pair number listed twice with different values, makes
  the unit's half-hour incomplete, with its reason. No copy is chosen.
- **PN:** the final physical notification segments covering the half-hour.
  Exact copies are merged; overlapping segments that differ make it
  incomplete.
- **MEL:** at each instant, the latest notice made by that instant that
  covers it, as the event audit reads MEL (PLAN v2.1.18). NESO decides each
  acceptance at the instant it makes it, and MEL notices arrive minutes
  ahead, so the notice in force at gate closure would miss most of them.
- **BOALF:** every acceptance with a segment in the half-hour, grouped by
  acceptance number. Acceptances are what happened, not inputs to a
  decision, so they join on the period they cover.
- **MDO and adoption (PLAN §5.3, §5.6):** a battery is adopted for a
  half-hour once a non-default MDO or MDB record (|level| below 9,999 MWh,
  `dispatch-realisation` M4a) was published at or before its gate closure.
  Its MDO notices are those published at or before gate closure that cover
  the half-hour's start, valued at that start.

Zero-length segments mark a step and carry no energy; they are dropped.

Method-window use (PLAN v2.1.24): on the 2024-25 method window this module
builds and checks records only. `load_window` refuses any window that
overlaps the method window, so no portfolio or pivotal share is computed
from it; `check_records` reports the records instead.
"""

from __future__ import annotations

import csv
import json
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import Any

from cmpd.access import DateWindow
from cmpd.event_audit import settlement_of
from cmpd.interconnectors import BATCH_FOLDER
from cmpd.offered import MdoNotice, OfferPair, Ramp, UnitKind
from cmpd.portfolios import UnitRecord
from cmpd.pull import REFERENCE_PATH, UnitRole, classify, fuel_unstated
from cmpd.quantities import MW, MWh
from cmpd.relief import Action
from cmpd.score import UnitRecords, Window

HALF_HOUR = timedelta(minutes=30)
# dispatch-realisation M4a, after NESO's GC0166 webinar FAQ (R13): a unit not
# yet switched to GC0166 carries a default declaration of +/-9,999 MWh.
DEFAULT_DECLARATION_MWH = 9999.0
LEVEL_TOLERANCE_MW = 1e-9  # BMRS levels are whole MW; this only absorbs float noise


class WindowError(Exception):
    """Raw rows or a window break a contract the loader relies on."""


class MethodWindowScoring(WindowError):
    """A scoring load was asked for days in the method window (PLAN v2.1.24)."""


def _utc(text: object) -> datetime:
    value = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise WindowError(f"time without a zone: {text!r}")
    return value.astimezone(UTC)


def _read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def unit_rows(raw: Path, dataset: str, bm_unit: str) -> list[dict[str, Any]]:
    """Every saved row of one dataset for one unit, file by file in name order.

    An interconnector unit's rows sit in its link's batch files, with the
    other units of the link; they are picked out by `bmUnit`.
    """
    folder = raw / "bmrs" / dataset / bm_unit
    own = (
        [r for path in sorted(folder.glob("*.jsonl")) for r in _read_jsonl(path)]
        if folder.is_dir()
        else []
    )
    return own + list(_link_rows(raw, dataset).get(bm_unit, ()))


def _link_rows(raw: Path, dataset: str) -> Mapping[str, tuple[dict[str, Any], ...]]:
    """One dataset's interconnector rows by unit, read once per set of files."""
    folder = raw / "bmrs" / dataset / BATCH_FOLDER
    if not folder.is_dir():
        return {}
    files = tuple(
        (str(p), p.stat().st_mtime_ns, p.stat().st_size)
        for p in sorted(folder.glob("*/*.jsonl"))
    )
    return _split_by_unit(files)


@lru_cache(maxsize=8)
def _split_by_unit(
    files: tuple[tuple[str, int, int], ...],
) -> Mapping[str, tuple[dict[str, Any], ...]]:
    found: dict[str, list[dict[str, Any]]] = {}
    for name, _, _ in files:
        for row in _read_jsonl(Path(name)):
            unit = str(row.get("bmUnit") or "").strip()
            if not unit:
                raise WindowError(f"{name}: a row without bmUnit")
            found.setdefault(unit, []).append(row)
    return {unit: tuple(rows) for unit, rows in found.items()}


# --- Segments ------------------------------------------------------------------


@dataclass(frozen=True)
class Segment:
    """One saved straight-line level, with what else its row carries."""

    ramp: Ramp
    published: datetime | None = None  # MELS notificationTime, MDO publishTime
    sequence: int = 0


def segment(row: Mapping[str, Any]) -> Segment | None:
    """A row's level as a ramp; None for a zero-length step marker."""
    start, end = _utc(row["timeFrom"]), _utc(row["timeTo"])
    if end < start:
        raise WindowError(f"segment ends before it starts: {start} to {end}")
    if end == start:
        return None
    ramp = Ramp(start, end, MW(float(row["levelFrom"])), MW(float(row["levelTo"])))
    return Segment(ramp)


def _touching(ramps: Iterable[Ramp], start: datetime, end: datetime) -> list[Ramp]:
    return sorted(
        (r for r in ramps if r.start < end and r.end > start),
        key=lambda r: (r.start, r.end, r.from_mw, r.to_mw),
    )


def pn_ramps(
    ramps: Sequence[Ramp], start: datetime, end: datetime
) -> tuple[Ramp, ...] | str:
    """PN over one half-hour: exact copies merged; differing overlaps a defect."""
    kept: list[Ramp] = []
    for ramp in _touching(ramps, start, end):
        if kept and ramp == kept[-1]:
            continue
        if kept and ramp.start < kept[-1].end:
            return f"PN segments overlap at {ramp.start.isoformat()}"
        kept.append(ramp)
    return tuple(kept)


def mel_ramps(
    notices: Sequence[Segment], start: datetime, end: datetime
) -> tuple[Ramp, ...] | str:
    """MEL over one half-hour, as known at each instant (PLAN v2.1.18).

    The half-hour is cut at every segment end and every notification time
    inside it. On each piece the notice in force is the latest, by
    notification time then sequence, made by the piece's start and covering
    all of it. A piece no notice covers is left out, so `offered.gap_in`
    reports the gap. Two notices tied on time and sequence with different
    levels are a defect: no copy is chosen.
    """
    near = [n for n in notices if n.ramp.start < end and n.ramp.end > start]
    cuts = {start, end}
    for n in near:
        if n.published is None:
            raise WindowError("a MEL notice without a notification time")
        cuts.update(
            t for t in (n.ramp.start, n.ramp.end, n.published) if start < t < end
        )
    pieces: list[Ramp] = []
    for a, b in pairwise(sorted(cuts)):
        known = [
            n
            for n in near
            if n.published is not None
            and n.published <= a
            and n.ramp.start <= a
            and n.ramp.end >= b
        ]
        if not known:
            continue
        top = max((n.published, n.sequence) for n in known if n.published)
        levels = {
            (n.ramp.at(a), n.ramp.at(b))
            for n in known
            if (n.published, n.sequence) == top
        }
        if len(levels) > 1:
            return f"MEL notices tied at {a.isoformat()} with different levels"
        level_a, level_b = levels.pop()
        pieces.append(Ramp(a, b, MW(level_a), MW(level_b)))
    return tuple(pieces)


# --- BOD -----------------------------------------------------------------------


def bod_pairs(rows: Sequence[Mapping[str, Any]]) -> tuple[OfferPair, ...] | str:
    """One settlement period's BOD pairs, or why they cannot be used.

    BSC Section Q, 4.1.3: a pair's level is constant over the period. A pair
    whose level changes, or a pair number listed twice with different
    values, is a defect; exact copies are merged.
    """
    by_pair: dict[int, set[tuple[float, float, float, float]]] = {}
    for row in rows:
        key = (
            float(row["levelFrom"]),
            float(row["levelTo"]),
            float(row["offer"]),
            float(row["bid"]),
        )
        by_pair.setdefault(int(row["pairId"]), set()).add(key)
    pairs = []
    for pair_id in sorted(by_pair):
        versions = by_pair[pair_id]
        if len(versions) > 1:
            return f"BOD pair {pair_id} listed twice with different values"
        level_from, level_to, _offer, _bid = next(iter(versions))
        if abs(level_from - level_to) > LEVEL_TOLERANCE_MW:
            return f"BOD pair {pair_id} level changes within the half-hour"
        pairs.append(OfferPair(pair_id, MW(level_from)))
    return tuple(pairs)


# --- BOALF ---------------------------------------------------------------------


def _flag(value: object) -> bool:
    return value is True or str(value).strip().lower() in {"true", "t", "1"}


def actions_from(rows: Iterable[Mapping[str, Any]]) -> tuple[Action, ...]:
    """Group BOALF rows into acceptances by number, as the event audit does.

    An acceptance carries the system-action flag when any of its rows does.
    Exact copies of a segment are merged.
    """
    grouped: dict[int, list[Mapping[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(int(row["acceptanceNumber"]), []).append(row)
    actions = []
    for number, group in sorted(grouped.items()):
        ramps = sorted(
            {s.ramp for r in group if (s := segment(r)) is not None},
            key=lambda r: (r.start, r.end),
        )
        actions.append(
            Action(number, any(_flag(r.get("soFlag")) for r in group), tuple(ramps))
        )
    return tuple(actions)


# --- MDO and adoption ----------------------------------------------------------


@dataclass(frozen=True)
class Declaration:
    """One MDO or MDB record: which, when published, what it covers."""

    dataset: str
    published: datetime
    ramp: Ramp


def declarations_from(
    dataset: str, rows: Iterable[Mapping[str, Any]]
) -> list[Declaration]:
    """MDO or MDB rows as declarations; zero-length records are dropped."""
    found = []
    for row in rows:
        seg = segment(row)
        if seg is not None:
            found.append(Declaration(dataset, _utc(row["publishTime"]), seg.ramp))
    return sorted(found, key=lambda d: (d.published, d.ramp.start, d.ramp.end))


def adopted_by(declarations: Sequence[Declaration], cutoff: datetime) -> bool:
    """PLAN §5.6: a non-default MDO or MDB record was published by the cutoff."""
    return any(
        d.published <= cutoff
        and max(abs(d.ramp.from_mw), abs(d.ramp.to_mw)) < DEFAULT_DECLARATION_MWH
        for d in declarations
    )


def mdo_notices(
    declarations: Sequence[Declaration], start: datetime, cutoff: datetime
) -> tuple[MdoNotice, ...]:
    """MDO records published by the cutoff that cover the half-hour's start.

    Each is valued at the start, so `offered.mdo_at_gate_closure` picks the
    latest among them.
    """
    return tuple(
        MdoNotice(d.published, start, start + HALF_HOUR, MWh(d.ramp.at(start)))
        for d in declarations
        if d.dataset == "MDO"
        and d.published <= cutoff
        and d.ramp.start <= start < d.ramp.end
    )


# --- One unit ------------------------------------------------------------------


class _Spans:
    """Finds which of many time spans may touch a half-hour, without a full scan.

    `near` returns, in their original order, the positions of every span
    that starts before `end` and may end after `start`: a superset of those
    touching the half-hour, so callers still apply their own exact test.
    """

    def __init__(self, spans: Sequence[tuple[datetime, datetime]]) -> None:
        self._order = sorted(range(len(spans)), key=lambda i: spans[i][0])
        self._starts = [spans[i][0] for i in self._order]
        self._reach: list[datetime] = []  # latest end among spans so far
        for i in self._order:
            end = spans[i][1]
            self._reach.append(max(self._reach[-1], end) if self._reach else end)

    def near(self, start: datetime, end: datetime) -> list[int]:
        last = bisect_left(self._starts, end)
        first = bisect_right(self._reach, start, hi=last)
        return sorted(self._order[first:last])


@dataclass(frozen=True)
class UnitSource:
    """Everything saved for one unit, parsed once."""

    bm_unit: str
    bod: Mapping[tuple[date, int], tuple[Mapping[str, Any], ...]]
    pn: tuple[Ramp, ...]
    mel: tuple[Segment, ...]
    actions: tuple[Action, ...]
    declarations: tuple[Declaration, ...]
    boalf_flags: Mapping[str, int]  # amendment and deemed flags, counted
    _pn_spans: _Spans = field(init=False, repr=False, compare=False)
    _mel_spans: _Spans = field(init=False, repr=False, compare=False)
    _action_spans: _Spans = field(init=False, repr=False, compare=False)
    _pn_span: tuple[datetime, datetime] | None = field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        # Built once, so each half-hour reads only the rows near it.
        spans = {
            "_pn_spans": [(r.start, r.end) for r in self.pn],
            "_mel_spans": [(n.ramp.start, n.ramp.end) for n in self.mel],
            "_action_spans": [
                (min(r.start for r in a.ramps), max(r.end for r in a.ramps))
                if a.ramps
                else (datetime.max.replace(tzinfo=UTC),) * 2
                for a in self.actions
            ],
        }
        for name, found in spans.items():
            object.__setattr__(self, name, _Spans(found))
        object.__setattr__(
            self,
            "_pn_span",
            (min(r.start for r in self.pn), max(r.end for r in self.pn))
            if self.pn
            else None,
        )

    def outside_pn(self, start: datetime, end: datetime) -> bool:
        """Whether [start, end) lies before the first PN record or after the last.

        A unit with no PN record at all is outside everywhere.
        """
        if self._pn_span is None:
            return True
        first, last = self._pn_span
        return end <= first or start >= last

    def near(
        self, start: datetime, end: datetime
    ) -> tuple[tuple[Ramp, ...], tuple[Segment, ...], tuple[Action, ...]]:
        """PN, MEL and acceptances that may touch [start, end), in saved order."""
        return (
            tuple(self.pn[i] for i in self._pn_spans.near(start, end)),
            tuple(self.mel[i] for i in self._mel_spans.near(start, end)),
            tuple(self.actions[i] for i in self._action_spans.near(start, end)),
        )


def read_unit(raw: Path, bm_unit: str) -> UnitSource:
    """Parse one unit's saved BOD, PN, MELS, BOALF, MDO and MDB."""
    bod: dict[tuple[date, int], list[Mapping[str, Any]]] = {}
    for row in unit_rows(raw, "BOD", bm_unit):
        key = (
            date.fromisoformat(str(row["settlementDate"])),
            int(row["settlementPeriod"]),
        )
        bod.setdefault(key, []).append(row)
    pn = tuple(s.ramp for r in unit_rows(raw, "PN", bm_unit) if (s := segment(r)))
    mel = []
    for row in unit_rows(raw, "MELS", bm_unit):
        seg = segment(row)
        if seg is not None:
            mel.append(
                Segment(
                    seg.ramp,
                    _utc(row["notificationTime"]),
                    int(row.get("notificationSequence") or 0),
                )
            )
    boalf = unit_rows(raw, "BOALF", bm_unit)
    flags: Counter[str] = Counter()
    for row in boalf:
        flags[f"amendmentFlag={row.get('amendmentFlag')}"] += 1
        flags[f"deemedBoFlag={row.get('deemedBoFlag')}"] += 1
    declarations = [
        *declarations_from("MDO", unit_rows(raw, "MDO", bm_unit)),
        *declarations_from("MDB", unit_rows(raw, "MDB", bm_unit)),
    ]
    return UnitSource(
        bm_unit=bm_unit,
        bod={k: tuple(v) for k, v in bod.items()},
        pn=tuple(sorted(pn, key=lambda r: (r.start, r.end))),
        mel=tuple(
            sorted(mel, key=lambda n: (n.ramp.start, n.published or n.ramp.start))
        ),
        actions=actions_from(boalf),
        declarations=tuple(declarations),
        boalf_flags=dict(sorted(flags.items())),
    )


def unit_records(
    source: UnitSource, start: datetime, gate_closure: timedelta
) -> UnitRecords:
    """One unit's records for the half-hour starting at `start` (PIPELINE_RULES §17)."""
    if start.tzinfo is None:
        raise WindowError("naive half-hour start")
    end = start + HALF_HOUR
    cutoff = start - gate_closure
    pairs = bod_pairs(source.bod.get(settlement_of(start), ()))
    near_pn, near_mel, near_actions = source.near(start, end)
    pn = pn_ramps(near_pn, start, end)
    mel = mel_ramps(near_mel, start, end)
    defects = [d for d in (pairs, pn, mel) if isinstance(d, str)]
    actions = tuple(
        a for a in near_actions if any(r.start < end and r.end > start for r in a.ramps)
    )
    if not actions and source.outside_pn(start, end):
        return UnitRecords((), (), (), absent=True)
    return UnitRecords(
        pairs=pairs if not isinstance(pairs, str) else (),
        pn=pn if not isinstance(pn, str) else (),
        mel=mel if not isinstance(mel, str) else (),
        actions=actions,
        adopted=adopted_by(source.declarations, cutoff),
        mdo=mdo_notices(source.declarations, start, cutoff),
        defect="; ".join(defects) if defects else None,
    )


# --- Units and the window ------------------------------------------------------


def lead_parties(raw: Path) -> dict[str, str]:
    """Lead party by Elexon BM unit ID, from the saved BM unit list."""
    path = raw / REFERENCE_PATH
    if not path.exists():
        raise WindowError(f"{path}: no saved BM unit list; run cmpd.pull relief-side")
    found: dict[str, str] = {}
    for row in _read_jsonl(path):
        unit = str(row.get("elexonBmUnit") or "").strip()
        if unit:
            found[unit] = str(row.get("leadPartyName") or "").strip()
    return found


PARENT_GRADES = frozenset({"A", "B"})


def read_parents(path: Path, window: DateWindow) -> dict[str, str]:
    """PLAN §5.4 sensitivity: parent company by lead party, for one window.

    A row counts when its grade is A or B and its evidence covers the whole
    window. A parent is used only when at least one A row names it, so a
    name alone (grade B) never creates a group; it only lets a lead party
    join a group that A evidence shows (`data/reference/parent_companies.md`).
    """
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    kept: dict[str, tuple[str, str]] = {}
    for row in rows:
        lead, parent, grade = (
            row[k].strip() for k in ("lead_party", "parent", "grade")
        )
        if not lead or not parent:
            raise WindowError(f"{path.name}: a row without a lead party or parent")
        if lead in kept:
            raise WindowError(f"{path.name}: {lead} listed twice")
        if grade not in {"A", "B", "C"}:
            raise WindowError(f"{path.name}: {lead}: grade {grade!r} not A, B or C")
        first = date.fromisoformat(row["covers_from"])
        last = date.fromisoformat(row["covers_to"])
        if grade in PARENT_GRADES and first <= window.first and window.last <= last:
            kept[lead] = (parent, grade)
    anchored = {parent for parent, grade in kept.values() if grade == "A"}
    return {
        lead: parent for lead, (parent, _) in sorted(kept.items()) if parent in anchored
    }


def unit_parents(
    leads: Mapping[str, str], parents: Mapping[str, str]
) -> dict[str, str]:
    """Each unit's parent, where its lead party has one."""
    return {
        unit: parents[lead] for unit, lead in sorted(leads.items()) if lead in parents
    }


def unit_kind(register_plant_type: str) -> UnitKind | None:
    """PLAN §5.3-5.4: a unit's kind from its register plant type.

    A storage-only entry is a battery; anything else with a type is not
    storage, a gas-and-storage entry included, since §5.4 counts it in the
    all-gas metric. An entry with no type gives None: the caller decides.
    """
    role = classify(register_plant_type)
    if role is UnitRole.UNTYPED:
        return None
    return UnitKind.BATTERY if role is UnitRole.BATTERY else UnitKind.NON_STORAGE


def relief_records(
    hand_rows: Iterable[Mapping[str, str]],
    group: str,
    leads: Mapping[str, str],
    bracketed: Sequence[str],
    parents: Mapping[str, str] | None = None,
    unstated_fuel_as_gas: bool = False,
) -> tuple[tuple[UnitRecord, ...], tuple[tuple[str, str], ...]]:
    """PLAN §5.4: the relief side's unit records, and units left out with reasons.

    A unit with no register plant type is left out and listed (PLAN v2.1.24).
    Gas capacity is BMRS's registered generation capacity for a unit whose
    register entry lists gas. `unstated_fuel_as_gas` is the labelled
    sensitivity that counts "Oil & AGT", CHP and "Thermal" entries as gas.
    """
    side_column = f"{group.lower()}_side"
    relief = {"SEIMPPR23": "inside", "FLOWSTH": "south"}[group]
    units: list[UnitRecord] = []
    left_out: list[tuple[str, str]] = []
    for row in sorted(hand_rows, key=lambda r: r["bmu_id"]):
        bm_unit = row["bmu_id"].strip()
        is_bracketed = bm_unit in bracketed
        if row[side_column] != relief and not is_bracketed:
            continue
        if "register_plant_type" not in row:
            raise WindowError(f"{group}: hand table has no register_plant_type column")
        plant = row["register_plant_type"]
        kind = unit_kind(plant)
        if kind is None:
            left_out.append((bm_unit, "no register plant type"))
            continue
        role = classify(plant)
        gas = role in {UnitRole.GAS, UnitRole.MIXED} or (
            unstated_fuel_as_gas and fuel_unstated(plant)
        )
        units.append(
            UnitRecord(
                bm_unit=bm_unit,
                lead_party=leads.get(bm_unit, ""),
                kind=kind,
                gas_mw=float(row["generation_capacity_mw"]) if gas else 0.0,
                peaker=gas and row.get("peaker_tag", "").strip() == "peaker",
                parent=(parents or {}).get(bm_unit),
                bracketed=is_bracketed,
            )
        )
    return tuple(units), tuple(left_out)


def interconnector_records(
    links: Mapping[str, Sequence[str]],
    leads: Mapping[str, str],
    parents: Mapping[str, str] | None = None,
) -> tuple[UnitRecord, ...]:
    """PLAN §5.3: a relief side's interconnector units, by link then unit.

    They offer nothing in any view (at their offered volume in a
    sensitivity), and their flagged acceptances count in R. Each unit keeps
    its lead party, the trader, as every other unit does.
    """
    units = sorted({u for link_units in links.values() for u in link_units})
    return tuple(
        UnitRecord(
            bm_unit=unit,
            lead_party=leads.get(unit, ""),
            kind=UnitKind.INTERCONNECTOR,
            gas_mw=0.0,
            peaker=False,
            parent=(parents or {}).get(unit),
        )
        for unit in units
    )


def forecast_rows(raw: Path, group: str) -> tuple[Mapping[str, Any], ...]:
    """A group's saved forecast rows, file by file in name order."""
    folder = raw / "flows" / group
    if not folder.is_dir():
        raise WindowError(f"{folder}: no saved forecast rows")
    return tuple(r for p in sorted(folder.glob("*.jsonl")) for r in _read_jsonl(p))


def build_records(
    raw: Path,
    units: Sequence[str],
    starts: Sequence[datetime],
    gate_closure: timedelta,
) -> dict[datetime, dict[str, UnitRecords]]:
    """Each half-hour's records for each unit, read one unit at a time."""
    records: dict[datetime, dict[str, UnitRecords]] = {s: {} for s in sorted(starts)}
    for bm_unit in sorted(units):
        source = read_unit(raw, bm_unit)
        for start in sorted(starts):
            records[start][bm_unit] = unit_records(source, start, gate_closure)
    return records


def load_window(
    raw: Path,
    group: str,
    window: DateWindow,
    method_window: DateWindow,
    units: Sequence[UnitRecord],
    starts: Sequence[datetime],
    gate_closure: timedelta,
) -> Window:
    """A scoring window for `cmpd.score`, refused on the method window's days.

    `starts` are the half-hours to build records for, normally the window's
    near-limit half-hours from `relief.forecast_count`.
    """
    if window.overlaps(method_window):
        raise MethodWindowScoring(
            f"{window.name} {window.first} to {window.last} overlaps the method "
            "window; there the loader checks records only (PLAN v2.1.24)"
        )
    records = build_records(raw, [u.bm_unit for u in units], starts, gate_closure)
    return Window(
        group=group,
        first=window.first,
        last=window.last,
        forecast_rows=forecast_rows(raw, group),
        units=tuple(units),
        records=records,
    )
