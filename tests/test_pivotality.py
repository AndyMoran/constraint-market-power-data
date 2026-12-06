"""Pivotality (PLAN §5.5), on hand-worked half-hours."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from fractions import Fraction

import numpy as np
import pytest

from cmpd.offered import (
    Bounded,
    Incomplete,
    Sensitivity,
    UnitKind,
    UnitPeriod,
    View,
)
from cmpd.pivotality import (
    PeriodInputs,
    PeriodScore,
    PivotalityError,
    Settings,
    Status,
    ViewScore,
    _determined_view,
    count_table,
    metrics,
    portfolio_q,
    score_period,
    score_view,
)
from cmpd.portfolios import Portfolio
from cmpd.quantities import MWh
from cmpd.relief import ReliefPeriod

T = datetime(2025, 1, 15, 17, 0, tzinfo=UTC)
SETTINGS = Settings(Fraction(1), Fraction(1), (2, 3), Fraction(1, 4))
PORTFOLIOS = (
    Portfolio("A", ("T_A-1",), gas=True, peaker=False),
    Portfolio("B", ("T_B-1",), gas=True, peaker=True),
    Portfolio("C", ("E_C-1",), gas=False, peaker=False),
)


def gas(unit: str, mwh: float, start: datetime = T) -> UnitPeriod:
    return UnitPeriod(
        unit, start, UnitKind.NON_STORAGE, mwh > 0, MWh(mwh), MWh(mwh), None
    )


def batt(unit: str, mwh: float, declared: float, start: datetime = T) -> UnitPeriod:
    return UnitPeriod(
        unit, start, UnitKind.BATTERY, mwh > 0, MWh(mwh), MWh(mwh), MWh(declared)
    )


def period(
    r: float, a: float, b: float, c: float, declared: float, start: datetime = T
) -> PeriodInputs:
    units = (
        gas("T_A-1", a, start),
        gas("T_B-1", b, start),
        batt("E_C-1", c, declared, start),
    )
    return PeriodInputs(start, ReliefPeriod(start, MWh(r), False), units)


def scored(p: PeriodInputs, settings: Settings = SETTINGS) -> PeriodScore:
    return score_period(p, PORTFOLIOS, settings)


def test_q_sums_each_portfolios_units_under_the_view() -> None:
    units = [
        gas("T_A-1", 90),
        gas("T_B-1", 60),
        batt("E_C-1", 50, 20),
        gas("T_X-1", 999),
    ]
    v0 = portfolio_q(units, PORTFOLIOS, View.V0, SETTINGS)
    assert v0 == pytest.approx({"A": 90.0, "B": 60.0, "C": 0.0})
    assert portfolio_q(units, PORTFOLIOS, View.V1, SETTINGS)["C"] == pytest.approx(20)
    assert portfolio_q(units, PORTFOLIOS, View.V2, SETTINGS)["C"] == pytest.approx(50)


def test_batteries_remove_pivotality_under_v1() -> None:
    """R 100; A 90, B 60 (gas); C's battery offers 50 MWh, declares 50.

    V0: Q = 90 + 60 + 0. A's rivals offer 60 < 100: pivotal. B's offer 90 <
    100: pivotal. Two together leave 0: jointly pivotal.
    V1: C adds 50. A's rivals offer 110, B's 140: neither pivotal.
    So the period counts in the secondary metric.
    """
    s = scored(period(100, 90, 60, 50, 50))
    assert s.status is Status.SCORED
    v0, v1, v2 = (s.view(v) for v in View)
    assert v0 == ViewScore(False, True, True, (True, False))
    assert not v1.pivotal_gas and not v2.pivotal_gas
    assert v1.jointly_pivotal == (True, False)  # rivals of A and B offer 50


def test_a_low_declaration_keeps_v1_pivotal() -> None:
    """As above, but C declares 5 MWh: V1 adds 5, so A's rivals offer 65 <
    100 and A stays pivotal; V2 adds 50 and A's rivals offer 110."""
    s = scored(period(100, 90, 60, 50, 5))
    assert s.view(View.V1).pivotal_gas
    assert not s.view(View.V2).pivotal_gas


def test_rsi_equal_to_one_is_not_pivotal() -> None:
    """R 100; A 100, B 100: each one's rivals offer exactly 100, RSI = 1."""
    assert not scored(period(100, 100, 100, 0, 0)).view(View.V0).pivotal_gas


def test_a_portfolio_offering_nothing_is_not_pivotal_in_a_shortfall() -> None:
    """§7: R 100; A offers 0, B 40, C 0. Total 40 < 100: a shortfall under
    V0, never pivotal."""
    s = scored(period(100, 0, 40, 0, 0))
    v0 = s.view(View.V0)
    assert v0.shortfall and not v0.pivotal_gas
    assert v0.jointly_pivotal == (False, False)


def test_a_v0_shortfall_can_be_covered_under_v1() -> None:
    """R 200; A 90, B 60, C 50 declared 50. V0 total 150 < 200; V1 200 is
    not below 200. Out of the common base, but in V1's own base."""
    s = scored(period(200, 90, 60, 50, 50))
    assert s.view(View.V0).shortfall and not s.view(View.V1).shortfall
    shares = metrics([s], (2, 3))
    assert shares["primary V1"].value is None
    assert shares["own_base V1"].value == Fraction(1)


def test_r_below_the_minimum_is_excluded_and_counted() -> None:
    s = scored(period(0.5, 90, 60, 0, 0))
    assert s.status is Status.LOW_R
    assert count_table([s]).r_below_minimum == 1


def test_an_r_scale_moves_the_minimum_too() -> None:
    """R 1.1 MWh scaled by 0.8 is 0.88, below 1."""
    s = scored(
        period(1.1, 90, 60, 0, 0),
        Settings(
            Fraction(1), Fraction(1), (2,), Fraction(1, 4), r_scale=Fraction(4, 5)
        ),
    )
    assert s.status is Status.LOW_R


def test_an_incomplete_record_excludes_the_period_with_its_reason() -> None:
    p = PeriodInputs(
        T,
        ReliefPeriod(T, MWh(100), False),
        (Incomplete("T_A-1", T, "MEL not covered"),),
    )
    s = scored(p)
    assert s.status is Status.INCOMPLETE
    assert s.reason == "T_A-1: MEL not covered"


def test_r_from_another_half_hour_raises() -> None:
    p = PeriodInputs(T, ReliefPeriod(T + timedelta(minutes=30), MWh(100), False), ())
    with pytest.raises(PivotalityError):
        scored(p)
    p = PeriodInputs(T, ReliefPeriod(T, MWh(-1), False), ())
    with pytest.raises(PivotalityError):
        scored(p)


def test_three_portfolios_none_alone_two_together() -> None:
    """R 100; A, B and C (as gas) offer 50 each. Alone, each one's rivals
    offer 100, so none is pivotal. The top two (A and B, by code on a tie)
    leave 50 < 100: jointly pivotal. All three leave 0: so are three."""
    portfolios = (*PORTFOLIOS[:2], Portfolio("C", ("T_C-1",), gas=True, peaker=False))
    units = (gas("T_A-1", 50), gas("T_B-1", 50), gas("T_C-1", 50))
    p = PeriodInputs(T, ReliefPeriod(T, MWh(100), False), units)
    v0 = score_period(p, portfolios, SETTINGS).view(View.V0)
    assert not v0.pivotal_gas
    assert v0.jointly_pivotal == (True, True)


def test_peaker_slice_counts_only_peaker_portfolios() -> None:
    """R 100; A 96 (not a peaker), B 5 (peaker): B's rivals offer 96 < 100
    and B offers 5, so B is pivotal. With A at 105 and B at 0, only A is
    pivotal, and no peaker is."""
    assert scored(period(100, 96, 5, 0, 0)).view(View.V0).pivotal_peaker
    assert not scored(period(100, 105, 0, 0, 0)).view(View.V0).pivotal_peaker


def test_the_declaration_cut_sensitivity_reaches_v1() -> None:
    """C offers 50, declares 40: V1 adds 40 (rivals of A: 100, not pivotal);
    with the 25% cut it adds 30 (rivals of A: 90, pivotal)."""
    p = period(100, 90, 60, 50, 40)
    assert not scored(p).view(View.V1).pivotal_gas
    cut = Settings(
        Fraction(1), Fraction(1), (2, 3), Fraction(1, 4), Sensitivity.DECLARATION_CUT
    )
    assert scored(p, cut).view(View.V1).pivotal_gas


def test_metrics_pool_days() -> None:
    """Day 1: one pivotal period. Day 2: one not pivotal, one shortfall.
    Primary V0 = 1 of 2 in the base; the shortfall day count is kept."""
    d2 = T + timedelta(days=1)
    scores = [
        scored(period(100, 90, 60, 50, 50)),
        scored(period(100, 100, 100, 0, 0, d2)),
        scored(period(500, 1, 1, 0, 0, d2 + timedelta(minutes=30))),
    ]
    shares = metrics(scores, (2, 3))
    primary = shares["primary V0"]
    assert primary.value == Fraction(1, 2)
    assert primary.denominator == {date(2025, 1, 15): 1, date(2025, 1, 16): 1}
    assert shares["secondary"].value == Fraction(1, 2)
    table = count_table(scores)
    assert table.shortfall == {"V0": 1, "V1": 1, "V2": 1}
    assert table.common_base == 2
    assert table.near_limit == 3


def test_a_shortfall_only_in_a_later_view_is_a_fault() -> None:
    bad = PeriodScore(
        T,
        date(2025, 1, 15),
        Status.SCORED,
        "",
        False,
        (
            ViewScore(False, False, False, ()),
            ViewScore(True, False, False, ()),
            ViewScore(False, False, False, ()),
        ),
    )
    with pytest.raises(PivotalityError):
        metrics([bad], ())


# --- Deviation D2: MEL holes bounded ------------------------------------------


def hole(unit: str, kind: UnitKind, high: float) -> Bounded:
    return Bounded(unit, T, kind, "MEL gap from 17:05", MWh(high))


def holed(r: float, a: float, b: float, *holes: Bounded) -> PeriodInputs:
    units: tuple[UnitPeriod | Bounded, ...] = (
        gas("T_A-1", a),
        gas("T_B-1", b),
        *holes,
    )
    return PeriodInputs(T, ReliefPeriod(T, MWh(r), False), units)


def test_a_hole_whose_bounds_change_nothing_is_scored() -> None:
    """R 100; A 90, B 60 (gas); C's battery has a MEL hole and offers at most
    5 MWh. V1 and V2: A's rivals offer 60 + y <= 65 < 100 and B's offer
    90 + y <= 95 < 100, so both stay pivotal for any y in [0, 5]; A and B
    together leave y < 100. Every view is settled: scored, marked bounded."""
    got = scored(holed(100, 90, 60, hole("E_C-1", UnitKind.BATTERY, 5)))
    assert got.status is Status.SCORED
    assert got.bounded
    assert got.reason.startswith("bounded (E_C-1")
    plain = scored(period(100, 90, 60, 0, 0))
    assert got.views == plain.views
    assert count_table([got]).bounded == 1


def test_a_hole_whose_bounds_change_a_view_stays_incomplete() -> None:
    """As above with the battery offering at most 50 MWh: in V1, A's rivals
    offer 60 + y, which reaches 100 at y = 40. V1 is not settled."""
    got = scored(holed(100, 90, 60, hole("E_C-1", UnitKind.BATTERY, 50)))
    assert got.status is Status.INCOMPLETE
    assert got.reason.endswith("V1 differs within its bounds")


def test_holes_in_two_portfolios_stay_incomplete() -> None:
    got = scored(
        holed(
            100,
            90,
            0,
            hole("E_C-1", UnitKind.BATTERY, 1),
            hole("T_B-1", UnitKind.NON_STORAGE, 1),
        )
    )
    assert got.status is Status.INCOMPLETE
    assert got.reason.endswith("MEL holes in more than one portfolio")


def test_a_hole_outside_every_portfolio_changes_nothing() -> None:
    got = scored(holed(100, 90, 60, hole("T_X-1", UnitKind.NON_STORAGE, 500)))
    assert got.status is Status.SCORED
    assert got.bounded


def test_a_settled_view_is_settled_on_a_fine_grid() -> None:
    """Random half-hours: whenever the breakpoints say a view is settled, its
    score is the same at 2,001 evenly spaced energies across the bounds."""
    rng = np.random.default_rng(20261206)
    portfolios = (
        Portfolio("A", ("a",), gas=True, peaker=False),
        Portfolio("B", ("b",), gas=True, peaker=True),
        Portfolio("C", ("c",), gas=True, peaker=False),
        Portfolio("D", ("d",), gas=False, peaker=False),
    )
    settled = 0
    for _ in range(400):
        q0 = {
            c: MWh(0.0 if rng.random() < 0.3 else float(rng.uniform(0, 120)))
            for c in "ABCD"
        }
        code = "ABCD"[int(rng.integers(4))]
        high = float(rng.uniform(0, 150))
        r = MWh(float(rng.uniform(1, 200)))
        found = _determined_view(q0, code, high, r, portfolios, SETTINGS)
        if found is None:
            continue
        settled += 1
        for i in range(2001):
            y = high * i / 2000
            q = {c: MWh(v + y) if c == code else v for c, v in q0.items()}
            assert score_view(q, r, portfolios, SETTINGS) == found
    assert settled > 50


def test_a_hole_in_a_low_r_half_hour_is_excluded_for_r_and_marked() -> None:
    """R 0.5 MWh is below the minimum whatever MEL was, so the half-hour is
    excluded for R. It stays marked, because the rule as frozen counted it
    incomplete, and the frozen-rule coverage figure must say so."""
    got = scored(holed(0.5, 90, 60, hole("E_C-1", UnitKind.BATTERY, 50)))
    assert got.status is Status.LOW_R
    assert got.bounded
    table = count_table([got])
    assert (table.r_below_minimum, table.incomplete, table.bounded) == (1, 0, 1)
