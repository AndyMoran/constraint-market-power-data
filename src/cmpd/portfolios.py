"""Portfolios: which company each relief-side unit counts for (PLAN §5.4, §8).

A portfolio holds all of one company's units on the relief side, of every
kind, so its batteries count in its own offered energy and never in its
rivals'. Units are grouped by BMRS lead party, or, as a sensitivity, by
parent company where ownership evidence names one. Secondary units form a
portfolio each. A gas portfolio owns registered gas capacity on the relief
side; a peaker portfolio is a gas portfolio whose gas units are all tagged
peakers. Enfield's bracketed unit (§8) is placed inside or outside by run.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from cmpd.offered import UnitKind


class PortfolioError(Exception):
    """A unit record breaks a contract the portfolio rules rely on."""


class Grouping(Enum):
    """How units are grouped into portfolios (PLAN §5.4)."""

    LEAD_PARTY = "bmrs_lead_party"
    PARENT = "parent_company"


@dataclass(frozen=True)
class UnitRecord:
    """One unit on the relief side, or bracketed, with what §5.4 needs of it."""

    bm_unit: str
    lead_party: str
    kind: UnitKind
    gas_mw: float  # registered gas capacity; 0 for a unit with none
    peaker: bool  # the Gate 0 tag; False for untagged and non-gas units
    parent: str | None = None  # named only where ownership evidence shows it
    secondary: bool = False
    bracketed: bool = False


@dataclass(frozen=True)
class Portfolio:
    """A company's units on the relief side, and whether it is gas or peaker."""

    code: str
    units: tuple[str, ...]
    gas: bool
    peaker: bool


@dataclass(frozen=True)
class Excluded:
    """A unit left out of every portfolio, with its reason (CODING §2.6)."""

    bm_unit: str
    reason: str


def _code(unit: UnitRecord, grouping: Grouping) -> str:
    if unit.secondary:
        return f"secondary {unit.bm_unit}"
    if grouping is Grouping.PARENT and unit.parent:
        return unit.parent
    return unit.lead_party


def _portfolio(code: str, members: list[UnitRecord]) -> Portfolio:
    gas_units = [u for u in members if u.gas_mw > 0]
    return Portfolio(
        code=code,
        units=tuple(sorted(u.bm_unit for u in members)),
        gas=bool(gas_units),
        peaker=bool(gas_units) and all(u.peaker for u in gas_units),
    )


def build_portfolios(
    units: Iterable[UnitRecord], grouping: Grouping, bracket_inside: bool
) -> tuple[tuple[Portfolio, ...], tuple[Excluded, ...]]:
    """PLAN §5.4: group relief-side units into portfolios, sorted by code.

    A bracketed unit joins only when `bracket_inside` is true (§8, Enfield).
    A unit with no BM unit ID raises; one with no lead party is excluded with
    its reason, never grouped under a placeholder.
    """
    members: dict[str, list[UnitRecord]] = {}
    excluded: list[Excluded] = []
    for unit in sorted(units, key=lambda u: u.bm_unit):
        if not unit.bm_unit:
            raise PortfolioError("a unit record without a BM unit ID")
        if unit.gas_mw < 0:
            raise PortfolioError(f"{unit.bm_unit}: gas capacity below zero")
        if unit.peaker and unit.gas_mw <= 0:
            raise PortfolioError(f"{unit.bm_unit}: a peaker tag without gas")
        if unit.bracketed and not bracket_inside:
            continue
        if not unit.lead_party.strip():
            excluded.append(Excluded(unit.bm_unit, "no lead party"))
            continue
        members.setdefault(_code(unit, grouping), []).append(unit)
    portfolios = tuple(_portfolio(code, members[code]) for code in sorted(members))
    return portfolios, tuple(excluded)
