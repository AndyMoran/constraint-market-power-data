"""Disclosure rules (PLAN §10, PIPELINE_RULES §18, CODING §7.7)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from cmpd.definitions import (
    DefinitionsError,
    DisclosureRules,
    parse_disclosure,
    read_disclosure,
)
from cmpd.disclosure import Cell, DisclosureError, Sum, disclose, own_reason

CONFIG = Path(__file__).resolve().parents[1] / "config" / "preregistration.yaml"
RULES = DisclosureRules(3, 3, 2)


def test_config_holds_the_plans_thresholds() -> None:
    assert read_disclosure(CONFIG) == RULES


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("min_gas_portfolios", 0),
        ("complementary", "none"),
        ("joint_extra_gas_portfolios", -1),
    ],
)
def test_a_broken_disclosure_setting_is_refused(key: str, value: object) -> None:
    loaded: dict[str, Any] = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    loaded["definitions"]["disclosure"][key] = value
    with pytest.raises(DefinitionsError):
        parse_disclosure(loaded)


def test_own_thresholds() -> None:
    assert own_reason(Cell("a", 0.1, 3), RULES) == ""
    assert own_reason(Cell("a", 0.1, 2), RULES) != ""
    # SEIMPPR23: five gas portfolios but two peaker portfolios (§10).
    assert own_reason(Cell("p", 0.1, 5, peaker_portfolios=2), RULES) != ""
    # Jointly pivotal: k = 3 needs 5 gas portfolios; k = 2 needs 4.
    assert own_reason(Cell("j3", 0.1, 4, joint_k=3), RULES) != ""
    assert own_reason(Cell("j2", 0.1, 4, joint_k=2), RULES) == ""


def test_a_cell_recoverable_by_subtraction_is_withheld() -> None:
    """Counts: group A 10, group B 4 (only 2 gas portfolios), total 14.

    B is withheld on its own counts. Publishing A and the total would give
    B = 14 - 10, so the total is withheld too. A stays published.
    """
    cells = [Cell("A", 10, 5), Cell("B", 4, 2), Cell("total", 14, 7)]
    out = {p.name: p for p in disclose(cells, [Sum("total", ("A", "B"))], RULES)}
    assert out["B"].value is None
    assert out["total"].value is None
    assert out["total"].reason == "complementary: would reveal B"
    assert out["A"].value == 10


def test_a_withheld_total_with_every_part_shown_withholds_a_part() -> None:
    """The total has too few portfolios on its own; its parts pass. The parts
    would add up to it, so the first part by name is withheld."""
    cells = [Cell("A", 1, 3), Cell("B", 2, 3), Cell("total", 3, 2)]
    out = {p.name: p for p in disclose(cells, [Sum("total", ("A", "B"))], RULES)}
    assert out["A"].value is None
    assert out["B"].value == 2


def test_suppression_chains_through_sums() -> None:
    """X is withheld; sum 1 (S1 = X + Y) withholds S1; S1 is a part of sum 2
    (S2 = S1 + Z), which then withholds S2."""
    cells = [
        Cell("X", 1, 1),
        Cell("Y", 1, 3),
        Cell("S1", 2, 3),
        Cell("Z", 1, 3),
        Cell("S2", 3, 3),
    ]
    sums = [Sum("S1", ("X", "Y")), Sum("S2", ("S1", "Z"))]
    out = {p.name: p.value for p in disclose(cells, sums, RULES)}
    assert out == {"S1": None, "S2": None, "X": None, "Y": 1, "Z": 1}


def test_bad_tables_raise() -> None:
    with pytest.raises(DisclosureError):
        disclose([Cell("A", 1, 3), Cell("A", 1, 3)], [], RULES)
    with pytest.raises(DisclosureError):
        disclose([Cell("A", 1, 3)], [Sum("T", ("A",))], RULES)
