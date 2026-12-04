"""Relief-side actions and near-limit periods (PLAN §5.1, §5.2), hand-worked."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from fractions import Fraction

import pytest

from cmpd.coverage import NonexistentLocalTime
from cmpd.offered import Incomplete, OfferedError, Ramp
from cmpd.pull import TIME
from cmpd.quantities import MW
from cmpd.relief import (
    Action,
    ReliefPeriod,
    UnitActions,
    accepted_mwh,
    forecast_count,
    relief_period,
)

T = datetime(2025, 1, 15, 17, 0, tzinfo=UTC)
END = T + timedelta(minutes=30)
MID = T + timedelta(minutes=15)
RATIO = Fraction(98, 100)


def flat(level: float, start: datetime = T, end: datetime = END) -> Ramp:
    return Ramp(start, end, MW(level), MW(level))


def unit(*actions: Action, pn: float = 100.0) -> UnitActions:
    return UnitActions("T_GAS-1", tuple(actions), (flat(pn),))


def test_no_acceptance_means_no_relief_and_needs_no_pn() -> None:
    assert accepted_mwh(UnitActions("T_GAS-1", (), ()), T, END) == (0.0, 0.0)


def test_flagged_offer_above_pn_is_relief() -> None:
    """Accepted to 160 MW over PN 100: 60 MW x 0.5 h = 30 MWh."""
    got = accepted_mwh(unit(Action(1, True, (flat(160),))), T, END)
    assert got == pytest.approx((30.0, 0.0))


def test_unflagged_offer_is_not_relief() -> None:
    assert accepted_mwh(unit(Action(1, False, (flat(160),))), T, END) == (0.0, 0.0)


def test_the_highest_numbered_acceptance_governs() -> None:
    """Flagged acceptance 1 at 160 all half-hour; unflagged acceptance 2 at
    200 from minute 15. Only the first 15 minutes count: 60 x 0.25 = 15 MWh."""
    first = Action(1, True, (flat(160),))
    second = Action(2, False, (flat(200, MID, END),))
    assert accepted_mwh(unit(first, second), T, END) == pytest.approx((15.0, 0.0))


def test_a_ramp_up_from_pn() -> None:
    """Accepted level ramps from 100 to 200 over the half-hour, PN 100:
    mean 50 MW x 0.5 h = 25 MWh."""
    ramp = Ramp(T, END, MW(100.0), MW(200.0))
    got = accepted_mwh(unit(Action(1, True, (ramp,))), T, END)
    assert got == pytest.approx((25.0, 0.0))


def test_an_opposing_bid_is_recorded_not_subtracted() -> None:
    """Accepted down to 40 over PN 100 for the second quarter-hour:
    opposing 60 x 0.25 = 15 MWh; relief from the first quarter-hour at 160:
    60 x 0.25 = 15 MWh."""
    action = Action(1, True, (flat(160, T, MID), flat(40, MID, END)))
    assert accepted_mwh(unit(action), T, END) == pytest.approx((15.0, 15.0))


def test_an_acceptance_without_pn_is_incomplete() -> None:
    result = accepted_mwh(
        UnitActions("T_GAS-1", (Action(1, True, (flat(160),)),), ()), T, END
    )
    assert isinstance(result, Incomplete)


def test_relief_period_sums_units_and_flags_opposing() -> None:
    a = UnitActions("T_A-1", (Action(1, True, (flat(160),)),), (flat(100),))
    b = UnitActions("T_B-1", (Action(7, True, (flat(10),)),), (flat(20),))
    got = relief_period([b, a], T)
    assert isinstance(got, ReliefPeriod)
    assert got.r_mwh == pytest.approx(30.0)
    assert got.opposing


def test_relief_period_is_incomplete_if_any_unit_is() -> None:
    a = UnitActions("T_A-1", (Action(1, True, (flat(160),)),), ())
    assert isinstance(relief_period([a], T), Incomplete)


def test_relief_period_refuses_a_unit_without_an_id() -> None:
    with pytest.raises(OfferedError):
        relief_period([UnitActions("", (), ())], T)


def row(local: str, flow: float, limit: float) -> dict[str, object]:
    return {TIME: local, "Flow_MW": flow, "Limit_MW": limit}


def test_forecast_count_on_an_ordinary_day() -> None:
    """15 Jan 2025: 48 half-hours. Rows for 46: one at 98% (near), one at
    97% (below), one with a zero limit, 43 far below; 00:00 has two rows
    (duplicated); 00:30 has none (missing)."""
    rows = [row("2025-01-15T00:00:00", 0, 100), row("2025-01-15T00:00:00", 0, 100)]
    rows.append(row("2025-01-15T01:00:00", 98, 100))
    rows.append(row("2025-01-15T01:30:00", 97, 100))
    rows.append(row("2025-01-15T02:00:00", 50, 0))
    start = datetime(2025, 1, 15, 2, 30)
    for i in range(43):
        rows.append(row((start + timedelta(minutes=30 * i)).isoformat(), 1, 100))
    got = forecast_count("G", rows, date(2025, 1, 15), date(2025, 1, 15), RATIO)
    assert got.expected == 48
    assert got.missing == 1
    assert got.duplicated == 1
    assert got.near_limit == (datetime(2025, 1, 15, 1, 0, tzinfo=UTC),)
    assert got.below == 44
    assert got.limit_not_positive == 1


def test_forecast_count_excludes_the_repeated_autumn_hour() -> None:
    """27 Oct 2024 has 50 half-hours. Every local time has one row, the
    repeated 01:00 and 01:30 two each, all at the limit: 46 near-limit, 4
    excluded as the autumn hour."""
    day = datetime(2024, 10, 27, 0, 0)
    rows = [
        row((day + timedelta(minutes=30 * i)).isoformat(), 100, 100) for i in range(48)
    ]
    rows += [row("2024-10-27T01:00:00", 100, 100), row("2024-10-27T01:30:00", 100, 100)]
    got = forecast_count("G", rows, date(2024, 10, 27), date(2024, 10, 27), RATIO)
    assert got.expected == 50
    assert got.autumn_hour == 4
    assert len(got.near_limit) == 46
    assert got.missing == 0


def test_forecast_count_raises_at_a_skipped_spring_time() -> None:
    rows = [row("2025-03-30T01:00:00", 100, 100)]
    with pytest.raises(NonexistentLocalTime):
        forecast_count("G", rows, date(2025, 3, 30), date(2025, 3, 30), RATIO)
