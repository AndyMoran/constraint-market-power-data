"""Exploratory all-gas counts for the primary group (PLAN §10 exception, §14).

Written on 9 December 2026, after the freeze and after the baseline was read.
The question came after the results: was gas as a whole needed to cover the
relief NESO accepted, within the submitted relief-side offers? Two counts,
fixed in PLAN §10 before any figure was computed:

- by unit (the primary count): the offered energy of relief-side units with
  no registered gas capacity is below pivotal_below x R, so gas units were
  needed;
- by portfolio: the offered energy of every portfolio that is not a gas
  portfolio is below pivotal_below x R, so all gas portfolios together, with
  every unit they hold, were needed.

The by-unit count can never exceed the by-portfolio count, and every
half-hour in which the three largest gas portfolios are jointly pivotal is
counted by portfolio; both are checked and a breach stops the run. Only the
aggregate counts are public; half-hour verdicts and energies stay internal.
It changes no rule, table or score.

The same run writes the accepted-gas tables of PLAN §10's second exception
(`cmpd.gas_accepted`): in each run's half-hours where gas was not needed by
unit, the share of R that came from gas and the other slices. Public:
`accepted_public.tsv`, the main run's V0 and V1 only, under the floor.

    python -m cmpd.all_gas --window baseline
"""

from __future__ import annotations

import argparse
import math
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import TextIO

from cmpd.access import AccessError, AccessPolicy, read_policy
from cmpd.definitions import read_definitions, read_disclosure, read_event_audit
from cmpd.gas_accepted import (
    PUBLISHED,
    SetFigures,
    Slice,
    Split,
    internal_half_hour_rows,
    internal_set_rows,
    public_rows,
    publication,
    relief_split,
    set_figures,
)
from cmpd.offered import (
    Bounded,
    UnitKind,
    UnitPeriod,
    View,
    energy_high_mwh,
    offered_energy_mwh,
)
from cmpd.pivotality import VIEWS, PeriodInputs, PeriodScore, Settings, Status
from cmpd.portfolios import Portfolio, UnitRecord
from cmpd.pull import CONFIG, RAW_ROOT, plan_window
from cmpd.relief import ReliefPeriod, forecast_count
from cmpd.score import _period
from cmpd.scoring import (
    SCORING_DIR,
    GroupRun,
    GroupUnits,
    _settings,
    _write_tsv,
    group_units,
    require_committed,
    score_group,
    verify_inputs,
)
from cmpd.window import build_records, forecast_rows

OUT_SUBDIR = "all_gas"
JOINT_K = 3  # the joint metric checked against: the three largest portfolios


class AllGasError(Exception):
    """The counts disagree with the scoring run, or a window is refused."""


@dataclass(frozen=True)
class Verdict:
    """Gas needed or not, or None where a MEL hole leaves it open (D2)."""

    low_mwh: float  # non-gas offered energy, MEL-hole units at zero
    high_mwh: float  # the same with MEL-hole units at their upper bound
    needed: bool | None


@dataclass(frozen=True)
class HalfHourVerdicts:
    """One scored half-hour under one view: both counts and the joint verdict."""

    start: datetime
    view: View
    r_mwh: float
    by_unit: Verdict
    by_portfolio: Verdict
    joint_k: bool


def _verdict(low: float, high: float, threshold: float) -> Verdict:
    if high < threshold:
        return Verdict(low, high, True)
    if low >= threshold:
        return Verdict(low, high, False)
    return Verdict(low, high, None)


def all_gas_view(
    period: PeriodInputs,
    portfolios: Sequence[Portfolio],
    gas_units: Iterable[str],
    view: View,
    settings: Settings,
) -> tuple[Verdict, Verdict]:
    """PLAN §10 exception: (by unit, by portfolio) for one half-hour and view.

    Only units held by some portfolio count, as in every Q (PLAN §5.4). A
    unit with a MEL hole (deviation D2) adds between zero and its upper
    bound; a verdict that differs across those bounds is None.

    Example: R 300 MWh. Gas units offer 1,750 MWh; a battery held by a
    non-gas company offers 120 under V1, and a battery held by a gas company
    offers 60. By unit, non-gas offers 180 < 300: gas needed. By portfolio,
    non-gas portfolios offer 120 < 300: all gas portfolios needed. Under V0
    both are 0.
    """
    relief = period.relief
    if not isinstance(relief, ReliefPeriod):
        raise AllGasError(f"{period.start}: no R")
    threshold = float(settings.pivotal_below) * relief.r_mwh * float(settings.r_scale)
    gas = set(gas_units)
    owner = {u: p for p in portfolios for u in p.units}
    unit_lo = unit_hi = port_lo = port_hi = 0.0
    for unit in period.units:
        holder = owner.get(unit.bm_unit)
        if holder is None:
            continue
        if isinstance(unit, UnitPeriod):
            lo = hi = float(
                offered_energy_mwh(
                    unit, view, settings.sensitivity, settings.v1_declaration_cut
                )
            )
        elif isinstance(unit, Bounded):
            lo = 0.0
            hi = energy_high_mwh(
                unit, view, settings.sensitivity, settings.v1_declaration_cut
            )
        else:
            raise AllGasError(f"{period.start}: {unit.bm_unit} is incomplete")
        if unit.bm_unit not in gas:
            unit_lo, unit_hi = unit_lo + lo, unit_hi + hi
        if not holder.gas:
            port_lo, port_hi = port_lo + lo, port_hi + hi
    return (
        _verdict(unit_lo, unit_hi, threshold),
        _verdict(port_lo, port_hi, threshold),
    )


def half_hour_verdicts(
    score: PeriodScore,
    period: PeriodInputs,
    portfolios: Sequence[Portfolio],
    gas_units: Iterable[str],
    settings: Settings,
) -> tuple[HalfHourVerdicts, ...]:
    """Both counts under every view for one scored half-hour, checked.

    Checks, where both verdicts are settled: gas needed by unit implies all
    gas portfolios needed; the top three jointly pivotal (the scoring run's
    own verdict) implies all gas portfolios needed. A breach raises.
    """
    if score.status is not Status.SCORED:
        raise AllGasError(f"{score.start}: not scored ({score.status.value})")
    relief = period.relief
    if not isinstance(relief, ReliefPeriod) or relief.start != score.start:
        raise AllGasError(f"{score.start}: R does not belong to this half-hour")
    k_index = settings.jointly_pivotal_k.index(JOINT_K)
    gas = tuple(gas_units)
    out = []
    for view in VIEWS:
        by_unit, by_port = all_gas_view(period, portfolios, gas, view, settings)
        joint = score.view(view).jointly_pivotal[k_index]
        if by_unit.needed and by_port.needed is False:
            raise AllGasError(f"{score.start}: {view.value} by unit exceeds portfolio")
        if joint and by_port.needed is False:
            raise AllGasError(f"{score.start}: {view.value} joint without all gas")
        r_mwh = relief.r_mwh * float(settings.r_scale)
        out.append(HalfHourVerdicts(score.start, view, r_mwh, by_unit, by_port, joint))
    return tuple(out)


@dataclass(frozen=True)
class RunCounts:
    """One run's aggregate counts under one view: the only public output."""

    run: str
    view: View
    scored: int
    by_unit: int
    by_unit_open: int
    by_portfolio: int
    by_portfolio_open: int


def run_counts(label: str, rows: Sequence[HalfHourVerdicts]) -> tuple[RunCounts, ...]:
    """Each view's counts over one run's scored half-hours."""
    out = []
    for view in VIEWS:
        mine = [r for r in rows if r.view is view]
        out.append(
            RunCounts(
                label,
                view,
                len(mine),
                sum(r.by_unit.needed is True for r in mine),
                sum(r.by_unit.needed is None for r in mine),
                sum(r.by_portfolio.needed is True for r in mine),
                sum(r.by_portfolio.needed is None for r in mine),
            )
        )
    return tuple(out)


def _battery_v1(period: PeriodInputs, settings: Settings) -> float | None:
    """Internal check: batteries' V1 offered energy on the relief side, held
    or not; None when a battery's MEL hole leaves it bounded."""
    total = 0.0
    for unit in period.units:
        if isinstance(unit, Bounded) and unit.kind is UnitKind.BATTERY:
            return None
        if isinstance(unit, UnitPeriod) and unit.kind is UnitKind.BATTERY:
            total += float(
                offered_energy_mwh(
                    unit, View.V1, settings.sensitivity, settings.v1_declaration_cut
                )
            )
    return total


def _on_side(units: GroupUnits, run: GroupRun) -> tuple[UnitRecord, ...]:
    spec = run.spec
    every = (*units.by_set[spec.unit_set], *units.interconnectors)
    return tuple(
        sorted(
            (u for u in every if spec.bracket_inside or not u.bracketed),
            key=lambda u: u.bm_unit,
        )
    )


def _f(mwh: float) -> str:
    return "inf" if math.isinf(mwh) else f"{mwh:.1f}"


def _needed(v: bool | None) -> str:
    return "open" if v is None else str(int(v))


def _count_table(rows: Sequence[RunCounts]) -> list[dict[str, object]]:
    return [
        {
            "run": r.run,
            "view": r.view.value,
            "scored": r.scored,
            "gas_needed_by_unit": r.by_unit,
            "open_by_unit": r.by_unit_open,
            "gas_needed_by_portfolio": r.by_portfolio,
            "open_by_portfolio": r.by_portfolio_open,
        }
        for r in rows
    ]


def _internal_table(
    rows: Sequence[tuple[str, HalfHourVerdicts]],
) -> list[dict[str, object]]:
    return [
        {
            "run": label,
            "start_utc": r.start.isoformat(),
            "view": r.view.value,
            "r_mwh": _f(r.r_mwh),
            "nongas_units_low_mwh": _f(r.by_unit.low_mwh),
            "nongas_units_high_mwh": _f(r.by_unit.high_mwh),
            "gas_needed_by_unit": _needed(r.by_unit.needed),
            "nongas_portfolios_low_mwh": _f(r.by_portfolio.low_mwh),
            "nongas_portfolios_high_mwh": _f(r.by_portfolio.high_mwh),
            "gas_needed_by_portfolio": _needed(r.by_portfolio.needed),
            f"joint{JOINT_K}": int(r.joint_k),
        }
        for label, r in rows
    ]


def all_gas_window(
    repo_root: Path, raw: Path, out_dir: Path, name: str, policy: AccessPolicy
) -> dict[str, object]:
    """Both counts for every run of the primary group over one plan window.

    Refuses what the scoring run refuses: a window the access policy refuses,
    the method window, and saved files that differ from their meta records.
    """
    config = repo_root / CONFIG
    window = plan_window(config, repo_root, name)
    if name == "method_development":
        raise AllGasError("the method window is never scored (PLAN v2.1.24)")
    reason = policy.refusal(window.first, window.last)
    if reason is not None:
        raise AccessError(f"{name}: {reason}")
    _ = verify_inputs(raw)
    definitions = read_definitions(config)
    rules = read_disclosure(config)
    group = definitions.primary.code
    gate = timedelta(minutes=definitions.gate_closure_minutes_before_start)
    units = group_units(repo_root, raw, group, window)
    rows = forecast_rows(raw, group)
    count = forecast_count(
        group, rows, window.first, window.last, definitions.min_flow_to_limit_ratio
    )
    records = build_records(raw, units.every_unit(), count.near_limit, gate)
    runs = score_group(window, group, units, records, rows, definitions)
    tolerance = float(read_event_audit(config).energy_tolerance_mwh)
    counts: list[RunCounts] = []
    internal: list[tuple[str, HalfHourVerdicts]] = []
    figures: list[SetFigures] = []
    split_rows: list[tuple[str, View, bool, Split]] = []
    main_sets: dict[View, list[Split]] = {}
    for run in runs:
        if run.gas_portfolios < rules.min_gas_portfolios:
            raise AllGasError(
                f"{run.spec.label}: {run.gas_portfolios} gas portfolios, "
                "too few for a group result (PLAN §10)"
            )
        settings = _settings(definitions, run.spec)
        on_side = _on_side(units, run)
        gas_units = [u.bm_unit for u in on_side if u.gas_mw > 0]
        found: list[HalfHourVerdicts] = []
        sets: dict[View, list[Split]] = {view: [] for view in VIEWS}
        for s in run.result.scores:
            if s.status is not Status.SCORED:
                continue
            at = records.get(s.start, {})
            period = _period(s.start, on_side, at, gate)
            verdicts = half_hour_verdicts(
                s, period, run.result.portfolios, gas_units, settings
            )
            found.extend(verdicts)
            if not isinstance(period.relief, ReliefPeriod):  # pragma: no cover
                raise AllGasError(f"{s.start}: no R")
            split = relief_split(period.relief, on_side, at, run.result.portfolios)
            split = replace(split, battery_offered_v1_mwh=_battery_v1(period, settings))
            for v in verdicts:
                in_set = v.by_unit.needed is False
                split_rows.append((run.spec.label, v.view, in_set, split))
                if in_set:
                    sets[v.view].append(split)
        counts.extend(run_counts(run.spec.label, found))
        internal.extend((run.spec.label, v) for v in found)
        for view in VIEWS:
            figures.append(set_figures(run.spec.label, view, sets[view], tolerance))
        if run is runs[0]:
            main_sets = sets
    target = out_dir / OUT_SUBDIR
    _write_tsv(target / "counts_public.tsv", _count_table(counts))
    _write_tsv(target / "half_hours_internal.tsv", _internal_table(internal))
    main_run = runs[0].spec.label
    status = publication(
        main_sets[View.V0], main_sets[View.V1], rules.min_gas_portfolios
    )
    main_figures = [f for f in figures if f.run == main_run]
    _write_tsv(target / "accepted_public.tsv", public_rows(group, main_figures, status))
    _write_tsv(target / "accepted_sets_internal.tsv", internal_set_rows(figures))
    _write_tsv(
        target / "accepted_half_hours_internal.tsv",
        internal_half_hour_rows(split_rows),
    )
    summary: dict[str, object] = {"group": group, "run": main_run}
    for c in counts:
        if c.run == main_run:
            summary[f"scored_{c.view.value}"] = c.scored
            summary[f"by_unit_{c.view.value}"] = c.by_unit
            summary[f"by_portfolio_{c.view.value}"] = c.by_portfolio
            summary[f"open_{c.view.value}"] = c.by_unit_open + c.by_portfolio_open
    for f in main_figures:
        if f.view in status:
            key = f.view.value
            summary[f"accepted_status_{key}"] = status[f.view]
            summary[f"accepted_M_{key}"] = f.m
            if status[f.view] == PUBLISHED:
                share = dict(f.shares)[Slice.GAS]
                summary[f"accepted_N_{key}"] = f.n
                summary[f"accepted_S_{key}"] = f.s
                summary[f"accepted_gas_share_{key}"] = (
                    "" if share is None else f"{share:.4f}"
                )
    return summary


def _counts_by(rows: Mapping[str, object]) -> list[str]:
    return [f"{key}\t{rows[key]}" for key in sorted(rows)]


def main(
    argv: Sequence[str] | None = None,
    repo_root: Path = Path("."),
    out: TextIO = sys.stdout,
    policy: AccessPolicy | None = None,
    check_code: Callable[[Path], None] = require_committed,
) -> int:
    """Count one plan window and print the main run's counts."""
    parser = argparse.ArgumentParser(prog="python -m cmpd.all_gas")
    parser.add_argument("--window", required=True)
    parser.add_argument("--raw", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    check_code(repo_root)
    raw = repo_root / (args.raw or RAW_ROOT / args.window)
    out_dir = repo_root / (args.out or SCORING_DIR / args.window)
    if policy is None:
        policy = read_policy(repo_root / CONFIG, repo_root)
    summary = all_gas_window(repo_root, raw, out_dir, args.window, policy)
    for line in _counts_by(summary):
        print(line, file=out)
    print(f"tables\t{out_dir / OUT_SUBDIR}", file=out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
