"""Tests for accepted gas where non-gas offers sufficed (cmpd.gas_accepted).

PLAN §10 second exception, §14 (9 December 2026). Synthetic half-hours only.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from cmpd.gas_accepted import (
    BELOW_FLOOR,
    DIFFERENCE,
    PUBLISHED,
    GasAcceptedError,
    Slice,
    Split,
    internal_half_hour_rows,
    internal_set_rows,
    public_rows,
    publication,
    relief_split,
    set_figures,
    slice_of,
)
from cmpd.offered import Ramp, UnitKind, View
from cmpd.portfolios import Portfolio, UnitRecord
from cmpd.quantities import MW, MWh
from cmpd.relief import Action, ReliefPeriod
from cmpd.score import UnitRecords

T = datetime(2025, 12, 17, 13, 30, tzinfo=UTC)
END = T + timedelta(minutes=30)


def _flat(mw: float) -> Ramp:
    return Ramp(T, END, MW(mw), MW(mw))


def _records(above_pn_mw: float, flagged: bool = True) -> UnitRecords:
    """PN 0 MW; one acceptance at above_pn_mw for the whole half-hour."""
    action = Action(1, flagged, (_flat(above_pn_mw),))
    return UnitRecords(pairs=(), pn=(_flat(0.0),), mel=(), actions=(action,))


def _unit(code: str, kind: UnitKind, gas_mw: float = 0.0) -> UnitRecord:
    return UnitRecord(code, code[-1], kind, gas_mw, False)


UNITS = (
    _unit("G_A", UnitKind.NON_STORAGE, 400.0),
    _unit("B_A", UnitKind.BATTERY),
    _unit("I_X", UnitKind.INTERCONNECTOR),
    _unit("W_F", UnitKind.NON_STORAGE),
    _unit("G_Z", UnitKind.NON_STORAGE, 50.0),  # held by nobody
)
PORTFOLIOS = (
    Portfolio("A", ("B_A", "G_A"), True, False),
    Portfolio("F", ("W_F",), False, False),
)


def _relief(r_mwh: float) -> ReliefPeriod:
    return ReliefPeriod(T, MWh(r_mwh), False)


def test_slices_follow_type_in_order_of_precedence() -> None:
    assert slice_of(_unit("I", UnitKind.INTERCONNECTOR, 10.0)) is Slice.INTERCONNECTOR
    assert slice_of(_unit("G", UnitKind.NON_STORAGE, 10.0)) is Slice.GAS
    assert slice_of(_unit("B", UnitKind.BATTERY)) is Slice.BATTERY
    assert slice_of(_unit("W", UnitKind.NON_STORAGE)) is Slice.OTHER


def test_split_adds_up_to_r_and_keeps_unowned_gas_off_the_floor() -> None:
    """Gas A 360 MWh/h -> 180 MWh; battery held by A 100; interconnector 20;
    other 10; unowned gas 6. R = 316 MWh."""
    records = {
        "G_A": _records(360.0),
        "B_A": _records(200.0),
        "I_X": _records(40.0),
        "W_F": _records(20.0),
        "G_Z": _records(12.0),
    }
    split = relief_split(_relief(316.0), UNITS, records, PORTFOLIOS)
    assert dict(split.slices) == {
        Slice.INTERCONNECTOR: 20.0,
        Slice.GAS: 186.0,
        Slice.BATTERY: 100.0,
        Slice.OTHER: 10.0,
    }
    assert split.gas_by_portfolio == (("A", 180.0),)
    assert split.unowned_gas_mwh == 6.0


def test_unflagged_gas_is_kept_apart_and_never_in_r() -> None:
    records = {"G_A": _records(100.0, flagged=False), "W_F": _records(20.0)}
    split = relief_split(_relief(10.0), UNITS, records, PORTFOLIOS)
    assert split.mwh(Slice.GAS) == 0.0
    assert split.unflagged_gas_mwh == 50.0
    assert split.gas_by_portfolio == ()


def test_split_that_misses_r_stops() -> None:
    with pytest.raises(GasAcceptedError, match="add to"):
        relief_split(_relief(50.0), UNITS, {"W_F": _records(20.0)}, PORTFOLIOS)


def test_units_left_out_of_r_are_left_out_of_the_split() -> None:
    """A unit with no records, a defect, or absent adds nothing, as in R."""
    records = {
        "G_A": UnitRecords((), (_flat(0.0),), (), (), defect="overlap"),
        "B_A": UnitRecords((), (), (), (), absent=True),
        "W_F": _records(20.0),
    }
    split = relief_split(_relief(10.0), UNITS, records, PORTFOLIOS)
    assert split.mwh(Slice.OTHER) == 10.0
    assert split.mwh(Slice.GAS) == 0.0


def test_a_unit_missing_pn_stops() -> None:
    records = {"G_A": UnitRecords((), (), (), (Action(1, True, (_flat(10.0),)),))}
    with pytest.raises(GasAcceptedError, match="PN"):
        relief_split(_relief(5.0), UNITS, records, PORTFOLIOS)


def _split(
    minute: int,
    r: float,
    gas: float,
    holders: tuple[tuple[str, float], ...] = (),
    battery: float = 0.0,
) -> Split:
    start = T + timedelta(minutes=minute)
    slices = (
        (Slice.INTERCONNECTOR, 0.0),
        (Slice.GAS, gas),
        (Slice.BATTERY, battery),
        (Slice.OTHER, r - gas - battery),
    )
    return Split(start, r, slices, holders, 0.0, 0.0)


def test_threshold_counts_n_and_s_but_shares_use_all_gas() -> None:
    splits = [
        _split(0, 100.0, 0.0),
        _split(30, 100.0, 0.3, (("A", 0.3),)),
        _split(60, 100.0, 40.0, (("B", 40.0),)),
    ]
    f = set_figures("main", View.V1, splits, 0.5)
    assert (f.m, f.n, f.s, f.left_out_of_shares) == (3, 1, 1, 0)
    assert dict(f.shares)[Slice.GAS] == pytest.approx(40.3 / 300.0)
    assert f.gas_portfolios == 2
    assert f.largest_portfolio_share == pytest.approx(40.0 / 40.3)


def test_tiny_r_is_counted_in_m_but_left_out_of_shares() -> None:
    splits = [_split(0, 0.0005, 0.0), _split(30, 10.0, 5.0, (("A", 5.0),))]
    f = set_figures("main", View.V0, splits, 0.5)
    assert (f.m, f.n, f.left_out_of_shares) == (2, 1, 1)
    assert dict(f.shares)[Slice.GAS] == pytest.approx(0.5)


def test_an_empty_set_has_no_shares() -> None:
    f = set_figures("main", View.V0, [], 0.5)
    assert f.m == 0
    assert all(v is None for _, v in f.shares)
    assert f.largest_portfolio_share is None


ABC = (("A", 1.0), ("B", 1.0), ("C", 1.0))


def test_floor_withholds_with_two_portfolios_and_publishes_with_three() -> None:
    two = [_split(0, 10.0, 2.0, (("A", 1.0), ("B", 1.0)))]
    three = [_split(0, 10.0, 3.0, ABC)]
    assert publication(two, two, 3) == {View.V0: BELOW_FLOOR, View.V1: BELOW_FLOOR}
    assert publication(three, three, 3) == {View.V0: PUBLISHED, View.V1: PUBLISHED}


def test_floor_counts_portfolios_anywhere_in_the_set() -> None:
    spread = [
        _split(0, 10.0, 1.0, (("A", 1.0),)),
        _split(30, 10.0, 1.0, (("B", 1.0),)),
        _split(60, 10.0, 1.0, (("C", 1.0),)),
    ]
    assert publication(spread, spread, 3)[View.V1] == PUBLISHED


def test_v0_is_withheld_when_v1s_extra_half_hours_fall_below_the_floor() -> None:
    v0 = [_split(0, 10.0, 3.0, ABC)]
    v1 = [*v0, _split(30, 10.0, 1.0, (("A", 1.0),))]
    assert publication(v0, v1, 3) == {View.V0: DIFFERENCE, View.V1: PUBLISHED}
    v1_rich = [*v0, _split(30, 10.0, 3.0, ABC)]
    assert publication(v0, v1_rich, 3) == {View.V0: PUBLISHED, View.V1: PUBLISHED}


def test_v0_outside_v1_stops() -> None:
    with pytest.raises(GasAcceptedError, match="inside"):
        publication([_split(0, 10.0, 0.0)], [_split(30, 10.0, 0.0)], 3)


def test_public_rows_show_only_m_when_withheld_and_never_v2() -> None:
    figs = [
        set_figures("main", View.V0, [_split(0, 10.0, 2.0, ABC)], 0.5),
        set_figures("main", View.V1, [_split(0, 10.0, 2.0, ABC)], 0.5),
        set_figures("main", View.V2, [_split(0, 10.0, 2.0, ABC)], 0.5),
    ]
    rows = public_rows("SEIMPPR23", figs, {View.V0: BELOW_FLOOR, View.V1: PUBLISHED})
    assert [r["view"] for r in rows] == ["V0", "V1"]
    assert rows[0]["half_hours_M"] == 1
    assert rows[0]["share_gas"] == "" and rows[0]["gas_at_least_tolerance_N"] == ""
    assert rows[1]["share_gas"] == "0.2000" and rows[1]["gas_at_least_tolerance_N"] == 1
    internal = internal_set_rows(figs)
    assert len(internal) == 3 and internal[0]["gas_portfolios"] == 3
    hh = internal_half_hour_rows([("main", View.V1, True, _split(0, 10.0, 2.0, ABC))])
    assert hh[0]["gas_mwh"] == "2.000" and hh[0]["in_set"] == 1


def test_context_shows_unflagged_and_below_pn_acceptances_by_slice() -> None:
    """Battery B_A: an unflagged acceptance 80 MW above PN (40 MWh); W_F a
    flagged acceptance 20 MW below PN (10 MWh). Neither enters R; gas G_A
    gives R = 30 MWh."""
    below = UnitRecords((), (_flat(0.0),), (), (Action(1, True, (_flat(-20.0),)),))
    records = {
        "G_A": _records(60.0),
        "B_A": _records(80.0, flagged=False),
        "W_F": below,
    }
    split = relief_split(_relief(30.0), UNITS, records, PORTFOLIOS)
    assert split.mwh(Slice.BATTERY) == 0.0
    assert split.context(Slice.BATTERY) == (40.0, 0.0, 1)
    assert split.context(Slice.OTHER) == (0.0, 10.0, 1)
    assert split.context(Slice.GAS) == (0.0, 0.0, 1)
    assert split.context(Slice.INTERCONNECTOR) == (0.0, 0.0, 0)
    f = set_figures("main", View.V1, [split], 0.5)
    assert (f.half_hours_battery_accepted, f.battery_unflagged_mwh) == (1, 40.0)
    assert f.battery_offered_v1_mwh is None
    row = internal_half_hour_rows([("main", View.V1, True, split)])[0]
    assert row["battery_unflagged_mwh"] == "40.000"
    assert row["other_below_pn_mwh"] == "10.000"
    assert row["battery_units_accepted"] == 1
    assert row["battery_offered_v1_mwh"] == ""


def test_battery_offers_sum_over_the_set() -> None:
    from dataclasses import replace

    one = replace(_split(0, 10.0, 10.0, ABC), battery_offered_v1_mwh=50.0)
    two = replace(_split(30, 10.0, 10.0, ABC), battery_offered_v1_mwh=25.0)
    f = set_figures("main", View.V1, [one, two], 0.5)
    assert f.battery_offered_v1_mwh == 75.0
    assert internal_set_rows([f])[0]["battery_offered_v1_mwh"] == "75.000"
