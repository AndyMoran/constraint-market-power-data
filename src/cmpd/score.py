"""Score one group over one window, from records to shares (PLAN §5.1-5.5).

This joins the stages: the forecast gives near-limit half-hours (§5.1);
each relief-side unit's records give its offered energy (§5.3) and its
accepted relief (§5.2); units are grouped into portfolios (§5.4); each
half-hour is scored and the shares counted by day (§5.5).

The records for a half-hour are those known at its gate closure. Choosing
them from BMRS is the loader's job (PIPELINE_RULES §17); the known-answer
tests (§7) build them directly.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from fractions import Fraction
from typing import Any

from cmpd.offered import (
    Bounded,
    Incomplete,
    MdoNotice,
    OfferPair,
    Ramp,
    UnitInputs,
    UnitKind,
    UnitPeriod,
    bounded_period,
    mdo_at_gate_closure,
    unit_period,
)
from cmpd.pivotality import (
    CountTable,
    PeriodInputs,
    PeriodScore,
    Settings,
    Share,
    count_table,
    metrics,
    score_period,
)
from cmpd.portfolios import Excluded, Grouping, Portfolio, UnitRecord, build_portfolios
from cmpd.relief import (
    Action,
    ForecastCount,
    UnitActions,
    forecast_count,
    relief_period,
)

HALF_HOUR = timedelta(minutes=30)
# Deviation D2 (PLAN §14): a unit whose only missing record is part of its
# MEL is bounded, not incomplete. `unit_period` checks PN before MEL, so this
# reason means PN, BOD and any MDO are complete.
MEL_HOLE = "MEL "
# Deviation D3 (PLAN §14, 14 December 2026): an adopted battery with no MDO
# at gate closure is bounded the same way. `unit_period` checks PN and MEL
# before MDO, so this reason means they are complete.
MDO_GAP = "MDO missing after adoption"


@dataclass(frozen=True)
class UnitRecords:
    """One unit's records for one half-hour, as known at its gate closure."""

    pairs: tuple[OfferPair, ...]
    pn: tuple[Ramp, ...]
    mel: tuple[Ramp, ...]
    actions: tuple[Action, ...] = ()
    adopted: bool = False
    mdo: tuple[MdoNotice, ...] = ()
    defect: str | None = None  # why the loader could not use a record, if so
    absent: bool = False  # outside the unit's PN records in the window


def left_out(kind: UnitKind, records: UnitRecords) -> str | None:
    """Why a unit is left out of one half-hour, or None (PLAN v2.1.24).

    A unit is absent before its first PN record in the window and after its
    last, when no acceptance touches the half-hour: it was not in the
    Balancing Mechanism then. An interconnector unit with no PN and no
    acceptance in the half-hour holds no position: it offers nothing in any
    view and adds nothing to R. A gap anywhere else stays incomplete.
    """
    if records.absent:
        return "absent: outside its PN records"
    if kind is UnitKind.INTERCONNECTOR and not records.pn and not records.actions:
        return "interconnector: no PN and no acceptance"
    return None


@dataclass(frozen=True)
class Window:
    """One group's window: forecast rows, relief-side units and their records."""

    group: str
    first: date
    last: date
    forecast_rows: tuple[Mapping[str, Any], ...]
    units: tuple[UnitRecord, ...]
    records: Mapping[datetime, Mapping[str, UnitRecords]]  # by half-hour, then unit


@dataclass(frozen=True)
class Run:
    """How one scoring run groups units and places the bracketed unit."""

    grouping: Grouping = Grouping.LEAD_PARTY
    bracket_inside: bool = True


@dataclass(frozen=True)
class WindowResult:
    """Everything one run reports for one group and window."""

    forecast: ForecastCount
    portfolios: tuple[Portfolio, ...]
    excluded_units: tuple[Excluded, ...]
    scores: tuple[PeriodScore, ...]
    shares: Mapping[str, Share]
    table: CountTable
    days: tuple[date, ...]


def _period(
    start: datetime,
    units: Sequence[UnitRecord],
    records: Mapping[str, UnitRecords],
    gate_closure: timedelta,
) -> PeriodInputs:
    """One near-limit half-hour's inputs; a unit without records is incomplete."""
    end = start + HALF_HOUR
    offered: list[UnitPeriod | Incomplete | Bounded] = []
    actions: list[UnitActions] = []
    for unit in units:
        rec = records.get(unit.bm_unit)
        if rec is None:
            offered.append(Incomplete(unit.bm_unit, start, "no records"))
            continue
        if left_out(unit.kind, rec) is not None:
            continue
        if rec.defect is not None:
            offered.append(Incomplete(unit.bm_unit, start, rec.defect))
            continue
        mdo = mdo_at_gate_closure(rec.mdo, start, gate_closure) if rec.adopted else None
        inputs = UnitInputs(
            unit.bm_unit, unit.kind, rec.pairs, rec.pn, rec.mel, rec.adopted, mdo
        )
        built = unit_period(inputs, start, end)
        if isinstance(built, Incomplete) and (
            built.reason.startswith(MEL_HOLE) or built.reason == MDO_GAP
        ):
            offered.append(bounded_period(inputs, start, end, built.reason))
        else:
            offered.append(built)
        actions.append(UnitActions(unit.bm_unit, rec.actions, rec.pn))
    return PeriodInputs(start, relief_period(actions, start), tuple(offered))


def score_window(
    window: Window,
    run: Run,
    settings: Settings,
    ratio: Fraction,
    gate_closure: timedelta,
) -> WindowResult:
    """PLAN §5.1-5.5: score every near-limit half-hour of one window.

    Units on the relief side are every unit in `window.units`, with the
    bracketed unit only when `run.bracket_inside` is true. Their relief and
    offered energy are counted whether or not they belong to a portfolio.
    """
    count = forecast_count(
        window.group, window.forecast_rows, window.first, window.last, ratio
    )
    portfolios, excluded = build_portfolios(
        window.units, run.grouping, run.bracket_inside
    )
    on_side = sorted(
        (u for u in window.units if run.bracket_inside or not u.bracketed),
        key=lambda u: u.bm_unit,
    )
    scores = tuple(
        score_period(
            _period(start, on_side, window.records.get(start, {}), gate_closure),
            portfolios,
            settings,
        )
        for start in count.near_limit
    )
    n_days = (window.last - window.first).days + 1
    days = tuple(window.first + timedelta(days=i) for i in range(n_days))
    return WindowResult(
        forecast=count,
        portfolios=portfolios,
        excluded_units=excluded,
        scores=scores,
        shares=metrics(scores, settings.jointly_pivotal_k),
        table=count_table(scores),
        days=days,
    )
