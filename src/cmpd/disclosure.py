"""Disclosure rules for Part 2's public results (PLAN §10, PIPELINE_RULES §18).

A cell is published only if it cannot identify a portfolio:

- a group result needs at least `min_gas_portfolios` gas portfolios;
- a peaker-slice result needs at least `min_peaker_portfolios` peaker
  portfolios, whatever the gas count;
- a result for k portfolios jointly pivotal needs k + `joint_extra` gas
  portfolios;
- an event-audit count needs `min_battery_lead_parties` battery lead
  parties among the batteries it counts, where the rules set one.

Then complementary suppression: where cells add up to a published total, a
withheld cell could be recovered by subtraction. For every such sum, if
exactly one of its members (the total or a part) is withheld, another is
withheld too: the total if it is still published, otherwise the first
published part by name. This repeats until no sum has exactly one member
withheld. In doubt, withhold.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from cmpd.definitions import DisclosureRules


class DisclosureError(Exception):
    """Cells or sums break a contract the rules rely on."""


@dataclass(frozen=True)
class Cell:
    """One public number and the portfolio counts behind it."""

    name: str
    value: float
    gas_portfolios: int
    peaker_portfolios: int | None = None  # set for peaker-slice cells
    joint_k: int | None = None  # set for jointly pivotal cells
    battery_lead_parties: int | None = None  # set for event-audit cells


@dataclass(frozen=True)
class Sum:
    """A published total and the cells that add up to it."""

    total: str
    parts: tuple[str, ...]


@dataclass(frozen=True)
class Published:
    """A cell as released: its value, or None and the reason it is withheld."""

    name: str
    value: float | None
    reason: str


def own_reason(cell: Cell, rules: DisclosureRules) -> str:
    """PLAN §10: why a cell is withheld on its own counts, or '' if it is not."""
    if cell.gas_portfolios < rules.min_gas_portfolios:
        return f"fewer than {rules.min_gas_portfolios} gas portfolios"
    if (
        cell.peaker_portfolios is not None
        and cell.peaker_portfolios < rules.min_peaker_portfolios
    ):
        return f"fewer than {rules.min_peaker_portfolios} peaker portfolios"
    if cell.battery_lead_parties is not None:
        floor = rules.min_battery_lead_parties
        if floor is None:
            raise DisclosureError(f"{cell.name}: no battery lead-party floor set")
        if cell.battery_lead_parties < floor:
            return f"fewer than {floor} battery lead parties"
    if cell.joint_k is not None:
        needed = cell.joint_k + rules.joint_extra_gas_portfolios
        if cell.gas_portfolios < needed:
            return f"fewer than {needed} gas portfolios for {cell.joint_k} jointly"
    return ""


def _complement(sums: Sequence[Sum], reasons: dict[str, str]) -> bool:
    """Withhold one more member of the first sum that would reveal a cell."""
    for s in sorted(sums, key=lambda x: (x.total, x.parts)):
        members = (s.total, *sorted(s.parts))
        withheld = [m for m in members if reasons[m]]
        if len(withheld) != 1:
            continue
        target = next(m for m in members if not reasons[m])
        reasons[target] = f"complementary: would reveal {withheld[0]}"
        return True
    return False


def disclose(
    cells: Sequence[Cell], sums: Sequence[Sum], rules: DisclosureRules
) -> tuple[Published, ...]:
    """PLAN §10: every cell, published or withheld with its reason, by name."""
    names = sorted(c.name for c in cells)
    if len(names) != len(set(names)):
        raise DisclosureError("two cells share a name")
    known = set(names)
    for s in sums:
        if s.total not in known or not set(s.parts) <= known or not s.parts:
            raise DisclosureError(f"sum {s.total} names an unknown cell")
    reasons = {c.name: own_reason(c, rules) for c in cells}
    for _ in range(len(names)):
        if not _complement(sums, reasons):
            break
    values = {c.name: c.value for c in cells}
    return tuple(
        Published(n, None if reasons[n] else values[n], reasons[n]) for n in names
    )
