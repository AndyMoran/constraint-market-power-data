"""The event audit's public counts (PLAN §5.7 "Reported", §10, PIPELINE_RULES §18).

PLAN §10: an event-audit count needs events involving at least three gas
portfolios and at least three battery lead parties; a peaker count needs
events involving at least three peaker portfolios. The thresholds are the
config's `event_audit.disclosure` block. This module counts, for each public
number, who its events involve, and passes the cells to `cmpd.disclosure`,
which withholds what the floors forbid and then any cell a published total
would reveal by subtraction.

What is public, for every run: the near-limit half-hours (a forecast count,
which involves no portfolio); the events (*t*, *p*) and (*t*, *p*, *b*); for
each of E1-E4 and E4's whole-acceptance result, the (*t*, *p*) in each result
with the (*t*, *p*, *b*) counts beside them; the headline and pooled results;
E7's events by day mark; and the peaker events. Everything else the audit
writes (`summary.json`, the event rows, `run_info.json`) stays internal.

Method choices §10 leaves open, made here before any confirmatory value is
read and logged in PLAN §14:

- A portfolio is a BMRS lead party (§5.4's main grouping), read from the BM
  unit list the pull saves. A unit with no lead party counts towards no
  floor.
- The events a count involves are the ones it counts. A (*t*, *p*) count
  involves *p*'s portfolio and every passed-over battery of the event; a
  (*t*, *p*, *b*) count involves *p*'s portfolio and *b* alone.
- A peaker portfolio is a lead party whose gas units in the run are all
  peakers (§5.4). A peaker count involves the peaker portfolios of its
  events.
- A zero names no event. It is published when the run's events taken
  together meet the gas and battery floors, so that a zero cannot single out
  a group with few portfolios. A zero peaker count is judged by the run's
  peaker portfolios, since "no peaker event" describes every one of them.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from cmpd.definitions import DisclosureRules, EventAuditRules
from cmpd.disclosure import Cell, Published, Sum, disclose
from cmpd.event_audit import (
    BatteryTests,
    Event,
    Result,
    RunSpec,
    UnitData,
    settlement_of,
)

PUBLIC_FILE = "counts_public.tsv"
EVENTS_T_P = "events t_p"
EVENTS_T_P_B = "events t_p_b"
NEAR_LIMIT = "near_limit"
PEAKER = "peaker events t_p"
BATTERY_TESTS = ("E1", "E3", "E4", "E4_whole")
EVENT_TESTS = ("E2",)
E7_PARTS = ("marked", "unmarked", "day_missing")
E7_HEADLINE = "E7 marked headline ruled_out t_p"


def rules_for(audit: EventAuditRules) -> DisclosureRules:
    """The event audit's floors as `cmpd.disclosure` reads them."""
    return DisclosureRules(
        min_gas_portfolios=audit.min_gas_portfolios,
        min_peaker_portfolios=audit.min_peaker_portfolios,
        joint_extra_gas_portfolios=0,
        min_battery_lead_parties=audit.min_battery_lead_parties,
    )


@dataclass(frozen=True)
class Owners:
    """Lead party by unit, and the run's peaker portfolios."""

    lead: Mapping[str, str]
    peaker_portfolios: frozenset[str]


def owners_for(
    spec: RunSpec, units: Mapping[str, UnitData], leads: Mapping[str, str]
) -> Owners:
    """Each unit's lead party; peaker portfolios among the run's gas units."""
    found = {u: lead for u, lead in leads.items() if lead.strip()}
    gas: dict[str, list[bool]] = {}
    for data in units.values():
        unit = data.unit
        if unit.role not in spec.gas_roles:
            continue
        if unit.side != "inside" and not spec.include_unassigned:
            continue
        lead = found.get(unit.bm_unit)
        if lead is not None:
            gas.setdefault(lead, []).append(unit.peaker)
    peakers = frozenset(lead for lead, tags in gas.items() if all(tags))
    return Owners(found, peakers)


@dataclass(frozen=True)
class Involved:
    """The portfolios and lead parties a count's events involve."""

    gas: frozenset[str]
    batteries: frozenset[str]
    peakers: frozenset[str]


def involved(
    rows: Iterable[tuple[Event, Sequence[BatteryTests]]], owners: Owners
) -> Involved:
    """Who the counted events (and, for each, the counted batteries) involve."""
    gas: set[str] = set()
    batteries: set[str] = set()
    for event, counted in rows:
        lead = owners.lead.get(event.gas_unit)
        if lead is not None:
            gas.add(lead)
        batteries.update(
            owners.lead[b.bm_unit] for b in counted if b.bm_unit in owners.lead
        )
    return Involved(
        frozenset(gas), frozenset(batteries), frozenset(gas) & owners.peaker_portfolios
    )


def _cell(
    name: str,
    rows: Sequence[tuple[Event, Sequence[BatteryTests]]],
    value: int,
    everyone: Involved,
    owners: Owners,
    peaker: bool = False,
) -> Cell:
    who = involved(rows, owners) if value else everyone
    peakers = len(who.peakers if value else owners.peaker_portfolios)
    return Cell(
        name,
        float(value),
        gas_portfolios=len(who.gas),
        peaker_portfolios=peakers if peaker else None,
        battery_lead_parties=len(who.batteries),
    )


def _event_count(
    name: str,
    events: Sequence[Event],
    everyone: Involved,
    owners: Owners,
    peaker: bool = False,
) -> Cell:
    rows = [(e, e.batteries) for e in events]
    return _cell(name, rows, len(events), everyone, owners, peaker)


def _pair_count(
    name: str,
    rows: Sequence[tuple[Event, BatteryTests]],
    everyone: Involved,
    owners: Owners,
) -> Cell:
    pairs = [(e, (b,)) for e, b in rows]
    return _cell(name, pairs, len(rows), everyone, owners)


def _battery_result(battery: BatteryTests, test: str) -> Result:
    return battery.e4_whole if test == "E4_whole" else getattr(battery, test.lower())


def cells_and_sums(
    events: Sequence[Event],
    owners: Owners,
    tolerance: float,
    marked_days: Mapping[date, bool] | None,
) -> tuple[list[Cell], list[Sum]]:
    """Every public event count of one run, and the totals its cells add to."""
    everyone = involved([(e, e.batteries) for e in events], owners)
    pairs = [(e, b) for e in events for b in e.batteries]
    cells = [
        _event_count(EVENTS_T_P, events, everyone, owners),
        _pair_count(EVENTS_T_P_B, pairs, everyone, owners),
        _event_count(PEAKER, [e for e in events if e.peaker], everyone, owners, True),
    ]
    sums: list[Sum] = []
    results = [r.value for r in Result]
    for test in (*BATTERY_TESTS, *EVENT_TESTS):
        for r in Result:
            chosen = [e for e in events if e.any_result(test) is r]
            cells.append(
                _event_count(f"{test} {r.value} t_p", chosen, everyone, owners)
            )
            if test in EVENT_TESTS:
                rows = [(e, b) for e in chosen for b in e.batteries]
            else:
                rows = [(e, b) for e, b in pairs if _battery_result(b, test) is r]
            cells.append(_pair_count(f"{test} {r.value} t_p_b", rows, everyone, owners))
        sums.append(Sum(EVENTS_T_P, tuple(f"{test} {v} t_p" for v in results)))
        sums.append(Sum(EVENTS_T_P_B, tuple(f"{test} {v} t_p_b" for v in results)))
    for rule in ("headline", "pooled"):
        for r in Result:
            chosen = [
                e
                for e in events
                if (
                    e.headline_result()
                    if rule == "headline"
                    else e.pooled_result(tolerance)
                )
                is r
            ]
            cells.append(
                _event_count(f"{rule} {r.value} t_p", chosen, everyone, owners)
            )
        sums.append(Sum(EVENTS_T_P, tuple(f"{rule} {v} t_p" for v in results)))
    if marked_days is not None:
        by_mark: dict[str, list[Event]] = {part: [] for part in E7_PARTS}
        for e in events:
            day = settlement_of(e.start)[0]
            part = (
                "day_missing"
                if day not in marked_days
                else "marked"
                if marked_days[day]
                else "unmarked"
            )
            by_mark[part].append(e)
        for part in E7_PARTS:
            cells.append(
                _event_count(f"E7 {part} t_p", by_mark[part], everyone, owners)
            )
        sums.append(Sum(EVENTS_T_P, tuple(f"E7 {p} t_p" for p in E7_PARTS)))
        on_marked = [e for e in by_mark["marked"] if e.headline]
        cells.append(_event_count(E7_HEADLINE, on_marked, everyone, owners))
    return cells, sums


def public_counts(
    near_limit: int,
    events: Sequence[Event],
    owners: Owners,
    rules: DisclosureRules,
    tolerance: float,
    marked_days: Mapping[date, bool] | None,
) -> tuple[Published, ...]:
    """One run's public counts: the near-limit count, then every event count
    published or withheld with its reason (PLAN §10)."""
    cells, sums = cells_and_sums(events, owners, tolerance, marked_days)
    return (
        Published(NEAR_LIMIT, float(near_limit), ""),
        *disclose(cells, sums, rules),
    )


def write_public(path: Path, runs: Sequence[tuple[str, Sequence[Published]]]) -> None:
    """counts_public.tsv: run, count, value, and why a withheld value is."""
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(["run", "count", "value", "withheld_because"])
        for run, published in runs:
            for p in published:
                value = "" if p.value is None else str(round(p.value))
                writer.writerow([run, p.name, value, p.reason])


def read_public(path: Path) -> dict[tuple[str, str], int | None]:
    """counts_public.tsv back: (run, count) to its value, None if withheld."""
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    return {
        (r["run"], r["count"]): None if r["value"] == "" else int(r["value"])
        for r in rows
    }
