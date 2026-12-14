"""Offered energy, three ways (PLAN §5.3 and §5.6).

For each unit and half-hour this module computes the unit's offer headroom
and its offered energy under views V0, V1 and V2, and under the labelled
sensitivities. It works on records already selected as known at gate closure;
choosing those records from BMRS is the loader's job (PIPELINE_RULES §17).

Offer headroom is the integral over the half-hour of

    max(0, min(sum of offer-pair levels, MEL - PN))

in MWh. BOD levels are constant in the half-hour; PN and MEL are straight
lines between their published points. The integral is computed exactly: the
half-hour is split at every point where PN or MEL changes slope, and on each
piece MEL - PN is a straight line, whose clipped integral has a closed form.

Method choices this module makes that §5.3 and §5.6 do not spell out, each
in the decision log when Gate 1 is recorded:

- Before its adoption date a battery's V1 energy is the smaller of its offer
  headroom and MEL x 0.5 h (MEL integrated over the half-hour). MEL x 0.5 h
  takes MDO's place, and the offer rule still applies.
- The 25% cut applies to every declaration in V1: MDO after adoption and
  MEL x 0.5 h before it.
- A unit's capability, for the sensitivity without the offer rule, is the
  integral of max(0, MEL - PN): what it could add above PN, offered or not.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from fractions import Fraction
from itertools import pairwise

from cmpd.quantities import MW, MWh

FLAT_SLOPE_MW = 1e-12  # below this, a piece of MEL - PN is treated as flat


class OfferedError(Exception):
    """An input to offered energy breaks a contract the code relies on."""


class UnitKind(Enum):
    """How a unit enters the views (PLAN §5.3)."""

    NON_STORAGE = "non_storage"
    BATTERY = "battery"
    INTERCONNECTOR = "interconnector"


class View(Enum):
    """The three ways of counting batteries (PLAN §5.3)."""

    V0 = "V0"
    V1 = "V1"
    V2 = "V2"


class Sensitivity(Enum):
    """The main count and its labelled sensitivities (PLAN §5.3)."""

    MAIN = "main"
    DECLARATION_CUT = "v1_declaration_cut"
    CAPABILITY = "capability_without_offer_rule"
    INTERCONNECTORS = "interconnectors_at_offered_volume"


@dataclass(frozen=True)
class Ramp:
    """A straight-line level in MW from start to end."""

    start: datetime
    end: datetime
    from_mw: MW
    to_mw: MW

    def at(self, t: datetime) -> float:
        """The level at t, for start <= t <= end."""
        span = (self.end - self.start).total_seconds()
        share = (t - self.start).total_seconds() / span
        return self.from_mw + (self.to_mw - self.from_mw) * share


@dataclass(frozen=True)
class OfferPair:
    """One BOD pair for the half-hour: its number and its level above PN."""

    pair_id: int
    level_mw: MW


@dataclass(frozen=True)
class MdoNotice:
    """One MDO record: when it was published, what it covers, its energy."""

    published: datetime
    covers_from: datetime
    covers_to: datetime
    mdo_mwh: MWh


@dataclass(frozen=True)
class UnitPeriod:
    """One unit's inputs to offered energy for one half-hour, all present."""

    bm_unit: str
    start: datetime
    kind: UnitKind
    offers: bool
    headroom_mwh: MWh
    capability_mwh: MWh
    declared_mwh: MWh | None  # batteries only: MDO, or MEL x 0.5 h before adoption


@dataclass(frozen=True)
class Incomplete:
    """A unit's half-hour that cannot be computed, with its reason (§8 item 7)."""

    bm_unit: str
    start: datetime
    reason: str


@dataclass(frozen=True)
class Bounded:
    """A unit's half-hour with a hole in its published MEL (deviation D2), or
    an adopted battery's half-hour with no MDO at gate closure (deviation D3).

    Nothing is filled. The unit's offered energy is known only to lie between
    zero and an upper bound from its BOD: its offer levels held for the whole
    half-hour, with no MEL cap. An adopted battery's MDO, where there is one,
    still caps V1; under D3 there is none, so V1's bound is V2's.
    """

    bm_unit: str
    start: datetime
    kind: UnitKind
    reason: str
    offered_high_mwh: MWh  # sum of offer levels x 0.5 h
    mdo_mwh: MWh | None = None  # adopted batteries only


def bounded_period(
    inputs: UnitInputs, start: datetime, end: datetime, reason: str
) -> Bounded:
    """Deviations D2 and D3: bounds for a unit whose only gap is in its MEL,
    or, for an adopted battery, its MDO at gate closure."""
    hours = _check_span(start, end)
    if gap_in(inputs.pn, start, end) is not None:
        raise OfferedError(f"{inputs.bm_unit}: bounds need complete PN")
    level = offered_mw(inputs.pairs)
    mdo = inputs.mdo_mwh if inputs.adopted else None
    return Bounded(inputs.bm_unit, start, inputs.kind, reason, MWh(level * hours), mdo)


def energy_high_mwh(
    unit: Bounded, view: View, sensitivity: Sensitivity, cut: Fraction
) -> float:
    """Deviation D2: the most a bounded unit could offer in one view (PLAN §5.3).

    The least is always zero. Capability without the offer rule has no
    bound, because it rests on MEL alone.
    """
    if not 0 < cut < 1:
        raise OfferedError(f"declaration cut out of range: {cut}")
    if unit.kind is UnitKind.INTERCONNECTOR:
        return (
            unit.offered_high_mwh if sensitivity is Sensitivity.INTERCONNECTORS else 0.0
        )
    if unit.kind is UnitKind.NON_STORAGE:
        return unit.offered_high_mwh
    if view is View.V0:
        return 0.0
    energy = (
        math.inf if sensitivity is Sensitivity.CAPABILITY else unit.offered_high_mwh
    )
    if view is View.V2 or unit.mdo_mwh is None:
        return energy
    declared = unit.mdo_mwh
    if sensitivity is Sensitivity.DECLARATION_CUT:
        declared = MWh(declared * float(1 - cut))
    return min(energy, declared)


def offered_mw(pairs: Iterable[OfferPair]) -> MW:
    """The sum of the offer pairs' levels (BSC Section T, 3.4A.1).

    Offer pairs have positive pair numbers. A level of zero or below is not
    an offer.
    """
    return MW(sum(p.level_mw for p in pairs if p.pair_id > 0 and p.level_mw > 0))


def _check_span(start: datetime, end: datetime) -> float:
    if start.tzinfo is None or end.tzinfo is None:
        raise OfferedError("naive datetime")
    if end <= start:
        raise OfferedError(f"empty span {start} to {end}")
    return (end - start).total_seconds() / 3600


def gap_in(ramps: Sequence[Ramp], start: datetime, end: datetime) -> str | None:
    """Why the ramps fail to cover start to end exactly once, or None.

    A gap is missing data and gives a reason. An overlap means the loader did
    not choose the record in force, which is a fault in the code, so it raises.
    """
    if any(r.end <= r.start for r in ramps):
        raise OfferedError("a ramp ends at or before it starts")
    inside = sorted(
        (r for r in ramps if r.start < end and r.end > start), key=lambda r: r.start
    )
    if not inside or inside[0].start > start or inside[-1].end < end:
        return "not covered"
    for before, after in pairwise(inside):
        if after.start < before.end:
            raise OfferedError(f"ramps overlap at {after.start}")
        if after.start > before.end:
            return f"gap from {before.end}"
    return None


def _covering(ramps: Sequence[Ramp], a: datetime, b: datetime) -> Ramp:
    for ramp in ramps:
        if ramp.start <= a and ramp.end >= b:
            return ramp
    raise OfferedError(f"no ramp covers {a} to {b}")


def _area_below(x: float, cap: float) -> float:
    """The integral of clip(y, 0, cap) for y from 0 to x."""
    if x <= 0:
        return 0.0
    if x <= cap:
        return x * x / 2
    return cap * cap / 2 + cap * (x - cap)


def clipped_mean(d0: float, d1: float, cap: float) -> float:
    """Mean of clip(d, 0, cap) as d runs in a straight line from d0 to d1."""
    if cap <= 0:
        return 0.0
    if abs(d1 - d0) < FLAT_SLOPE_MW:
        return min(max(d0, 0.0), cap)
    return (_area_below(d1, cap) - _area_below(d0, cap)) / (d1 - d0)


def _clipped_integral_mwh(
    pn: Sequence[Ramp], mel: Sequence[Ramp], start: datetime, end: datetime, cap: float
) -> MWh:
    _ = _check_span(start, end)
    cuts = {start, end}
    for ramp in (*pn, *mel):
        cuts.update(t for t in (ramp.start, ramp.end) if start < t < end)
    points = sorted(cuts)
    total = 0.0
    for a, b in pairwise(points):
        p, m = _covering(pn, a, b), _covering(mel, a, b)
        d0, d1 = m.at(a) - p.at(a), m.at(b) - p.at(b)
        total += clipped_mean(d0, d1, cap) * (b - a).total_seconds() / 3600
    return MWh(total)


def offer_headroom_mwh(
    offered: MW, pn: Sequence[Ramp], mel: Sequence[Ramp], start: datetime, end: datetime
) -> MWh:
    """PLAN §5.3, offer headroom: the integral of max(0, min(offered, MEL - PN)).

    PN and MEL must each cover start to end exactly once (see `gap_in`).
    """
    if offered < 0:
        raise OfferedError(f"offered level below zero: {offered}")
    return _clipped_integral_mwh(pn, mel, start, end, offered)


def capability_mwh(
    pn: Sequence[Ramp], mel: Sequence[Ramp], start: datetime, end: datetime
) -> MWh:
    """The integral of max(0, MEL - PN), offered or not (§5.3's sensitivity)."""
    return _clipped_integral_mwh(pn, mel, start, end, math.inf)


def mel_energy_mwh(mel: Sequence[Ramp], start: datetime, end: datetime) -> MWh:
    """PLAN §5.6: MEL x 0.5 h, as the integral of max(0, MEL) over the half-hour."""
    zero = (Ramp(start, end, MW(0.0), MW(0.0)),)
    return _clipped_integral_mwh(zero, mel, start, end, math.inf)


def mdo_at_gate_closure(
    notices: Iterable[MdoNotice], start: datetime, gate_closure: timedelta
) -> MWh | None:
    """PLAN §5.3: the latest MDO published at or before gate closure that
    covers the half-hour's start, or None.
    """
    cutoff = start - gate_closure
    known = [
        n
        for n in notices
        if n.published <= cutoff and n.covers_from <= start < n.covers_to
    ]
    if not known:
        return None
    latest = max(known, key=lambda n: (n.published, n.covers_from, n.mdo_mwh))
    if latest.mdo_mwh < 0:
        raise OfferedError(f"MDO below zero at {start}: {latest.mdo_mwh}")
    return latest.mdo_mwh


@dataclass(frozen=True)
class UnitInputs:
    """One unit's records for one half-hour, as known at gate closure."""

    bm_unit: str
    kind: UnitKind
    pairs: tuple[OfferPair, ...]
    pn: tuple[Ramp, ...]
    mel: tuple[Ramp, ...]
    adopted: bool = False
    mdo_mwh: MWh | None = None


def unit_period(
    inputs: UnitInputs, start: datetime, end: datetime
) -> UnitPeriod | Incomplete:
    """Build one unit's half-hour, or say why it is incomplete (PLAN §8 item 7).

    A unit needs PN and MEL over the whole half-hour; an adopted battery also
    needs MDO. Nothing missing is filled.
    """
    _ = _check_span(start, end)
    if not inputs.bm_unit:
        raise OfferedError("a record without a BM unit ID")  # CODING §2.6
    for name, ramps in (("PN", inputs.pn), ("MEL", inputs.mel)):
        gap = gap_in(ramps, start, end)
        if gap is not None:
            return Incomplete(inputs.bm_unit, start, f"{name} {gap}")
    declared: MWh | None = None
    if inputs.kind is UnitKind.BATTERY:
        if inputs.adopted and inputs.mdo_mwh is None:
            return Incomplete(inputs.bm_unit, start, "MDO missing after adoption")
        declared = (
            inputs.mdo_mwh if inputs.adopted else mel_energy_mwh(inputs.mel, start, end)
        )
    level = offered_mw(inputs.pairs)
    return UnitPeriod(
        bm_unit=inputs.bm_unit,
        start=start,
        kind=inputs.kind,
        offers=level > 0,
        headroom_mwh=offer_headroom_mwh(level, inputs.pn, inputs.mel, start, end),
        capability_mwh=capability_mwh(inputs.pn, inputs.mel, start, end),
        declared_mwh=declared,
    )


def _battery_mwh(
    unit: UnitPeriod, view: View, sensitivity: Sensitivity, cut: Fraction
) -> MWh:
    if view is View.V0:
        return MWh(0.0)
    energy = (
        unit.capability_mwh
        if sensitivity is Sensitivity.CAPABILITY
        else unit.headroom_mwh
    )
    if view is View.V2:
        return energy
    if unit.declared_mwh is None:
        raise OfferedError(f"{unit.bm_unit}: battery without declared energy")
    declared = unit.declared_mwh
    if sensitivity is Sensitivity.DECLARATION_CUT:
        declared = MWh(declared * float(1 - cut))
    return MWh(min(energy, declared))


def offered_energy_mwh(
    unit: UnitPeriod, view: View, sensitivity: Sensitivity, cut: Fraction
) -> MWh:
    """PLAN §5.3: a unit's offered energy in a half-hour under one view.

    Non-storage units count their offer headroom in every view. Batteries
    count zero under V0, the smaller of headroom and declared energy under
    V1, and headroom under V2. Interconnectors count zero, except in their
    own sensitivity. A unit that offers nothing has zero headroom, so it adds
    nothing, unless the capability sensitivity drops the offer rule for
    batteries.
    """
    if not 0 < cut < 1:
        raise OfferedError(f"declaration cut out of range: {cut}")
    if unit.kind is UnitKind.INTERCONNECTOR:
        if sensitivity is Sensitivity.INTERCONNECTORS:
            return unit.headroom_mwh
        return MWh(0.0)
    if unit.kind is UnitKind.NON_STORAGE:
        return unit.headroom_mwh
    return _battery_mwh(unit, view, sensitivity, cut)
