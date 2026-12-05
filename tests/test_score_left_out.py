"""Units left out of a half-hour rather than making it incomplete (PLAN v2.1.24)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from cmpd.offered import Incomplete, OfferPair, Ramp, UnitKind, UnitPeriod
from cmpd.portfolios import UnitRecord
from cmpd.quantities import MW
from cmpd.relief import Action
from cmpd.score import UnitRecords, _period, left_out

T0 = datetime(2025, 1, 17, 11, 0, tzinfo=UTC)
T1 = T0 + timedelta(minutes=30)
GATE = timedelta(hours=1)


def _unit(code: str, kind: UnitKind) -> UnitRecord:
    return UnitRecord(code, "Lead", kind, 0.0, peaker=False)


def _flat(level: float) -> tuple[Ramp, ...]:
    return (Ramp(T0, T1, MW(level), MW(level)),)


FULL = UnitRecords((OfferPair(1, MW(50)),), _flat(0), _flat(100))


def test_left_out_reasons() -> None:
    absent = UnitRecords((), (), (), absent=True)
    assert left_out(UnitKind.NON_STORAGE, absent) == "absent: outside its PN records"
    empty = UnitRecords((), (), ())
    assert left_out(UnitKind.INTERCONNECTOR, empty) is not None
    # A plant unit with no PN inside its records stays incomplete.
    assert left_out(UnitKind.NON_STORAGE, empty) is None
    assert left_out(UnitKind.BATTERY, empty) is None
    # An interconnector with an acceptance is kept, PN or not.
    accepted = UnitRecords((), (), (), (Action(1, True, _flat(100)),))
    assert left_out(UnitKind.INTERCONNECTOR, accepted) is None
    assert left_out(UnitKind.INTERCONNECTOR, FULL) is None


def test_period_skips_left_out_units_and_keeps_gaps_incomplete() -> None:
    units = [
        _unit("G", UnitKind.NON_STORAGE),
        _unit("NEW", UnitKind.BATTERY),
        _unit("I", UnitKind.INTERCONNECTOR),
        _unit("GAP", UnitKind.NON_STORAGE),
    ]
    records = {
        "G": FULL,
        "NEW": UnitRecords((), (), (), absent=True),
        "I": UnitRecords((), (), ()),
        "GAP": UnitRecords((), (), ()),
    }
    period = _period(T0, units, records, GATE)
    codes = [u.bm_unit for u in period.units]
    assert codes == ["G", "GAP"]
    assert isinstance(period.units[0], UnitPeriod)
    assert isinstance(period.units[1], Incomplete)
