"""Accepted gas where non-gas offers sufficed (PLAN §10 second exception, §14).

Written on 9 December 2026, after the freeze and after the baseline and the
all-gas counts were read. In the half-hours where non-gas offers could have
covered the relief NESO accepted (all-gas count (a): gas not needed), did
NESO accept gas anyway, and what share of the accepted relief came from gas?
It describes accepted actions only; it says nothing about NESO's reasons.

R is split by unit type into four slices that do not overlap and add up to
R: interconnector, then gas (registered gas capacity, whoever holds it), then
battery, then other. Each slice is computed as R is (`relief.accepted_mwh`):
flagged acceptances, energy above PN, never negative. A split that does not
add up to R within 0.001 MWh stops the run.

Public, for the main run's V0 and V1 sets only: M, N (half-hours with at
least the energy tolerance of accepted gas), S (some accepted gas below it),
the number left out of the shares (R at most 0.001 MWh), and the pooled
shares. Every figure but M is withheld unless the set's accepted gas came
from at least three gas portfolios; V0 is withheld beside V1 unless the
half-hours in V1's set but not V0's also meet that floor. Everything else is
internal. Run by `python -m cmpd.all_gas`, which writes the tables.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum

from cmpd.offered import Incomplete, UnitKind, View
from cmpd.portfolios import Portfolio, UnitRecord
from cmpd.relief import HALF_HOUR, ReliefPeriod, UnitActions, accepted_mwh
from cmpd.score import UnitRecords, left_out

SUM_TOLERANCE_MWH = 0.001  # slices must add up to R within this
MIN_R_FOR_SHARE_MWH = 0.001  # R at or below this is left out of the shares


class GasAcceptedError(Exception):
    """A split that breaks a check, or a set that cannot be compared."""


class Slice(Enum):
    """The four slices of R, in order of precedence (PLAN §10)."""

    INTERCONNECTOR = "interconnector"
    GAS = "gas"
    BATTERY = "battery"
    OTHER = "other"


def slice_of(unit: UnitRecord) -> Slice:
    """The one slice a unit's accepted energy falls in, by type alone.

    Example: a battery with registered gas capacity 0 held by a gas company
    is BATTERY; a unit with gas capacity held by nobody is GAS.
    """
    if unit.kind is UnitKind.INTERCONNECTOR:
        return Slice.INTERCONNECTOR
    if unit.gas_mw > 0:
        return Slice.GAS
    if unit.kind is UnitKind.BATTERY:
        return Slice.BATTERY
    return Slice.OTHER


@dataclass(frozen=True)
class Split:
    """R for one half-hour, split into slices, with the gas by holder."""

    start: datetime
    r_mwh: float
    slices: tuple[tuple[Slice, float], ...]  # every Slice, in enum order
    gas_by_portfolio: tuple[tuple[str, float], ...]  # gas portfolios, MWh > 0
    unowned_gas_mwh: float  # gas from units held by no portfolio
    unflagged_gas_mwh: float  # internal sensitivity; never part of R
    # Internal context, never part of R (check added 9 Dec 2026, §14):
    unflagged: tuple[tuple[Slice, float], ...] = ()  # unflagged, above PN
    below_pn: tuple[tuple[Slice, float], ...] = ()  # any flag, below PN
    units_accepted: tuple[tuple[Slice, int], ...] = ()  # any acceptance touching
    battery_offered_v1_mwh: float | None = None  # set by cmpd.all_gas

    def mwh(self, which: Slice) -> float:
        return dict(self.slices)[which]

    def context(self, which: Slice) -> tuple[float, float, int]:
        """(unflagged above PN, below PN, units with any acceptance)."""
        return (
            dict(self.unflagged).get(which, 0.0),
            dict(self.below_pn).get(which, 0.0),
            dict(self.units_accepted).get(which, 0),
        )


def _unflagged(actions: UnitActions) -> UnitActions:
    """The same acceptances with the flag flipped, so that accepted_mwh
    counts the energy under unflagged acceptances instead."""
    flipped = tuple(replace(a, so_flag=not a.so_flag) for a in actions.actions)
    return UnitActions(actions.bm_unit, flipped, actions.pn)


def relief_split(
    relief: ReliefPeriod,
    units: Sequence[UnitRecord],
    records: Mapping[str, UnitRecords],
    portfolios: Sequence[Portfolio],
) -> Split:
    """Split one scored half-hour's R by slice (PLAN §10 second exception).

    Units are taken exactly as `score._period` takes them for R: a unit with
    no records, left out, or with a defect adds nothing.

    Example: R 300 MWh from 180 MWh of gas (company A), 100 MWh from a
    battery held by A, and 20 MWh from an interconnector gives slices gas
    180, battery 100, interconnector 20, other 0; gas by portfolio A 180.
    """
    start = relief.start
    end = start + HALF_HOUR
    owner = {u: p for p in portfolios for u in p.units}
    totals = dict.fromkeys(Slice, 0.0)
    gas_by: dict[str, float] = {}
    unowned = unflagged = 0.0
    loose = dict.fromkeys(Slice, 0.0)
    below = dict.fromkeys(Slice, 0.0)
    touched = dict.fromkeys(Slice, 0)
    for unit in sorted(units, key=lambda u: u.bm_unit):
        rec = records.get(unit.bm_unit)
        if rec is None or left_out(unit.kind, rec) is not None or rec.defect:
            continue
        actions = UnitActions(unit.bm_unit, rec.actions, rec.pn)
        got = accepted_mwh(actions, start, end)
        if isinstance(got, Incomplete):
            raise GasAcceptedError(f"{start}: {unit.bm_unit} {got.reason}")
        energy = float(got[0])
        if energy < 0:
            raise GasAcceptedError(f"{start}: {unit.bm_unit} negative slice")
        which = slice_of(unit)
        totals[which] += energy
        other = accepted_mwh(_unflagged(actions), start, end)
        if not isinstance(other, Incomplete):
            loose[which] += float(other[0])
            below[which] += float(got[1]) + float(other[1])
        if any(r.start < end and r.end > start for a in rec.actions for r in a.ramps):
            touched[which] += 1
        if which is not Slice.GAS:
            continue
        holder = owner.get(unit.bm_unit)
        if energy > 0:
            if holder is None:
                unowned += energy
            elif holder.gas:
                gas_by[holder.code] = gas_by.get(holder.code, 0.0) + energy
        if not isinstance(other, Incomplete):
            unflagged += float(other[0])
    r_mwh = float(relief.r_mwh)
    if abs(sum(totals.values()) - r_mwh) > SUM_TOLERANCE_MWH:
        raise GasAcceptedError(
            f"{start}: slices add to {sum(totals.values()):.4f}, R is {r_mwh:.4f}"
        )
    return Split(
        start,
        r_mwh,
        tuple((s, totals[s]) for s in Slice),
        tuple(sorted(gas_by.items())),
        unowned,
        unflagged,
        tuple((s, loose[s]) for s in Slice),
        tuple((s, below[s]) for s in Slice),
        tuple((s, touched[s]) for s in Slice),
    )


@dataclass(frozen=True)
class SetFigures:
    """One set's figures. M is public; the rest only if the floor is met."""

    run: str
    view: View
    m: int
    n: int  # gas slice at least the energy tolerance
    s: int  # gas slice above zero but below the tolerance
    left_out_of_shares: int  # R at most MIN_R_FOR_SHARE_MWH
    shares: tuple[tuple[Slice, float | None], ...]  # None when no R is shared
    gas_portfolios: int  # internal: gas portfolios with accepted gas in the set
    largest_portfolio_share: float | None  # internal: of accepted gas held
    unowned_gas_mwh: float  # internal
    unflagged_gas_mwh: float  # internal
    battery_unflagged_mwh: float = 0.0  # internal
    battery_below_pn_mwh: float = 0.0  # internal
    half_hours_battery_accepted: int = 0  # internal: any battery acceptance
    battery_offered_v1_mwh: float | None = None  # internal


def _portfolios(splits: Iterable[Split]) -> dict[str, float]:
    held: dict[str, float] = {}
    for split in splits:
        for code, mwh in split.gas_by_portfolio:
            held[code] = held.get(code, 0.0) + mwh
    return held


def set_figures(
    run: str, view: View, splits: Sequence[Split], tolerance_mwh: float
) -> SetFigures:
    """Pool one set's splits (PLAN §10 second exception).

    Example: three half-hours with gas 0, 0.3 and 40 MWh, tolerance 0.5:
    M 3, N 1, S 1; the gas share counts all 40.3 MWh.
    """
    shared = [x for x in splits if x.r_mwh > MIN_R_FOR_SHARE_MWH]
    total_r = sum(x.r_mwh for x in shared)
    shares = tuple(
        (s, sum(x.mwh(s) for x in shared) / total_r if total_r > 0 else None)
        for s in Slice
    )
    held = _portfolios(splits)
    held_total = sum(held.values())
    return SetFigures(
        run=run,
        view=view,
        m=len(splits),
        n=sum(x.mwh(Slice.GAS) >= tolerance_mwh for x in splits),
        s=sum(0 < x.mwh(Slice.GAS) < tolerance_mwh for x in splits),
        left_out_of_shares=len(splits) - len(shared),
        shares=shares,
        gas_portfolios=len(held),
        largest_portfolio_share=max(held.values()) / held_total if held else None,
        unowned_gas_mwh=sum(x.unowned_gas_mwh for x in splits),
        unflagged_gas_mwh=sum(x.unflagged_gas_mwh for x in splits),
        battery_unflagged_mwh=sum(x.context(Slice.BATTERY)[0] for x in splits),
        battery_below_pn_mwh=sum(x.context(Slice.BATTERY)[1] for x in splits),
        half_hours_battery_accepted=sum(
            x.context(Slice.BATTERY)[2] > 0 for x in splits
        ),
        battery_offered_v1_mwh=(
            None
            if any(x.battery_offered_v1_mwh is None for x in splits)
            else sum(x.battery_offered_v1_mwh or 0.0 for x in splits)
        ),
    )


PUBLISHED = "published"
BELOW_FLOOR = "withheld: accepted gas came from fewer than three gas portfolios"
DIFFERENCE = "withheld: the half-hours in V1's set but not V0's fall below the floor"


def publication(
    v0: Sequence[Split], v1: Sequence[Split], min_portfolios: int
) -> dict[View, str]:
    """Which of the main run's V0 and V1 sets may show more than M.

    V0's set must lie inside V1's: counting batteries only adds non-gas
    offers. V0 is shown beside a shown V1 only if V1's extra half-hours meet
    the floor on their own, so that no figure can be found by subtraction.

    Example: V1's gas from portfolios A, B, C; V0's from A, B, C; the extra
    half-hours' gas from A alone: V1 published, V0 withheld.
    """
    inside = {x.start for x in v0}
    if not inside <= {x.start for x in v1}:
        raise GasAcceptedError("V0's set is not inside V1's")

    def meets(splits: Iterable[Split]) -> bool:
        return len(_portfolios(splits)) >= min_portfolios

    v1_ok = meets(v1)
    extra = [x for x in v1 if x.start not in inside]
    if not meets(v0):
        v0_status = BELOW_FLOOR
    elif v1_ok and extra and not meets(extra):
        v0_status = DIFFERENCE
    else:
        v0_status = PUBLISHED
    return {View.V0: v0_status, View.V1: PUBLISHED if v1_ok else BELOW_FLOOR}


def _mwh(value: float | None) -> str:
    return "" if value is None else f"{value:.3f}"


def _share(value: float | None) -> str:
    return "" if value is None else f"{value:.4f}"


def public_rows(
    group: str, figures: Sequence[SetFigures], status: Mapping[View, str]
) -> list[dict[str, object]]:
    """The public table: the main run's V0 and V1, M always, the rest only
    where published."""
    rows: list[dict[str, object]] = []
    for f in figures:
        if f.view not in status:
            continue
        shown = status[f.view] == PUBLISHED
        row: dict[str, object] = {
            "group": group,
            "run": f.run,
            "view": f.view.value,
            "status": status[f.view],
            "half_hours_M": f.m,
            "gas_at_least_tolerance_N": f.n if shown else "",
            "gas_below_tolerance_S": f.s if shown else "",
            "left_out_of_shares": f.left_out_of_shares if shown else "",
        }
        for s, value in f.shares:
            row[f"share_{s.value}"] = _share(value) if shown else ""
        rows.append(row)
    return rows


def internal_set_rows(figures: Sequence[SetFigures]) -> list[dict[str, object]]:
    """Every run and view's figures, with the floor's inputs. Internal."""
    rows: list[dict[str, object]] = []
    for f in figures:
        row: dict[str, object] = {
            "run": f.run,
            "view": f.view.value,
            "half_hours_M": f.m,
            "gas_at_least_tolerance_N": f.n,
            "gas_below_tolerance_S": f.s,
            "left_out_of_shares": f.left_out_of_shares,
        }
        for s, value in f.shares:
            row[f"share_{s.value}"] = _share(value)
        row["gas_portfolios"] = f.gas_portfolios
        row["largest_portfolio_share_of_gas"] = _share(f.largest_portfolio_share)
        row["unowned_gas_mwh"] = f"{f.unowned_gas_mwh:.3f}"
        row["unflagged_gas_mwh"] = f"{f.unflagged_gas_mwh:.3f}"
        row["half_hours_battery_accepted"] = f.half_hours_battery_accepted
        row["battery_unflagged_mwh"] = f"{f.battery_unflagged_mwh:.3f}"
        row["battery_below_pn_mwh"] = f"{f.battery_below_pn_mwh:.3f}"
        row["battery_offered_v1_mwh"] = _mwh(f.battery_offered_v1_mwh)
        rows.append(row)
    return rows


def internal_half_hour_rows(
    rows: Sequence[tuple[str, View, bool, Split]],
) -> list[dict[str, object]]:
    """Every scored half-hour's split, marked in or out of the set. Internal."""
    out: list[dict[str, object]] = []
    for run, view, in_set, x in rows:
        row: dict[str, object] = {
            "run": run,
            "view": view.value,
            "start_utc": x.start.isoformat(),
            "in_set": int(in_set),
            "r_mwh": f"{x.r_mwh:.3f}",
        }
        for s, mwh in x.slices:
            row[f"{s.value}_mwh"] = f"{mwh:.3f}"
        row["gas_portfolios"] = len(x.gas_by_portfolio)
        row["unowned_gas_mwh"] = f"{x.unowned_gas_mwh:.3f}"
        row["unflagged_gas_mwh"] = f"{x.unflagged_gas_mwh:.3f}"
        for s in Slice:
            loose, below, units = x.context(s)
            row[f"{s.value}_unflagged_mwh"] = f"{loose:.3f}"
            row[f"{s.value}_below_pn_mwh"] = f"{below:.3f}"
            row[f"{s.value}_units_accepted"] = units
        row["battery_offered_v1_mwh"] = _mwh(x.battery_offered_v1_mwh)
        out.append(row)
    return out
