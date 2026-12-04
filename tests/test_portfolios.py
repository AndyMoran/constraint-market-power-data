"""Portfolios (PLAN §5.4, §8), on small hand-made relief sides."""

from __future__ import annotations

import pytest

from cmpd.offered import UnitKind
from cmpd.portfolios import (
    Grouping,
    PortfolioError,
    UnitRecord,
    build_portfolios,
)

GAS, BATT = UnitKind.NON_STORAGE, UnitKind.BATTERY


def rec(
    unit: str,
    lead: str,
    kind: UnitKind = GAS,
    gas: float = 0.0,
    peaker: bool = False,
    parent: str | None = None,
    secondary: bool = False,
    bracketed: bool = False,
) -> UnitRecord:
    return UnitRecord(unit, lead, kind, gas, peaker, parent, secondary, bracketed)


SIDE = [
    rec("T_CCGT-1", "Alpha", gas=400.0),
    rec("E_BATT-1", "Alpha", BATT),
    rec("T_OCGT-1", "Beta", gas=50.0, peaker=True),
    rec("T_OCGT-2", "Beta", gas=50.0, peaker=True),
    rec("E_BATT-2", "Gamma", BATT, parent="Alpha Holdings"),
    rec("T_CCGT-2", "Delta", gas=300.0, parent="Alpha Holdings"),
    rec("T_MIX-1", "Epsilon", gas=20.0),
    rec("T_ENF-1", "Zeta", gas=444.0, bracketed=True),
    rec("2__SEC01", "Alpha", secondary=True),
]


def test_lead_party_grouping_spans_technologies() -> None:
    portfolios, excluded = build_portfolios(SIDE, Grouping.LEAD_PARTY, False)
    by_code = {p.code: p for p in portfolios}
    assert by_code["Alpha"].units == ("E_BATT-1", "T_CCGT-1")
    assert by_code["Alpha"].gas and not by_code["Alpha"].peaker
    assert by_code["Beta"].peaker
    assert not by_code["Gamma"].gas
    assert not by_code["Epsilon"].peaker  # untagged gas: all-gas metric only
    assert "Zeta" not in by_code
    assert by_code["secondary 2__SEC01"].units == ("2__SEC01",)
    assert excluded == ()
    assert [p.code for p in portfolios] == sorted(by_code)


def test_parent_grouping_joins_units_with_ownership_evidence() -> None:
    portfolios, _ = build_portfolios(SIDE, Grouping.PARENT, False)
    by_code = {p.code: p for p in portfolios}
    assert by_code["Alpha Holdings"].units == ("E_BATT-2", "T_CCGT-2")
    assert "Gamma" not in by_code and "Delta" not in by_code
    assert by_code["Alpha"].units == ("E_BATT-1", "T_CCGT-1")


def test_the_bracketed_unit_joins_only_in_the_inside_run() -> None:
    portfolios, _ = build_portfolios(SIDE, Grouping.LEAD_PARTY, True)
    assert "Zeta" in {p.code for p in portfolios}


def test_a_unit_without_a_lead_party_is_excluded_with_its_reason() -> None:
    _, excluded = build_portfolios([rec("T_X-1", " ")], Grouping.LEAD_PARTY, False)
    assert [(e.bm_unit, e.reason) for e in excluded] == [("T_X-1", "no lead party")]


@pytest.mark.parametrize(
    "bad",
    [
        rec("", "Alpha"),
        rec("T_X-1", "Alpha", gas=-1.0),
        rec("T_X-1", "Alpha", peaker=True),
    ],
)
def test_broken_records_raise(bad: UnitRecord) -> None:
    with pytest.raises(PortfolioError):
        build_portfolios([bad], Grouping.LEAD_PARTY, False)
