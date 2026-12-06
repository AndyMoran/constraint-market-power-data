"""Offered energy, three ways (PLAN §5.3, §5.6), against hand-worked examples."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from fractions import Fraction

import pytest

from cmpd.event_audit import MelNotice, Segment, UnitData, headroom
from cmpd.event_audit import OfferPair as AuditPair
from cmpd.offered import (
    Bounded,
    Incomplete,
    MdoNotice,
    OfferedError,
    OfferPair,
    Ramp,
    Sensitivity,
    UnitInputs,
    UnitKind,
    UnitPeriod,
    View,
    bounded_period,
    capability_mwh,
    clipped_mean,
    energy_high_mwh,
    gap_in,
    mdo_at_gate_closure,
    mel_energy_mwh,
    offer_headroom_mwh,
    offered_energy_mwh,
    offered_mw,
    unit_period,
)
from cmpd.pull import AuditUnit, UnitRole
from cmpd.quantities import MW, MWh, QuantityError, mw_to_mwh, mwh_to_mw

T = datetime(2025, 1, 15, 17, 0, tzinfo=UTC)
END = T + timedelta(minutes=30)
MID = T + timedelta(minutes=15)
CUT = Fraction(1, 4)
GATE = timedelta(minutes=60)


def flat(level: float, start: datetime = T, end: datetime = END) -> Ramp:
    return Ramp(start, end, MW(level), MW(level))


def line(a: float, b: float, start: datetime = T, end: datetime = END) -> Ramp:
    return Ramp(start, end, MW(a), MW(b))


def test_conversions_carry_the_duration() -> None:
    assert mw_to_mwh(MW(100.0), 0.5) == pytest.approx(50.0)
    assert mwh_to_mw(MWh(50.0), 0.5) == pytest.approx(100.0)
    with pytest.raises(QuantityError):
        mw_to_mwh(MW(1.0), -0.5)
    with pytest.raises(QuantityError):
        mwh_to_mw(MWh(1.0), 0.0)


def test_offered_level_sums_offer_pairs_only() -> None:
    """Pairs +1 (30 MW) and +2 (20 MW) count; bid pair -1 and a zero level do not."""
    pairs = [
        OfferPair(1, MW(30.0)),
        OfferPair(2, MW(20.0)),
        OfferPair(-1, MW(-40.0)),
        OfferPair(3, MW(0.0)),
    ]
    assert offered_mw(pairs) == pytest.approx(50.0)


def test_headroom_flat_levels() -> None:
    """Offered 50 MW, MEL 100, PN 70: min(50, 30) = 30 MW x 0.5 h = 15 MWh."""
    got = offer_headroom_mwh(MW(50.0), [flat(70)], [flat(100)], T, END)
    assert got == pytest.approx(15.0)


def test_headroom_capped_by_offer() -> None:
    """Offered 20 MW, MEL - PN = 30: 20 x 0.5 = 10 MWh."""
    got = offer_headroom_mwh(MW(20.0), [flat(70)], [flat(100)], T, END)
    assert got == pytest.approx(10.0)


def test_headroom_floored_at_zero_when_pn_above_mel() -> None:
    got = offer_headroom_mwh(MW(50.0), [flat(120)], [flat(100)], T, END)
    assert got == pytest.approx(0.0)


def test_headroom_with_a_pn_ramp_crossing_both_bounds() -> None:
    """MEL 100 flat; PN ramps from 120 to 20; offered 50 MW.

    MEL - PN runs from -20 to 80 over 30 minutes, a straight line.
    - Below 0 for the first 6 minutes: 0.
    - From 0 to 50 over the next 15 minutes: mean 25 MW x 0.25 h = 6.25 MWh.
    - Capped at 50 for the last 9 minutes: 50 x 0.15 h = 7.5 MWh.
    Total 13.75 MWh.
    """
    got = offer_headroom_mwh(MW(50.0), [line(120, 20)], [flat(100)], T, END)
    assert got == pytest.approx(13.75)


def test_headroom_with_a_step_in_mel() -> None:
    """MEL 100 then 60 from minute 15; PN 50; offered 40 MW.

    First half: min(40, 50) = 40 x 0.25 = 10. Second: min(40, 10) = 10 x 0.25
    = 2.5. Total 12.5 MWh.
    """
    mel = [flat(100, T, MID), flat(60, MID, END)]
    got = offer_headroom_mwh(MW(40.0), [flat(50)], mel, T, END)
    assert got == pytest.approx(12.5)


def test_ramps_wider_than_the_half_hour_are_cut_to_it() -> None:
    """PN from 0 at T-30 to 60 at T+30: 30 to 60 inside; MEL 100; no cap.

    MEL - PN runs from 70 to 40, mean 55 x 0.5 = 27.5 MWh.
    """
    pn = [line(0, 60, T - timedelta(minutes=30), END)]
    assert capability_mwh(pn, [flat(100)], T, END) == pytest.approx(27.5)


def test_clipped_mean_of_a_flat_piece() -> None:
    assert clipped_mean(5.0, 5.0, 3.0) == pytest.approx(3.0)
    assert clipped_mean(-1.0, -1.0, 3.0) == pytest.approx(0.0)
    assert clipped_mean(5.0, 9.0, 0.0) == pytest.approx(0.0)


def test_exact_integral_matches_the_event_audits_ten_second_rule() -> None:
    """The same shape through both: they agree within 0.01 MWh."""
    pn_ramp = line(120, 20)
    mel_ramp = flat(100)
    unit = UnitData(
        AuditUnit("E_TEST-1", UnitRole.BATTERY, "inside"),
        pn=[Segment(T, END, 120.0, 20.0)],
        mel=[MelNotice(Segment(T, END, 100.0, 100.0), T - GATE, 1)],
        bod={(date(2025, 1, 15), 35): [AuditPair(1, 50.0, 80.0, 70.0)]},
    )
    sampled = headroom(unit, T, END)
    exact = offer_headroom_mwh(MW(50.0), [pn_ramp], [mel_ramp], T, END)
    assert sampled is not None
    assert abs(exact - sampled) < 0.01


def test_mel_energy_is_mel_times_half_an_hour() -> None:
    """MEL 80 then 40: (80 x 0.25) + (40 x 0.25) = 30 MWh."""
    mel = [flat(80, T, MID), flat(40, MID, END)]
    assert mel_energy_mwh(mel, T, END) == pytest.approx(30.0)


def test_gaps_are_reasons_and_overlaps_are_faults() -> None:
    assert gap_in([flat(1, T, MID)], T, END) == "not covered"
    assert gap_in([], T, END) == "not covered"
    gap = [flat(1, T, MID), flat(1, MID + timedelta(minutes=1), END)]
    assert gap_in(gap, T, END) is not None
    with pytest.raises(OfferedError):
        gap_in([flat(1, T, END), flat(1, MID, END)], T, END)
    with pytest.raises(OfferedError):
        gap_in([Ramp(END, T, MW(1.0), MW(1.0))], T, END)


def test_naive_and_empty_spans_raise() -> None:
    naive = datetime(2025, 1, 15, 17, 0)
    with pytest.raises(OfferedError):
        offer_headroom_mwh(MW(1.0), [flat(0)], [flat(1)], naive, END)
    with pytest.raises(OfferedError):
        offer_headroom_mwh(MW(1.0), [flat(0)], [flat(1)], END, T)
    with pytest.raises(OfferedError):
        offer_headroom_mwh(MW(-1.0), [flat(0)], [flat(1)], T, END)


def test_mdo_is_the_latest_published_by_gate_closure_covering_the_start() -> None:
    """Gate closure is 16:00. The 15:00 record (40) is latest by then; the
    16:30 record (90) is too late; the record covering only 18:00 on does not
    cover 17:00."""
    day = T - timedelta(hours=17)
    notices = [
        MdoNotice(T - timedelta(hours=3), day, day + timedelta(days=1), MWh(30.0)),
        MdoNotice(T - timedelta(hours=2), day, day + timedelta(days=1), MWh(40.0)),
        MdoNotice(T - timedelta(minutes=30), day, day + timedelta(days=1), MWh(90.0)),
        MdoNotice(T - timedelta(hours=2), T + timedelta(hours=1), END, MWh(70.0)),
    ]
    assert mdo_at_gate_closure(notices, T, GATE) == pytest.approx(40.0)
    assert mdo_at_gate_closure(notices[2:], T, GATE) is None
    bad = [MdoNotice(T - GATE, T, END, MWh(-1.0))]
    with pytest.raises(OfferedError):
        mdo_at_gate_closure(bad, T, GATE)


def battery(
    offer_mw: float, mdo: float | None, adopted: bool = True, mel: float = 100.0
) -> UnitInputs:
    pairs = (OfferPair(1, MW(offer_mw)),) if offer_mw > 0 else ()
    return UnitInputs(
        "E_BATT-1",
        UnitKind.BATTERY,
        pairs,
        (flat(0),),
        (flat(mel),),
        adopted,
        None if mdo is None else MWh(mdo),
    )


def built(inputs: UnitInputs) -> UnitPeriod:
    result = unit_period(inputs, T, END)
    assert isinstance(result, UnitPeriod)
    return result


def energy(unit: UnitPeriod, view: View, s: Sensitivity = Sensitivity.MAIN) -> float:
    return offered_energy_mwh(unit, view, s, CUT)


def test_battery_views() -> None:
    """Offer 80 MW, MEL 100, PN 0: headroom 40 MWh. MDO 30 MWh.

    V0 0; V1 min(40, 30) = 30; V2 40. With the 25% cut, V1 = min(40, 22.5).
    """
    unit = built(battery(80.0, 30.0))
    assert energy(unit, View.V0) == pytest.approx(0.0)
    assert energy(unit, View.V1) == pytest.approx(30.0)
    assert energy(unit, View.V2) == pytest.approx(40.0)
    assert energy(unit, View.V1, Sensitivity.DECLARATION_CUT) == pytest.approx(22.5)


def test_views_never_fall_from_v0_to_v2() -> None:
    for offer, mdo in ((80.0, 30.0), (10.0, 300.0), (0.0, 50.0), (100.0, 0.0)):
        unit = built(battery(offer, mdo))
        v0, v1, v2 = (energy(unit, v) for v in View)
        assert v0 <= v1 <= v2


def test_a_battery_with_large_mdo_and_no_offer_adds_nothing() -> None:
    """§7: counts as zero under the offer rule, in every view."""
    unit = built(battery(0.0, 500.0))
    assert not unit.offers
    assert all(energy(unit, v) == pytest.approx(0.0) for v in View)
    assert energy(unit, View.V2, Sensitivity.CAPABILITY) == pytest.approx(50.0)
    assert energy(unit, View.V1, Sensitivity.CAPABILITY) == pytest.approx(50.0)


def test_before_adoption_v1_uses_mel_times_half_an_hour() -> None:
    """MEL 60: MEL x 0.5 h = 30 MWh. Offer 100 MW gives headroom 30 MWh too;
    offer 20 MW gives headroom 10, so V1 = min(10, 30) = 10."""
    assert energy(built(battery(100.0, None, False, 60.0)), View.V1) == 30.0
    assert energy(built(battery(20.0, None, False, 60.0)), View.V1) == 10.0


def test_an_adopted_battery_without_mdo_is_incomplete() -> None:
    result = unit_period(battery(80.0, None), T, END)
    assert isinstance(result, Incomplete)
    assert result.reason == "MDO missing after adoption"


def test_missing_pn_or_mel_is_incomplete() -> None:
    inputs = UnitInputs("T_GAS-1", UnitKind.NON_STORAGE, (), (flat(0, T, MID),), ())
    result = unit_period(inputs, T, END)
    assert isinstance(result, Incomplete)
    assert result.reason.startswith("PN")


def test_a_record_without_a_unit_id_raises() -> None:
    with pytest.raises(OfferedError):
        unit_period(UnitInputs("", UnitKind.NON_STORAGE, (), (), ()), T, END)


def test_gas_counts_headroom_in_every_view() -> None:
    inputs = UnitInputs(
        "T_GAS-1",
        UnitKind.NON_STORAGE,
        (OfferPair(1, MW(200.0)),),
        (flat(300),),
        (flat(400),),
    )
    unit = built(inputs)
    assert unit.declared_mwh is None
    assert all(energy(unit, v) == pytest.approx(50.0) for v in View)


def test_interconnectors_count_zero_except_in_their_sensitivity() -> None:
    inputs = UnitInputs(
        "I_IFA-1",
        UnitKind.INTERCONNECTOR,
        (OfferPair(1, MW(100.0)),),
        (flat(0),),
        (flat(1000),),
    )
    unit = built(inputs)
    assert all(energy(unit, v) == 0.0 for v in View)
    sens = Sensitivity.INTERCONNECTORS
    assert all(energy(unit, v, sens) == pytest.approx(50.0) for v in View)


def test_cut_out_of_range_raises() -> None:
    unit = built(battery(80.0, 30.0))
    with pytest.raises(OfferedError):
        offered_energy_mwh(unit, View.V1, Sensitivity.MAIN, Fraction(1))


def test_a_battery_without_declared_energy_cannot_enter_v1() -> None:
    unit = UnitPeriod("E_BATT-1", T, UnitKind.BATTERY, True, MWh(1.0), MWh(1.0), None)
    assert energy(unit, View.V2) == pytest.approx(1.0)
    with pytest.raises(OfferedError):
        energy(unit, View.V1)


# --- Deviation D2: bounds on a MEL hole ---------------------------------------


def test_bounded_period_bounds_by_the_uncapped_offer() -> None:
    """Offer pairs of 30 and 20 MW (and a bid, ignored) give at most 50 MW
    over the half-hour: 25 MWh, whatever MEL was in the hole."""
    end = T + timedelta(minutes=30)
    pn = (Ramp(T, end, MW(0), MW(0)),)
    pairs = (OfferPair(1, MW(30)), OfferPair(2, MW(20)), OfferPair(-1, MW(-40)))
    mel = (Ramp(T, T + timedelta(minutes=5), MW(100), MW(100)),)
    inputs = UnitInputs("E_X-1", UnitKind.BATTERY, pairs, pn, mel)
    hole = unit_period(inputs, T, end)
    assert isinstance(hole, Incomplete)
    got = bounded_period(inputs, T, end, hole.reason)
    assert got.offered_high_mwh == pytest.approx(25.0)
    assert got.mdo_mwh is None
    with pytest.raises(OfferedError):
        bounded_period(
            UnitInputs("E_X-1", UnitKind.BATTERY, pairs, (), mel), T, end, ""
        )


def test_energy_high_by_kind_view_and_sensitivity() -> None:
    cut = Fraction(1, 4)
    battery = Bounded("E_X-1", T, UnitKind.BATTERY, "MEL gap", MWh(25))
    adopted = Bounded("E_X-1", T, UnitKind.BATTERY, "MEL gap", MWh(25), MWh(12))
    gas = Bounded("T_G-1", T, UnitKind.NON_STORAGE, "MEL gap", MWh(25))
    link = Bounded("I_L-1", T, UnitKind.INTERCONNECTOR, "MEL gap", MWh(25))
    main = Sensitivity.MAIN
    assert energy_high_mwh(battery, View.V0, main, cut) == 0.0
    assert energy_high_mwh(battery, View.V1, main, cut) == 25.0
    assert energy_high_mwh(adopted, View.V1, main, cut) == 12.0
    cut_run = Sensitivity.DECLARATION_CUT
    assert energy_high_mwh(adopted, View.V1, cut_run, cut) == pytest.approx(9.0)
    capability = Sensitivity.CAPABILITY
    assert energy_high_mwh(battery, View.V2, capability, cut) == float("inf")
    assert energy_high_mwh(gas, View.V0, main, cut) == 25.0
    assert energy_high_mwh(link, View.V2, main, cut) == 0.0
    links = Sensitivity.INTERCONNECTORS
    assert energy_high_mwh(link, View.V2, links, cut) == 25.0
    with pytest.raises(OfferedError):
        energy_high_mwh(gas, View.V0, main, Fraction(0))
