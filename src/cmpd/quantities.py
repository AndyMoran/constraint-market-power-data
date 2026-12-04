"""Power and energy as distinct types (CODING §2.5).

MW is power and MWh is energy. mypy refuses an expression that adds one to
the other. Each direction of conversion is one function, with the duration
as an argument.
"""

from __future__ import annotations

from typing import NewType

MW = NewType("MW", float)
MWh = NewType("MWh", float)

HALF_HOUR_H = 0.5


class QuantityError(Exception):
    """A duration or quantity is out of range."""


def mw_to_mwh(power: MW, hours: float) -> MWh:
    """Energy delivered at a constant power for a duration in hours."""
    if hours < 0:
        raise QuantityError(f"negative duration: {hours} h")
    return MWh(power * hours)


def mwh_to_mw(energy: MWh, hours: float) -> MW:
    """The constant power that delivers an energy over a duration in hours."""
    if hours <= 0:
        raise QuantityError(f"duration must be above zero: {hours} h")
    return MW(energy / hours)
