"""Known-answer tests for the event audit's public counts (PLAN §10, §5.7)."""

from __future__ import annotations

import csv
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from cmpd.audit_disclosure import (
    EVENTS_T_P,
    NEAR_LIMIT,
    PEAKER,
    PUBLIC_FILE,
    Owners,
    cells_and_sums,
    owners_for,
    public_counts,
    read_public,
    rules_for,
    write_public,
)
from cmpd.definitions import DisclosureRules, read_event_audit
from cmpd.disclosure import Cell, DisclosureError, own_reason
from cmpd.event_audit import (
    BatteryTests,
    Event,
    Result,
    RunSpec,
    UnitData,
    run_audit,
)
from cmpd.pull import CONFIG, AuditUnit, UnitRole

ROOT = Path(__file__).resolve().parents[1]
T = datetime(2027, 1, 15, 17, 0, tzinfo=UTC)
RULES = DisclosureRules(3, 3, 0, min_battery_lead_parties=3)
SPEC = RunSpec("r", frozenset({UnitRole.GAS}), frozenset({UnitRole.BATTERY}), True)
R, N, C = Result.RULED_OUT, Result.NOT_RULED_OUT, Result.CANNOT


def _battery(name: str, e1: Result = R, e3: Result = R, e4: Result = R) -> BatteryTests:
    return BatteryTests(name, "zero", e1, e3, e4, 50.0, 50.0, 10.0, "mdo", e4)


def _event(
    gas: str,
    batteries: tuple[BatteryTests, ...],
    minutes: int = 0,
    e2: Result = R,
    peaker: bool = False,
) -> Event:
    start = T + timedelta(minutes=minutes)
    return Event(start, gas, peaker, 20.0, 20.0, 100.0, e2, "", batteries)


LEADS = {
    "G1": "Gas A",
    "G2": "Gas B",
    "G3": "Gas C",
    "B1": "Batt X",
    "B2": "Batt Y",
    "B3": "Batt Z",
}
OWNERS = Owners(LEADS, frozenset())
THREE_BATTERIES = (_battery("B1"), _battery("B2"), _battery("B3"))


def _published(events: list[Event], owners: Owners = OWNERS) -> dict[str, float | None]:
    return {p.name: p.value for p in public_counts(7, events, owners, RULES, 0.5, None)}


def test_the_config_floors_reach_the_rules() -> None:
    audit = read_event_audit(ROOT / CONFIG)
    rules = rules_for(audit)
    assert (
        rules.min_gas_portfolios,
        rules.min_battery_lead_parties,
        rules.min_peaker_portfolios,
    ) == (3, 3, 3)


def test_battery_floor_withholds_and_needs_a_rule() -> None:
    assert own_reason(Cell("a", 1, 3, battery_lead_parties=3), RULES) == ""
    assert "battery lead parties" in own_reason(
        Cell("a", 1, 3, battery_lead_parties=2), RULES
    )
    with pytest.raises(DisclosureError):
        own_reason(Cell("a", 1, 3, battery_lead_parties=3), DisclosureRules(3, 3, 0))


def test_counts_with_three_portfolios_and_three_battery_parties_are_published() -> None:
    events = [
        _event(g, THREE_BATTERIES, i * 30) for i, g in enumerate(LEADS) if g[0] == "G"
    ]
    got = _published(events)
    assert got[NEAR_LIMIT] == 7
    assert got[EVENTS_T_P] == 3
    assert got["headline ruled_out t_p"] == 3
    assert got["E1 ruled_out t_p_b"] == 9


def test_one_portfolio_withholds_its_count_and_a_complement() -> None:
    """Two gas portfolios' events not ruled out, one portfolio's ruled out:
    the ruled-out count names one portfolio, so it goes, and a second cell of
    the same total goes with it so it cannot be found by subtraction."""
    events = [
        _event("G1", THREE_BATTERIES, 0),
        _event("G2", THREE_BATTERIES, 30),
        _event(
            "G3", (_battery("B1", e1=N), _battery("B2", e1=N), _battery("B3", e1=N)), 60
        ),
    ]
    got = _published(events)
    assert got[EVENTS_T_P] == 3
    assert got["E1 ruled_out t_p"] is None  # G1 and G2 only: two portfolios
    assert got["E1 not_ruled_out t_p"] is None  # G3 alone
    # E3 ruled out everywhere: all three portfolios, so published.
    assert got["E3 ruled_out t_p"] == 3


def test_battery_lead_parties_are_counted_per_counted_battery() -> None:
    """A (t, p, b) count involves b alone, so two battery lead parties fail
    the floor even when the events had three."""
    batteries = (_battery("B1", e4=N), _battery("B2", e4=N), _battery("B3"))
    events = [_event(g, batteries, i * 30) for i, g in enumerate(("G1", "G2", "G3"))]
    got = _published(events)
    assert got["E4 not_ruled_out t_p_b"] is None
    assert got["E4 ruled_out t_p"] == 3  # involves every passed-over battery


def test_a_zero_is_published_when_the_run_meets_the_floors() -> None:
    events = [
        _event(g, THREE_BATTERIES, i * 30) for i, g in enumerate(("G1", "G2", "G3"))
    ]
    got = _published(events)
    assert got["headline not_ruled_out t_p"] == 0
    assert got["E2 not_ruled_out t_p"] == 0


def test_a_run_below_the_floors_publishes_no_event_count() -> None:
    events = [_event("G1", THREE_BATTERIES), _event("G2", THREE_BATTERIES, 30)]
    got = _published(events)
    assert got[NEAR_LIMIT] == 7
    assert {k: v for k, v in got.items() if k != NEAR_LIMIT and v is not None} == {}


def test_peaker_counts_need_three_peaker_portfolios() -> None:
    events = [
        _event(g, THREE_BATTERIES, i * 30, peaker=True)
        for i, g in enumerate(("G1", "G2", "G3"))
    ]
    two = Owners(LEADS, frozenset({"Gas A", "Gas B"}))
    three = Owners(LEADS, frozenset({"Gas A", "Gas B", "Gas C"}))
    assert _published(events, two)[PEAKER] is None
    assert _published(events, three)[PEAKER] == 3
    # A zero peaker count is judged by the run's peaker portfolios.
    plain = [replace_peaker(e) for e in events]
    assert _published(plain, Owners(LEADS, frozenset({"Gas A"})))[PEAKER] is None
    assert _published(plain, three)[PEAKER] == 0


def replace_peaker(event: Event) -> Event:
    return Event(
        event.start,
        event.gas_unit,
        False,
        event.gas_energy_mwh,
        event.gas_energy_whole_acceptance_mwh,
        event.gas_price,
        event.e2,
        event.e2_reason,
        event.batteries,
    )


def test_owners_need_every_gas_unit_of_a_lead_party_to_be_a_peaker() -> None:
    units = {
        u.bm_unit: UnitData(u)
        for u in (
            AuditUnit("P1", UnitRole.GAS, "inside", peaker=True),
            AuditUnit("P2", UnitRole.GAS, "inside", peaker=True),
            AuditUnit("C1", UnitRole.GAS, "inside"),
            AuditUnit("E1", UnitRole.GAS, "unassigned", peaker=True),
            AuditUnit("X1", UnitRole.GAS, "inside", peaker=True),
        )
    }
    leads = {"P1": "Peak", "P2": "Mixed", "C1": "Mixed", "E1": "Brack", "X1": " "}
    inside = owners_for(SPEC, units, leads)
    assert inside.peaker_portfolios == frozenset({"Peak", "Brack"})
    assert "X1" not in inside.lead  # no lead party: counts towards no floor
    outside = owners_for(
        RunSpec("o", SPEC.gas_roles, SPEC.battery_roles, False), units, leads
    )
    assert outside.peaker_portfolios == frozenset({"Peak"})


def test_sums_tie_every_result_to_the_event_totals() -> None:
    events = [_event("G1", THREE_BATTERIES)]
    marked = {date(2027, 1, 15): True}
    cells, sums = cells_and_sums(events, OWNERS, 0.5, marked)
    names = {c.name for c in cells}
    for s in sums:
        assert s.total in names and set(s.parts) <= names
    totals = {s.total for s in sums}
    assert totals == {EVENTS_T_P, "events t_p_b"}
    assert "E7 marked t_p" in names


def test_public_file_round_trips(tmp_path: Path) -> None:
    events = [
        _event(g, THREE_BATTERIES, i * 30) for i, g in enumerate(("G1", "G2", "G3"))
    ]
    path = tmp_path / PUBLIC_FILE
    write_public(path, [("r", public_counts(7, events, OWNERS, RULES, 0.5, None))])
    back = read_public(path)
    assert back[("r", EVENTS_T_P)] == 3
    assert back[("r", NEAR_LIMIT)] == 7


def _write(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def test_run_audit_writes_public_counts_only_with_lead_parties(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    _write(
        raw / "flows" / "SEIMPPR23" / "2025-01-01.jsonl",
        [
            {
                "Date_ Time GMT_BST": "2025-01-15T17:00:00",
                "Flow_MW": 10,
                "Limit_MW": 1000,
            }
        ],
    )
    out = tmp_path / "out"
    run_audit(ROOT, raw, out)
    info = json.loads((out / "run_info.json").read_text(encoding="utf-8"))
    assert info["public_counts"].startswith("not written")
    assert not (out / PUBLIC_FILE).exists()
    _write(
        raw / "reference" / "bmunits.jsonl",
        [{"elexonBmUnit": "T_GRAI-6", "leadPartyName": "Uniper UK Limited"}],
    )
    run_audit(ROOT, raw, out)
    info = json.loads((out / "run_info.json").read_text(encoding="utf-8"))
    assert info["public_counts"] == PUBLIC_FILE
    with (out / PUBLIC_FILE).open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    primary = {r["count"]: r for r in rows if r["run"] == "primary_enfield_inside"}
    assert primary[NEAR_LIMIT]["value"] == "0"
    # No events: the run meets no floor, so even its zeros are withheld.
    assert primary[EVENTS_T_P]["value"] == ""
    assert primary[EVENTS_T_P]["withheld_because"].startswith("fewer than 3")
