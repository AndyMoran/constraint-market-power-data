"""Exploratory day-level description of a scored plan window (PLAN §14).

Written on 7 December 2026, after the freeze and after the baseline was read.
It describes the primary group's main run, Enfield inside, by day and by
half-hour, and lists each day's back-to-back stretches. It changes no rule,
table or score, and every half-hour verdict it reports is the scoring code's
own. Its outputs are description, not tests: they were looked for after the
baseline's results were seen.

Public outputs carry no lead party, parent company or BM unit. The joint
columns follow PLAN §10's k + 2 rule; the three largest portfolios' own
offered energy stays in an internal file.

    python -m cmpd.describe --window baseline
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TextIO

from cmpd.access import AccessError, AccessPolicy, read_policy
from cmpd.definitions import Definitions, read_definitions, read_disclosure
from cmpd.offered import UnitKind, UnitPeriod, View, offered_energy_mwh
from cmpd.pivotality import PeriodInputs, PeriodScore, Settings, Status, portfolio_q
from cmpd.portfolios import Portfolio, build_portfolios
from cmpd.pull import CONFIG, RAW_ROOT, plan_window
from cmpd.relief import ReliefPeriod, forecast_count
from cmpd.score import Run as ScoreRun
from cmpd.score import Window, _period, score_window
from cmpd.scoring import (
    SCORING_DIR,
    CostDays,
    RunSpec,
    UnitSet,
    _settings,
    _write_tsv,
    group_units,
    read_cost_days,
    read_cross_check,
    require_committed,
    run_specs,
    verify_inputs,
)
from cmpd.window import build_records, forecast_rows

JOINT_K = 3  # the joint metric described: the three largest gas portfolios
HALF_HOUR = timedelta(minutes=30)
OUT_SUBDIR = "describe"


class DescribeError(Exception):
    """The description disagrees with the scoring run it describes."""


@dataclass(frozen=True)
class DayRow:
    """One day's near-limit half-hours by status, and its joint verdicts."""

    day: date
    near_limit: int
    scored: int
    r_below_minimum: int
    incomplete: int
    one_pivotal_v0: int
    joint_v0: int
    joint_v1: int
    cost_above_zero: bool | None  # None when no cost file was saved


@dataclass(frozen=True)
class HalfHourRow:
    """One scored half-hour: R, and offered energy split around the top k."""

    start: datetime
    r_mwh: float
    top_k_v0_mwh: float  # internal only: the k largest portfolios' own energy
    others_v0_mwh: float
    others_v1_mwh: float
    battery_v1_mwh: float
    joint_v0: bool
    joint_v1: bool
    bounded: bool  # offered energy shown is a lower bound (deviation D2)


@dataclass(frozen=True)
class Stretch:
    """A run of scored half-hours on one day, each starting 30 minutes later."""

    day: date
    first: datetime
    last: datetime
    half_hours: int


def day_rows(
    scores: Sequence[PeriodScore],
    days: Iterable[date],
    cost_days: CostDays | None,
    k_index: int,
) -> tuple[DayRow, ...]:
    """Each day with a near-limit half-hour or a cost above zero, in order.

    Example: two half-hours on 17 December, one scored and jointly pivotal
    under V0 only, one below the R minimum, give near_limit 2, scored 1,
    r_below_minimum 1, joint_v0 1, joint_v1 0.
    """
    by_day: dict[date, list[PeriodScore]] = {}
    for s in scores:
        by_day.setdefault(s.day, []).append(s)
    rows = []
    for day in sorted(days):
        found = by_day.get(day, [])
        cost = None if cost_days is None else day in cost_days.days_above_zero
        if not found and not cost:
            continue
        scored = [s for s in found if s.status is Status.SCORED]
        rows.append(
            DayRow(
                day=day,
                near_limit=len(found),
                scored=len(scored),
                r_below_minimum=sum(s.status is Status.LOW_R for s in found),
                incomplete=sum(s.status is Status.INCOMPLETE for s in found),
                one_pivotal_v0=sum(s.view(View.V0).pivotal_gas for s in scored),
                joint_v0=sum(s.view(View.V0).jointly_pivotal[k_index] for s in scored),
                joint_v1=sum(s.view(View.V1).jointly_pivotal[k_index] for s in scored),
                cost_above_zero=cost,
            )
        )
    return tuple(rows)


def _split(
    q: Mapping[str, float], gas: Sequence[str], k: int
) -> tuple[float, float, bool]:
    """The top k gas portfolios' energy, everyone else's, and whether every
    one of the top k offers above zero, ranked as PLAN §5.5's joint rule
    ranks them: by energy, ties by code."""
    top = sorted(gas, key=lambda c: (-q[c], c))[:k]
    top_mwh = sum(q[c] for c in top)
    return (
        top_mwh,
        sum(q.values()) - top_mwh,
        len(top) == k and all(q[c] > 0 for c in top),
    )


def half_hour_row(
    score: PeriodScore,
    period: PeriodInputs,
    portfolios: Sequence[Portfolio],
    settings: Settings,
    k_index: int,
) -> HalfHourRow:
    """PLAN §5.5's joint test for one scored half-hour, shown as energies.

    The verdicts are the scoring run's. Where no MEL hole was bounded, the
    energies are checked against them: the top k are jointly pivotal exactly
    when everyone else's offered energy is below pivotal_below x R. A
    mismatch raises, so the energies always explain the published verdict.

    Example: R 470 MWh; the top three offer 1,464.5 MWh; the rest offer
    270.2 MWh without batteries and 456.4 MWh with them. Both sums are below
    470, so the three are jointly pivotal under V0 and V1.
    """
    if score.status is not Status.SCORED:
        raise DescribeError(f"{score.start}: not scored ({score.status.value})")
    relief = period.relief
    if not isinstance(relief, ReliefPeriod) or relief.start != score.start:
        raise DescribeError(f"{score.start}: R does not belong to this half-hour")
    r_mwh = relief.r_mwh * float(settings.r_scale)
    k = settings.jointly_pivotal_k[k_index]
    units = [u for u in period.units if isinstance(u, UnitPeriod)]
    gas = [p.code for p in portfolios if p.gas]
    owned = {u for p in portfolios for u in p.units}
    split = {}
    for view in (View.V0, View.V1):
        q = portfolio_q(units, portfolios, view, settings)
        top_mwh, others_mwh, all_offer = _split(q, gas, k)
        verdict = score.view(view).jointly_pivotal[k_index]
        mine = all_offer and others_mwh < float(settings.pivotal_below) * r_mwh
        if not score.bounded and mine != verdict:
            raise DescribeError(f"{score.start}: {view.value} disagrees with scoring")
        split[view] = (top_mwh, others_mwh, verdict)
    battery = sum(
        offered_energy_mwh(
            u, View.V1, settings.sensitivity, settings.v1_declaration_cut
        )
        for u in units
        if u.kind is UnitKind.BATTERY and u.bm_unit in owned
    )
    return HalfHourRow(
        start=score.start,
        r_mwh=r_mwh,
        top_k_v0_mwh=split[View.V0][0],
        others_v0_mwh=split[View.V0][1],
        others_v1_mwh=split[View.V1][1],
        battery_v1_mwh=battery,
        joint_v0=split[View.V0][2],
        joint_v1=split[View.V1][2],
        bounded=score.bounded,
    )


def stretches(rows: Sequence[HalfHourRow]) -> tuple[Stretch, ...]:
    """Back-to-back runs of scored half-hours, in time order.

    Example: 16:30, 17:00, 17:30, 18:00, 19:00 and 19:30 on one day give two
    stretches: 16:30-18:00 (4) and 19:00-19:30 (2).
    """
    starts = sorted(r.start for r in rows)
    found: list[list[datetime]] = []
    for t in starts:
        if found and t - found[-1][-1] == HALF_HOUR:
            found[-1].append(t)
        else:
            found.append([t])
    return tuple(Stretch(run[0].date(), run[0], run[-1], len(run)) for run in found)


def _f(mwh: float) -> str:
    return f"{mwh:.1f}"


def _day_table(rows: Sequence[DayRow]) -> list[dict[str, object]]:
    return [
        {
            "day": r.day.isoformat(),
            "near_limit": r.near_limit,
            "scored": r.scored,
            "r_below_minimum": r.r_below_minimum,
            "incomplete": r.incomplete,
            "one_pivotal_v0": r.one_pivotal_v0,
            f"joint{JOINT_K}_v0": r.joint_v0,
            f"joint{JOINT_K}_v1": r.joint_v1,
            "cost_above_zero": ""
            if r.cost_above_zero is None
            else int(r.cost_above_zero),
        }
        for r in rows
    ]


def _half_hour_table(
    rows: Sequence[HalfHourRow], internal: bool
) -> list[dict[str, object]]:
    out = []
    for r in rows:
        row: dict[str, object] = {
            "start_utc": r.start.isoformat(),
            "r_mwh": _f(r.r_mwh),
        }
        if internal:
            row[f"top{JOINT_K}_v0_mwh"] = _f(r.top_k_v0_mwh)
        row |= {
            "others_v0_mwh": _f(r.others_v0_mwh),
            "others_v1_mwh": _f(r.others_v1_mwh),
            "battery_v1_mwh": _f(r.battery_v1_mwh),
            f"joint{JOINT_K}_v0": int(r.joint_v0),
            f"joint{JOINT_K}_v1": int(r.joint_v1),
            "bounded": int(r.bounded),
        }
        out.append(row)
    return out


def _stretch_table(rows: Sequence[Stretch]) -> list[dict[str, object]]:
    return [
        {
            "day": s.day.isoformat(),
            "first_utc": s.first.isoformat(),
            "last_utc": s.last.isoformat(),
            "half_hours": s.half_hours,
        }
        for s in rows
    ]


def _main_spec(definitions: Definitions, group: str) -> RunSpec:
    (spec,) = [
        s for s in run_specs(group, definitions) if s.is_main and s.bracket_inside
    ]
    return spec


def describe_window(
    repo_root: Path, raw: Path, out_dir: Path, name: str, policy: AccessPolicy
) -> dict[str, object]:
    """Describe the primary group's main run over one plan window.

    Refuses what the scoring run refuses: a window the access policy refuses,
    the method window, and saved files that differ from their meta records.
    """
    config = repo_root / CONFIG
    window = plan_window(config, repo_root, name)
    if name == "method_development":
        raise DescribeError("the method window is never scored (PLAN v2.1.24)")
    reason = policy.refusal(window.first, window.last)
    if reason is not None:
        raise AccessError(f"{name}: {reason}")
    _ = verify_inputs(raw)
    definitions = read_definitions(config)
    rules = read_disclosure(config)
    group = definitions.primary.code
    spec = _main_spec(definitions, group)
    settings = _settings(definitions, spec)
    k_index = settings.jointly_pivotal_k.index(JOINT_K)
    gate = timedelta(minutes=definitions.gate_closure_minutes_before_start)
    units = group_units(repo_root, raw, group, window)
    rows = forecast_rows(raw, group)
    count = forecast_count(
        group, rows, window.first, window.last, definitions.min_flow_to_limit_ratio
    )
    records = build_records(raw, units.every_unit(), count.near_limit, gate)
    all_units = (*units.by_set[UnitSet.MAIN], *units.interconnectors)
    scored = Window(group, window.first, window.last, rows, all_units, records)
    run = ScoreRun(spec.grouping, spec.bracket_inside)
    result = score_window(
        scored, run, settings, definitions.min_flow_to_limit_ratio, gate
    )
    portfolios, _ = build_portfolios(all_units, spec.grouping, spec.bracket_inside)
    on_side = sorted(
        (u for u in all_units if spec.bracket_inside or not u.bracketed),
        key=lambda u: u.bm_unit,
    )
    half_hours = tuple(
        half_hour_row(
            s,
            _period(s.start, on_side, records.get(s.start, {}), gate),
            portfolios,
            settings,
            k_index,
        )
        for s in result.scores
        if s.status is Status.SCORED
    )
    check = read_cross_check(config)
    costs = None if check is None else read_cost_days(raw, check.group, window)
    days = day_rows(result.scores, result.days, costs, k_index)
    gas = sum(p.gas for p in portfolios)
    joint_ok = gas >= JOINT_K + rules.joint_extra_gas_portfolios
    if not joint_ok:
        raise DescribeError(
            f"{group}: {gas} gas portfolios, too few to publish {JOINT_K} jointly"
        )
    target = out_dir / OUT_SUBDIR
    _write_tsv(target / "days_public.tsv", _day_table(days))
    _write_tsv(target / "half_hours_public.tsv", _half_hour_table(half_hours, False))
    _write_tsv(target / "half_hours_internal.tsv", _half_hour_table(half_hours, True))
    _write_tsv(target / "stretches_public.tsv", _stretch_table(stretches(half_hours)))
    return {
        "group": group,
        "run": spec.label,
        "near_limit": sum(d.near_limit for d in days),
        "scored": len(half_hours),
        "days_with_scored": sum(d.scored > 0 for d in days),
        f"joint{JOINT_K}_v0": sum(d.joint_v0 for d in days),
        f"joint{JOINT_K}_v1": sum(d.joint_v1 for d in days),
        "gas_portfolios": gas,
    }


def main(
    argv: Sequence[str] | None = None,
    repo_root: Path = Path("."),
    out: TextIO = sys.stdout,
    policy: AccessPolicy | None = None,
    check_code: Callable[[Path], None] = require_committed,
) -> int:
    """Describe one plan window and print where the tables went."""
    parser = argparse.ArgumentParser(prog="python -m cmpd.describe")
    parser.add_argument("--window", required=True)
    parser.add_argument("--raw", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    check_code(repo_root)
    raw = repo_root / (args.raw or RAW_ROOT / args.window)
    out_dir = repo_root / (args.out or SCORING_DIR / args.window)
    if policy is None:
        policy = read_policy(repo_root / CONFIG, repo_root)
    summary = describe_window(repo_root, raw, out_dir, args.window, policy)
    for key in sorted(summary):
        print(f"{key}\t{summary[key]}", file=out)
    print(f"tables\t{out_dir / OUT_SUBDIR}", file=out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
