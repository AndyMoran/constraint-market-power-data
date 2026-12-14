"""Known-answer tests for the event audit (PLAN §5.7, §7's synthetic cases)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from cmpd.event_audit import (
    Acceptance,
    MelNotice,
    OfferPair,
    Result,
    RunSpec,
    Segment,
    UnitData,
    battery_status,
    build_events,
    covered_acceptances,
    declared_energy,
    e2_result,
    energy_above_pn,
    governing,
    headroom,
    marked_days_from,
    near_limit_periods,
    run_audit,
    run_specs,
    settlement_of,
)
from cmpd.pull import AuditUnit, UnitRole

ROOT = Path(__file__).resolve().parents[1]
T = datetime(2025, 1, 15, 17, 0, tzinfo=UTC)  # settlement 2025-01-15 period 35
END = T + timedelta(minutes=30)
GATE = timedelta(minutes=60)
SPEC = RunSpec(
    "primary", frozenset({UnitRole.GAS}), frozenset({UnitRole.BATTERY}), True
)


def _flat(
    level: float, start: datetime = T - timedelta(hours=26), hours: int = 28
) -> Segment:
    return Segment(start, start + timedelta(hours=hours), level, level)


def _gas(
    pn: float = 100.0,
    accepted: float = 140.0,
    issued: datetime = T - timedelta(minutes=20),
    starts: datetime = T,
    so_flag: bool = True,
    mnzt: list[tuple[datetime, float]] | None = None,
) -> UnitData:
    unit = UnitData(AuditUnit("T_GAS-1", UnitRole.GAS, "inside"))
    unit.pn = [_flat(pn)]
    seg = Segment(starts, END, accepted, accepted)
    unit.acceptances = (Acceptance(7, issued, so_flag, (seg,)),)
    unit.mnzt = mnzt or []
    return unit


def _battery(
    name: str, price: float, level: float, mel: float = 50.0, pn: float = 0.0
) -> UnitData:
    unit = UnitData(AuditUnit(name, UnitRole.BATTERY, "inside"))
    unit.pn = [_flat(pn)]
    unit.mel = [MelNotice(_flat(mel), T - timedelta(days=1), 1)]
    unit.bod = {
        settlement_of(T): [
            OfferPair(1, level, price, price - 5),
            OfferPair(-1, -level, price - 10, price - 20),
        ]
    }
    return unit


def _prices(price: float) -> dict[tuple[date, int], list[dict[str, Any]]]:
    return {
        settlement_of(T): [
            {
                "bmUnit": "T_GAS-1",
                "acceptanceNumber": 7,
                "bidOfferPairId": 1,
                "offerPrice": price,
            }
        ]
    }


def _events(units: list[UnitData], price: float = 100.0, spec: RunSpec = SPEC) -> Any:
    return build_events(
        spec,
        [T],
        {u.unit.bm_unit: u for u in units},
        _prices(price),
        0.5,
        0.01,
        GATE,
    )


# --- Time -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("start", "expected"),
    [
        (datetime(2024, 11, 6, 0, 0, tzinfo=UTC), (date(2024, 11, 6), 1)),
        (datetime(2025, 1, 15, 17, 0, tzinfo=UTC), (date(2025, 1, 15), 35)),
        # 30 Mar 2025: clocks go forward at 01:00 GMT, so 02:00 UTC is period 5.
        (datetime(2025, 3, 30, 2, 0, tzinfo=UTC), (date(2025, 3, 30), 5)),
        (datetime(2025, 3, 30, 23, 0, tzinfo=UTC), (date(2025, 3, 31), 1)),
    ],
)
def test_settlement_of_follows_uk_local_days(
    start: datetime, expected: tuple[date, int]
) -> None:
    assert settlement_of(start) == expected


# --- Near-limit half-hours ------------------------------------------------------


def _flow(when: str, flow: float, limit: float) -> dict[str, object]:
    return {"Date_ Time GMT_BST": when, "Flow_MW": flow, "Limit_MW": limit}


def test_near_limit_needs_98_percent_of_a_positive_limit_and_drops_duplicates() -> None:
    rows = [
        _flow("2025-01-15T17:00:00", 980, 1000),
        _flow("2025-01-15T17:30:00", 979.9, 1000),
        _flow("2025-01-15T18:00:00", 500, 0),
        _flow("2025-01-15T18:30:00", 990, 1000),
        _flow("2025-01-15T18:30:00", 990, 1000),
        _flow("2025-07-15T17:00:00", 980, 1000),  # BST: 16:00 UTC
    ]
    periods = near_limit_periods(rows, Fraction(98, 100))
    assert periods.near_limit == (T, datetime(2025, 7, 15, 16, 0, tzinfo=UTC))
    assert (
        periods.rows,
        periods.duplicated,
        periods.limit_not_positive,
        periods.below,
    ) == (
        5,
        1,
        1,
        1,
    )


# --- Levels and energies ------------------------------------------------------------


def test_the_latest_acceptance_governs_and_energy_is_above_pn() -> None:
    gas = _gas()
    later = Acceptance(9, T, True, (Segment(T + timedelta(minutes=15), END, 120, 120),))
    gas.acceptances = (*gas.acceptances, later)
    assert governing(gas.acceptances, T + timedelta(minutes=20)) is later
    # 40 MW for 15 minutes, then 20 MW for 15 minutes: 10 + 5 MWh.
    assert energy_above_pn(gas, T, END, flagged_only=True) == pytest.approx(15.0)


def test_headroom_is_offer_levels_capped_by_mel_minus_pn_and_floored_at_zero() -> None:
    assert headroom(_battery("B", 50, 30, mel=50), T, END) == pytest.approx(15.0)
    assert headroom(_battery("B", 50, 80, mel=50), T, END) == pytest.approx(25.0)
    assert headroom(_battery("B", 50, 30, mel=50, pn=60), T, END) == pytest.approx(0.0)
    # A charging battery: headroom above MEL x 0.5 h.
    assert headroom(_battery("B", 50, 80, mel=50, pn=-30), T, END) == pytest.approx(
        40.0
    )
    assert declared_energy(_battery("B", 50, 80, mel=50), T, END) == pytest.approx(25.0)


def test_mel_applies_each_notice_from_the_instant_it_was_made() -> None:
    battery = _battery("B", 50, 30, mel=50)
    battery.mel.append(MelNotice(_flat(0), T + timedelta(minutes=6), 2))
    # 50 MW for 6 minutes, then 0: 5 MWh.
    assert declared_energy(battery, T, END) == pytest.approx(5.0)


def test_a_rolling_mel_notified_minutes_ahead_covers_the_whole_half_hour() -> None:
    battery = _battery("B", 50, 30)
    battery.mel = [
        MelNotice(
            Segment(T + timedelta(minutes=m), T + timedelta(minutes=m + 10), 40, 40),
            T + timedelta(minutes=m - 2),
            m,
        )
        for m in (0, 10, 20)
    ]
    assert declared_energy(battery, T, END) == pytest.approx(20.0)


def test_missing_mel_cannot_be_tested() -> None:
    battery = _battery("B", 50, 30)
    battery.mel = []
    assert headroom(battery, T, END) is None


# --- Batteries -------------------------------------------------------------------


def test_battery_status() -> None:
    assert battery_status(_battery("B", 50, 30), T, END) == "passed_over"
    assert battery_status(_battery("B", 50, 0), T, END) == "no_offer"
    instructed = _battery("B", 50, 30)
    instructed.acceptances = (Acceptance(1, T, False, (Segment(T, END, 20, 20),)),)
    assert battery_status(instructed, T, END) == "instructed"
    bid = _battery("B", 50, 30)
    bid.acceptances = (Acceptance(1, T, False, (Segment(T, END, -20, -20),)),)
    assert battery_status(bid, T, END) == "instructed_opposite"


# --- E2 ------------------------------------------------------------------------------


def test_e2_ruled_out_for_a_running_unit_called_after_gate_closure() -> None:
    gas = _gas()
    assert e2_result(gas, gas.acceptances, T, GATE) == (Result.RULED_OUT, "")


def test_e2_not_ruled_out_when_called_before_the_battery_gate_closure() -> None:
    gas = _gas(issued=T - timedelta(minutes=61))
    result = e2_result(gas, gas.acceptances, T, GATE)
    assert result == (Result.NOT_RULED_OUT, "issued_before_battery_gate_closure")


def test_e2_not_ruled_out_inside_mnzt_after_a_rise_from_zero() -> None:
    gas = _gas(
        pn=0,
        starts=T - timedelta(minutes=20),
        issued=T - timedelta(minutes=30),
        mnzt=[(T - timedelta(days=1), 60.0)],
    )
    assert e2_result(gas, gas.acceptances, T, GATE)[0] is Result.NOT_RULED_OUT
    after = _gas(
        pn=0,
        starts=T - timedelta(minutes=70),
        issued=T - timedelta(minutes=55),
        mnzt=[(T - timedelta(days=1), 60.0)],
    )
    assert e2_result(after, after.acceptances, T, GATE)[0] is Result.RULED_OUT


def test_e2_cannot_be_tested_without_mnzt_after_a_rise_from_zero() -> None:
    gas = _gas(pn=0, starts=T - timedelta(minutes=20), issued=T - timedelta(minutes=30))
    assert e2_result(gas, gas.acceptances, T, GATE) == (Result.CANNOT, "mnzt_missing")


# --- Events, the two-battery case (PLAN §7) ------------------------------------------


def test_two_cheap_small_batteries_are_pooled_but_not_headline() -> None:
    """Gas 40 MW above PN (20 MWh) at £100; two batteries at £50 and £60 each
    offer 30 MW (15 MWh). Neither alone covers it; together they do. A third,
    dear battery has room but fails E1. Explanations are never mixed across
    batteries in the headline."""
    units = [
        _gas(),
        _battery("B_A", 50, 30, mel=30),
        _battery("B_B", 60, 30, mel=30),
        _battery("B_C", 150, 100, mel=100),
    ]
    events, _ = _events(units)
    (event,) = events
    assert event.gas_energy_mwh == pytest.approx(20.0)
    assert event.gas_price == 100
    assert event.any_result("E1") is Result.RULED_OUT
    assert event.any_result("E3") is Result.RULED_OUT  # by B_C only
    assert not event.headline
    assert event.pooled(0.5)
    by_name = {b.bm_unit: b for b in event.batteries}
    assert by_name["B_C"].e1 is Result.NOT_RULED_OUT
    assert by_name["B_A"].e3 is Result.NOT_RULED_OUT


def test_one_cheap_large_battery_makes_a_headline_event() -> None:
    events, _ = _events([_gas(), _battery("B_A", 50, 60, mel=60)])
    assert events[0].headline
    assert events[0].pooled(0.5)


def test_a_price_tie_leaves_e1_not_ruled_out() -> None:
    events, _ = _events([_gas(), _battery("B_A", 100, 60, mel=60)], price=100.0)
    assert events[0].batteries[0].e1 is Result.NOT_RULED_OUT
    assert not events[0].headline


def test_no_price_row_means_e1_cannot_be_tested() -> None:
    events, _ = build_events(
        SPEC,
        [T],
        {u.unit.bm_unit: u for u in [_gas(), _battery("B_A", 50, 60, mel=60)]},
        {},
        0.5,
        0.01,
        GATE,
    )
    assert events[0].any_result("E1") is Result.CANNOT


def test_unflagged_acceptances_are_counted_beside_and_used_only_in_their_run() -> None:
    units = [_gas(so_flag=False), _battery("B_A", 50, 60, mel=60)]
    events, beside = _events(units)
    assert events == ()
    assert beside["gas_acceptances_without_so_flag"] == 1
    unflagged = RunSpec(
        "unflagged",
        frozenset({UnitRole.GAS}),
        frozenset({UnitRole.BATTERY}),
        True,
        require_so_flag=False,
    )
    events, _ = _events(units, spec=unflagged)
    assert len(events) == 1


def _replaced_by_unflagged() -> UnitData:
    """Flagged 7 asks 140 MW all half-hour; unflagged 9 replaces it after 2 min.

    The shape seen at Enfield on 4 Mar 2025: the flagged acceptance is in
    force for only two minutes.
    """
    gas = _gas()
    later = Acceptance(9, T, False, (Segment(T + timedelta(minutes=2), END, 140, 140),))
    gas.acceptances = (*gas.acceptances, later)
    return gas


COVERING = RunSpec(
    "flagged_covering",
    frozenset({UnitRole.GAS}),
    frozenset({UnitRole.BATTERY}),
    True,
    flag_covers=True,
)


def test_covering_counts_energy_while_any_flagged_acceptance_covers_t() -> None:
    gas = _replaced_by_unflagged()
    # In force: 40 MW above PN for 2 minutes only.
    assert energy_above_pn(gas, T, END, flagged_only=True) == pytest.approx(40 / 30)
    # Covered: 40 MW above PN for the whole half-hour.
    covered = energy_above_pn(gas, T, END, flagged_only=True, covering=True)
    assert covered == pytest.approx(20.0)
    assert [a.number for a in covered_acceptances(gas, T, END)] == [7, 9]


def test_covering_run_widens_energy_but_not_the_primary_run() -> None:
    battery = _battery("B_A", 50, 60, mel=60)
    primary, _ = _events([_replaced_by_unflagged(), battery])
    covering, _ = _events([_replaced_by_unflagged(), battery], spec=COVERING)
    assert primary[0].gas_energy_mwh == pytest.approx(40 / 30)
    assert covering[0].gas_energy_mwh == pytest.approx(20.0)
    assert {s.name for s in run_specs()} >= {
        "flagged_covering_enfield_inside",
        "flagged_covering_enfield_outside",
    }


def test_covering_needs_a_flagged_acceptance() -> None:
    units = [_gas(so_flag=False), _battery("B_A", 50, 60, mel=60)]
    events, _ = _events(units, spec=COVERING)
    assert events == ()


def test_a_gas_step_below_the_energy_tolerance_is_reported_apart() -> None:
    # 40 MW above PN for the last 40 seconds: 0.44 MWh, under 0.5 MWh.
    gas = _gas(starts=END - timedelta(seconds=40))
    events, beside = _events([gas, _battery("B_A", 50, 60, mel=60)])
    assert events == ()
    assert beside["gas_energy_below_tolerance"] == 1


def test_no_passed_over_battery_means_no_event() -> None:
    events, beside = _events([_gas(), _battery("B_A", 50, 0)])
    assert events == ()
    assert beside["battery_no_offer"] == 1


# --- End to end, through saved files ----------------------------------------------


def _write(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def _span(level: float) -> dict[str, object]:
    return {
        "timeFrom": "2025-01-15T15:00:00Z",
        "timeTo": "2025-01-15T19:00:00Z",
        "levelFrom": level,
        "levelTo": level,
    }


def test_run_audit_reads_saved_files_and_writes_counts(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    _write(
        raw / "flows" / "SEIMPPR23" / "2025-01-01.jsonl",
        [
            _flow("2025-01-15T17:00:00", 990, 1000),
            _flow("2025-01-15T17:30:00", 10, 1000),
        ],
    )
    bmrs = raw / "bmrs"
    _write(bmrs / "PN" / "E_CROYD-2" / "2025-01-01.jsonl", [_span(0)])
    _write(
        bmrs / "BOALF" / "E_CROYD-2" / "2025-01-01.jsonl",
        [
            {
                "acceptanceNumber": 7,
                "acceptanceTime": "2025-01-15T16:40:00Z",
                "soFlag": True,
                "timeFrom": "2025-01-15T17:00:00Z",
                "timeTo": "2025-01-15T17:30:00Z",
                "levelFrom": 40,
                "levelTo": 40,
            }
        ],
    )
    _write(bmrs / "PN" / "T_SANDB-1" / "2025-01-01.jsonl", [_span(0)])
    _write(
        bmrs / "MELS" / "T_SANDB-1" / "2025-01-01.jsonl",
        [{**_span(100), "notificationTime": "2025-01-14T00:00:00Z"}],
    )
    _write(
        bmrs / "BOD" / "T_SANDB-1" / "2025-01-01.jsonl",
        [
            {
                "settlementDate": "2025-01-15",
                "settlementPeriod": 35,
                "pairId": 1,
                "levelFrom": 100,
                "offer": 70,
                "bid": 60,
            }
        ],
    )
    _write(
        raw / "acceptance_prices" / "2025-01-15" / "35.jsonl",
        [
            {
                "bmUnit": "E_CROYD-2",
                "acceptanceNumber": 7,
                "bidOfferPairId": 1,
                "offerPrice": 120,
            }
        ],
    )
    out = tmp_path / "out"
    summaries = {s["run"]: s for s in run_audit(ROOT, raw, out)}
    primary = summaries["primary_enfield_inside"]
    assert primary["near_limit"] == 1
    assert primary["events_t_p"] == 1
    # Croydon started from zero 0 minutes before t: E2 is ruled out (no rise before t).
    assert primary["unexplained_headline"] == 1
    assert primary["peaker_events_not_published"] == 1
    assert (out / "summary.json").exists()
    info = json.loads((out / "run_info.json").read_text(encoding="utf-8"))
    assert info["files"] == 7  # flows, PN x2, BOALF, MELS, BOD, prices
    assert len(info["inputs_sha256"]) == 64
    rows = (out / "primary_enfield_inside_t_p_b.csv").read_text(encoding="utf-8")
    assert "T_SANDB-1" in rows
    assert primary["E7"] == "not_computed: Constraint Breakdown not yet pulled"
    _write(
        raw / "constraint_breakdown" / "2024-11-06.jsonl",
        [
            {
                "Date": "2025-01-15",
                "Reducing largest loss cost": 0,
                "Increasing system inertia cost": 0,
                "Voltage constraints cost": 120.5,
            }
        ],
    )
    marked = {s["run"]: s for s in run_audit(ROOT, raw, out)}["primary_enfield_inside"]
    assert marked["E7"] == {
        "result": "cannot_be_tested",
        "events_on_marked_days": 1,
        "events_on_unmarked_days": 0,
        "events_day_missing": 0,
        "unexplained_headline_on_marked_days": 1,
    }


# --- Acceptance prices through the access module --------------------------------


def test_acceptance_prices_are_values_and_need_the_open_window() -> None:
    from cmpd.access import (
        AcceptancePrices,
        AccessError,
        AccessPolicy,
        DateWindow,
        FreezeState,
        ValueReadBeforeFreeze,
        prepare,
    )

    window = DateWindow("method_development", date(2024, 11, 6), date(2025, 3, 31))
    open_ = AccessPolicy(FreezeState(False, "v1.0-freeze", False), window)
    closed = AccessPolicy(FreezeState(False, "v1.0-freeze", False), None)
    prepared = prepare(AcceptancePrices(date(2025, 1, 15), 35), open_)
    assert "/balancing/settlement/acceptances/all/2025-01-15/35" in prepared.url
    assert "offerPrice" in prepared.expected_fields
    with pytest.raises(ValueReadBeforeFreeze):
        prepare(AcceptancePrices(date(2025, 1, 15), 35), closed)
    with pytest.raises(ValueReadBeforeFreeze):
        prepare(AcceptancePrices(date(2025, 4, 1), 1), open_)
    with pytest.raises(AccessError, match="period"):
        prepare(AcceptancePrices(date(2025, 1, 15), 51), open_)


def test_prices_command_saves_each_candidate_period_once(tmp_path: Path) -> None:
    import shutil
    import subprocess

    from cmpd.access import Response
    from cmpd.event_audit import main

    git = shutil.which("git")
    assert git is not None
    subprocess.run([git, "init", "-q", str(tmp_path)], check=True)
    for part in (
        "config/preregistration.yaml",
        "data/reference/bmu_hand_table_seimppr23.csv",
    ):
        target = tmp_path / part
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / part, target)
    raw = tmp_path / "data" / "raw" / "method_window"
    _write(
        raw / "flows" / "SEIMPPR23" / "a.jsonl",
        [_flow("2025-01-15T17:00:00", 990, 1000)],
    )
    _write(
        raw / "bmrs" / "BOALF" / "E_CROYD-2" / "a.jsonl",
        [
            {
                "acceptanceNumber": 7,
                "acceptanceTime": "2025-01-15T16:40:00Z",
                "soFlag": True,
                "timeFrom": "2025-01-15T17:00:00Z",
                "timeTo": "2025-01-15T17:30:00Z",
                "levelFrom": 40,
                "levelTo": 40,
            }
        ],
    )
    calls: list[str] = []

    def send(url: str, timeout_s: float) -> Response:
        calls.append(url)
        row = {"bmUnit": "E_CROYD-2", "acceptanceNumber": 7, "offerPrice": 120}
        return Response(200, json.dumps({"data": [row]}).encode())

    import io

    out = io.StringIO()
    assert main(["prices"], repo_root=tmp_path, transport=send, out=out) == 0
    assert "fetched 1" in out.getvalue()
    assert (raw / "acceptance_prices" / "2025-01-15" / "35.jsonl").exists()
    out = io.StringIO()
    main(["prices"], repo_root=tmp_path, transport=send, out=out)
    assert "already saved 1" in out.getvalue()
    assert len(calls) == 1
    out = io.StringIO()
    main(["run"], repo_root=tmp_path, out=out)
    assert "primary_enfield_inside: near-limit 1" in out.getvalue()


def test_unknown_values_make_headline_and_pooled_cannot_not_no() -> None:
    cheap_unknown = _battery("B_A", 50, 60)
    cheap_unknown.mel = []
    events, _ = _events([_gas(), cheap_unknown])
    (event,) = events
    assert event.headline_result() is Result.CANNOT
    assert event.pooled_result(0.5) is Result.CANNOT
    small = _battery("B_B", 50, 10, mel=10)
    events, _ = _events([_gas(), small])
    assert events[0].headline_result() is Result.NOT_RULED_OUT
    assert events[0].pooled_result(0.5) is Result.NOT_RULED_OUT


def test_e2_not_ruled_out_ends_headline_and_pooled() -> None:
    gas = _gas(issued=T - timedelta(minutes=61))
    events, _ = _events([gas, _battery("B_A", 50, 60, mel=60)])
    assert events[0].headline_result() is Result.NOT_RULED_OUT
    assert events[0].pooled_result(0.5) is Result.NOT_RULED_OUT


def test_a_run_on_successive_acceptances_rose_once_at_its_start() -> None:
    """PN zero all day; NESO runs the unit on back-to-back acceptances from
    T - 5 h. The rise is at T - 5 h, not at the start of the last acceptance."""
    gas = _gas(pn=0, issued=T - timedelta(minutes=20))
    earlier = Acceptance(
        5, T - timedelta(hours=6), True, (Segment(T - timedelta(hours=5), T, 480, 480),)
    )
    gas.acceptances = (earlier, *gas.acceptances)
    gas.mnzt = [(T - timedelta(days=2), 360.0)]
    assert e2_result(gas, gas.acceptances[1:], T, GATE) == (
        Result.NOT_RULED_OUT,
        "inside_mnzt_after_rise_from_zero",
    )
    gas.mnzt = [(T - timedelta(days=2), 240.0)]
    assert e2_result(gas, gas.acceptances[1:], T, GATE) == (Result.RULED_OUT, "")


def test_a_rise_on_pn_alone_is_not_a_rise_under_an_acceptance() -> None:
    gas = _gas(pn=0)
    gas.pn = [
        Segment(T - timedelta(hours=26), T - timedelta(hours=1), 0, 0),
        Segment(T - timedelta(hours=1), END, 100, 100),
    ]
    assert e2_result(gas, gas.acceptances, T, GATE) == (Result.RULED_OUT, "")


def test_a_missing_level_before_t_cannot_be_tested() -> None:
    gas = _gas()
    gas.pn = [Segment(T - timedelta(hours=1), END, 100, 100)]
    assert e2_result(gas, gas.acceptances, T, GATE) == (
        Result.CANNOT,
        "level_missing_before_t",
    )


def test_a_day_is_marked_by_any_inertia_or_voltage_cost_above_zero() -> None:
    def row(
        day: str, loss: object, inertia: object, voltage: object
    ) -> dict[str, object]:
        return {
            "Date": day,
            "Reducing largest loss cost": loss,
            "Increasing system inertia cost": inertia,
            "Voltage constraints cost": voltage,
        }

    marks = marked_days_from(
        [
            row("2025-01-01", 0, 0, 0),
            row("2025-01-02", 10, 0, 0),
            row("2025-01-03", 0, 0, -5),
            row("2025-01-04", 0, None, 0),
        ]
    )
    assert marks == {
        date(2025, 1, 1): False,
        date(2025, 1, 2): True,
        date(2025, 1, 3): False,
    }


# --- E4 in the confirmatory window: MDO at gate closure (PLAN §5.3, §5.6, §5.7) ----


def _declaring(mdo_mwh: float, published: datetime, adopt: bool = True) -> UnitData:
    """Battery B_A, cheap and offering 60 MW, with declarations.

    An MDB published three hours ahead adopts it (unless `adopt` is false,
    when the MDB holds the -9,999 MWh default). One MDO covers the half-hour.
    """
    from cmpd.offered import Ramp
    from cmpd.quantities import MW
    from cmpd.window import Declaration

    battery = _battery("B_A", 50, 60, mel=60)
    mdb_level = MW(-40.0 if adopt else -9999.0)
    battery.declarations = (
        Declaration(
            "MDB",
            T - timedelta(hours=3),
            Ramp(T - timedelta(hours=2), END, mdb_level, mdb_level),
        ),
        Declaration("MDO", published, Ramp(T, END, MW(mdo_mwh), MW(mdo_mwh))),
    )
    return battery


def test_e4_uses_mdo_at_gate_closure_once_a_battery_is_adopted() -> None:
    """Gas steps from 100 to 140 MW: 20 MWh. MEL x 0.5 h would be 30 MWh."""
    events, _ = _events([_gas(), _declaring(10.0, T - timedelta(minutes=90))])
    (b,) = events[0].batteries
    assert (b.declared_mwh, b.declared_basis) == (10.0, "mdo")
    assert b.e4 is Result.NOT_RULED_OUT
    assert b.e4_whole is Result.NOT_RULED_OUT
    events, _ = _events([_gas(), _declaring(25.0, T - timedelta(minutes=90))])
    (b,) = events[0].batteries
    assert b.e4 is b.e4_whole is Result.RULED_OUT
    assert events[0].headline


def test_an_mdo_published_after_gate_closure_leaves_e4_untested() -> None:
    events, _ = _events([_gas(), _declaring(25.0, T - timedelta(minutes=30))])
    (b,) = events[0].batteries
    assert (b.declared_mwh, b.declared_basis) == (None, "mdo_missing")
    assert b.e4 is Result.CANNOT
    assert not events[0].headline


def test_before_adoption_e4_keeps_mel_times_half_an_hour() -> None:
    """A default MDB does not adopt, and the first real MDO comes after gate
    closure: at gate closure the battery is not yet adopted (§5.6)."""
    battery = _declaring(5.0, T - timedelta(minutes=30), adopt=False)
    events, _ = _events([_gas(), battery])
    (b,) = events[0].batteries
    assert b.declared_basis == "mel_half_hour"
    assert b.declared_mwh == pytest.approx(30.0)
    assert b.e4 is Result.RULED_OUT


def test_load_unit_reads_saved_declarations(tmp_path: Path) -> None:
    from cmpd.event_audit import load_unit

    row = {
        "dataset": "MDO",
        "bmUnit": "T_SANDB-1",
        "settlementDate": "2027-01-15",
        "settlementPeriod": 35,
        "timeFrom": "2027-01-15T17:00:00Z",
        "timeTo": "2027-01-15T17:30:00Z",
        "levelFrom": 200,
        "levelTo": 200,
        "publishTime": "2027-01-15T15:00:00Z",
        "serialNumber": "3",
    }
    _write(tmp_path / "bmrs" / "MDO" / "T_SANDB-1" / "2026-12-01.jsonl", [row])
    _write(
        tmp_path / "bmrs" / "MDB" / "T_SANDB-1" / "2026-12-01.jsonl",
        [{**row, "dataset": "MDB", "levelFrom": -150, "levelTo": -150}],
    )
    data = load_unit(tmp_path, AuditUnit("T_SANDB-1", UnitRole.BATTERY, "inside"))
    assert [d.dataset for d in data.declarations] == ["MDO", "MDB"]
    assert float(data.declarations[0].ramp.from_mw) == 200.0


def test_run_audit_refuses_a_folder_with_no_forecast_rows(tmp_path: Path) -> None:
    from cmpd.access import AccessError

    with pytest.raises(AccessError, match="no saved forecast rows"):
        run_audit(ROOT, tmp_path / "typo", tmp_path / "out")
