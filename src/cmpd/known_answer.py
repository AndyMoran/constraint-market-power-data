"""Gate 1: the known-answer tests (PLAN §7, §8 item 5).

Each synthetic group of `cmpd.synthetic` runs `known_answer.runs` times.
Run *i* draws from child stream *i* of `known_answer.seed`. Every run is
scored by the pipeline and compared with the answer planted in it. A band
of ±2 points (`known_answer.pass_band`) applies where §7 gives one;
everything else must match exactly. Gate 1 passes only if every check of
every run passes.

    python -m cmpd.known_answer            # every group, every run
    python -m cmpd.known_answer --runs 5   # a quick look

The report gives, for each group and check, the number of runs passed and
the largest miss. It names no real unit: every unit is synthetic.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from fractions import Fraction
from pathlib import Path
from typing import TextIO

import numpy as np

from cmpd.bootstrap import child_generator
from cmpd.definitions import (
    Definitions,
    EventAuditRules,
    KnownAnswer,
    read_definitions,
    read_event_audit,
    read_known_answer,
)
from cmpd.event_audit import (
    Acceptance,
    MelNotice,
    OfferPair,
    Result,
    RunSpec,
    Segment,
    UnitData,
    build_events,
    settlement_of,
)
from cmpd.offered import Sensitivity
from cmpd.pivotality import Settings, Status
from cmpd.portfolios import Grouping
from cmpd.pull import AuditUnit, UnitRole
from cmpd.score import Run, WindowResult, score_window
from cmpd.synthetic import (
    IDLE_STORE,
    OWNER_BATTERY,
    OWNER_GAS,
    Planted,
    g1_thermal,
    g2_batteries_cover,
    g3_mdo_overstated,
    g4_r_wrong,
    g5_parent,
    g6_no_relief,
    g7_mdo_no_offer,
    g8_many,
    g9_gas_offers_nothing,
    g10_joint,
    g11_own_battery,
)

CONFIG = Path("config/preregistration.yaml")
DEFAULT_RUN = Run()


@dataclass(frozen=True)
class Check:
    """One comparison of the pipeline with a planted answer."""

    group: str
    run: int
    name: str
    expected: Fraction
    got: Fraction | None
    band: Fraction | None  # None: must match exactly

    @property
    def passed(self) -> bool:
        """True if the pipeline recovered the planted answer."""
        if self.got is None:
            return False
        if self.band is None:
            return self.got == self.expected
        return abs(self.got - self.expected) <= self.band

    @property
    def miss(self) -> Fraction | None:
        """How far the pipeline is from the planted answer."""
        return None if self.got is None else abs(self.got - self.expected)


@dataclass(frozen=True)
class Context:
    """The config's rules, read once and passed in."""

    definitions: Definitions
    known: KnownAnswer
    audit: EventAuditRules

    def settings(
        self,
        sensitivity: Sensitivity = Sensitivity.MAIN,
        r_scale: Fraction = Fraction(1),
    ) -> Settings:
        """A run's settings from the config's definitions."""
        d = self.definitions
        return Settings(
            d.min_r_mwh,
            d.pivotal_below,
            d.jointly_pivotal_k,
            d.v1_declaration_cut,
            sensitivity,
            r_scale,
        )

    def score(
        self,
        planted: Planted,
        run: Run = DEFAULT_RUN,
        sensitivity: Sensitivity = Sensitivity.MAIN,
        r_scale: Fraction = Fraction(1),
    ) -> WindowResult:
        """Score a synthetic window as the pipeline scores a real one."""
        return score_window(
            planted.window,
            run,
            self.settings(sensitivity, r_scale),
            self.definitions.min_flow_to_limit_ratio,
            timedelta(minutes=self.definitions.gate_closure_minutes_before_start),
        )


class Recorder:
    """Collects one run's checks."""

    def __init__(self, group: str, run: int, band: Fraction) -> None:
        self.group, self.run, self.band = group, run, band
        self.checks: list[Check] = []

    def exact(
        self, name: str, expected: int | Fraction, got: int | Fraction | None
    ) -> None:
        """A check that must match exactly."""
        value = None if got is None else Fraction(got)
        self.checks.append(
            Check(self.group, self.run, name, Fraction(expected), value, None)
        )

    def banded(self, name: str, expected: Fraction, got: Fraction | None) -> None:
        """A check within §7's band."""
        self.checks.append(Check(self.group, self.run, name, expected, got, self.band))


def _common(rec: Recorder, planted: Planted, result: WindowResult) -> None:
    """Every group: forecast exclusions and near-limit half-hours, exactly."""
    rec.exact("forecast missing", planted.missing, result.forecast.missing)
    rec.exact("forecast duplicated", planted.duplicated, result.forecast.duplicated)
    rec.exact("near-limit half-hours", len(planted.labels), result.table.near_limit)
    rec.exact("incomplete", 0, result.table.incomplete)


def _value(result: WindowResult, name: str) -> Fraction | None:
    return result.shares[name].value


def check_g1(rec: Recorder, planted: Planted, ctx: Context) -> None:
    """Pivotal share recovered within the band, in every view."""
    result = ctx.score(planted)
    _common(rec, planted, result)
    rec.exact("common base", len(planted.labels), result.table.common_base)
    for view in ("V0", "V1", "V2"):
        rec.banded(
            f"primary {view}",
            planted.share("pivotal"),
            _value(result, f"primary {view}"),
        )


def check_g2(rec: Recorder, planted: Planted, ctx: Context) -> None:
    """Pivotal under V0, not V1: the secondary metric within the band."""
    result = ctx.score(planted)
    _common(rec, planted, result)
    rec.banded("secondary", planted.share("secondary"), _value(result, "secondary"))
    rec.banded("primary V0", planted.share("pivotal_v0"), _value(result, "primary V0"))


def check_g3(rec: Recorder, planted: Planted, ctx: Context) -> None:
    """V1 understates pivotality by the planted bias; the 25% cut recovers it."""
    main = ctx.score(planted)
    cut = ctx.score(planted, sensitivity=Sensitivity.DECLARATION_CUT)
    _common(rec, planted, main)
    v1, v1_cut = _value(main, "primary V1"), _value(cut, "primary V1")
    rec.banded("V1 on declarations", planted.share("v1_pivotal"), v1)
    rec.banded(
        "V1 with the 25% cut (true energy)", planted.share("true_pivotal"), v1_cut
    )
    bias = None if v1 is None or v1_cut is None else v1_cut - v1
    rec.banded("bias", planted.share("bias"), bias)


def check_g4(rec: Recorder, planted: Planted, ctx: Context) -> None:
    """R x 0.8 and x 1.2: each share and its shift from R within the band."""
    main = ctx.score(planted)
    _common(rec, planted, main)
    base = _value(main, "primary V0")
    rec.banded("R x 1", planted.share("s1"), base)
    for scale in ctx.definitions.r_scale_sensitivities:
        scaled = _value(ctx.score(planted, r_scale=scale), "primary V0")
        label = f"s{float(scale):g}"
        rec.banded(f"R x {float(scale):g}", planted.share(label), scaled)
        shift = None if scaled is None or base is None else scaled - base
        rec.banded(
            f"shift at R x {float(scale):g}",
            planted.share(label) - planted.share("s1"),
            shift,
        )


def check_g5(rec: Recorder, planted: Planted, ctx: Context) -> None:
    """Parent grouping recovers the parent; lead party shows the bias."""
    lead = ctx.score(planted, Run(Grouping.LEAD_PARTY))
    parent = ctx.score(planted, Run(Grouping.PARENT))
    _common(rec, planted, lead)
    by_lead, by_parent = _value(lead, "primary V0"), _value(parent, "primary V0")
    rec.banded("parent grouping", planted.share("parent_pivotal"), by_parent)
    rec.banded("lead-party grouping", planted.share("lead_pivotal"), by_lead)
    bias = None if by_lead is None or by_parent is None else by_parent - by_lead
    rec.banded("lead-party bias", planted.share("bias"), bias)


def check_g6(rec: Recorder, planted: Planted, ctx: Context) -> None:
    """Every half-hour with no relief excluded; the share reported exactly."""
    result = ctx.score(planted)
    _common(rec, planted, result)
    rec.exact(
        "R below minimum", planted.count("no_relief"), result.table.r_below_minimum
    )
    rec.exact(
        "share with R below minimum",
        planted.share("no_relief"),
        Fraction(result.table.r_below_minimum, result.table.near_limit),
    )
    rest = len(planted.labels) - planted.count("no_relief")
    expected = Fraction(planted.count("pivotal"), rest)
    rec.banded("primary V0 on the rest", expected, _value(result, "primary V0"))


def check_g7(rec: Recorder, planted: Planted, ctx: Context) -> None:
    """A battery with a large MDO and no offer adds nothing in any view."""
    result = ctx.score(planted)
    _common(rec, planted, result)
    v0 = _value(result, "primary V0")
    rec.banded("primary V0", planted.share("pivotal"), v0)
    for view in ("V1", "V2"):
        rec.exact(
            f"primary {view} equals V0",
            v0 or Fraction(-1),
            _value(result, f"primary {view}"),
        )
    idle = [p for p in result.portfolios if IDLE_STORE in p.units]
    rec.exact("idle battery in a portfolio", 1, len(idle))


def check_g8(rec: Recorder, planted: Planted, ctx: Context) -> None:
    """No portfolio pivotal by construction: exactly 0 in every view."""
    result = ctx.score(planted)
    _common(rec, planted, result)
    rec.exact("portfolios", 15, len(result.portfolios))
    for view in ("V0", "V1", "V2"):
        rec.exact(f"primary {view}", 0, _value(result, f"primary {view}"))


def check_g9(rec: Recorder, planted: Planted, ctx: Context) -> None:
    """A gas portfolio offering nothing while others fall short: a shortfall,
    not pivotal, classified exactly."""
    result = ctx.score(planted)
    _common(rec, planted, result)
    short = {t for t, ls in planted.labels.items() if "shortfall" in ls}
    for view in ("V0", "V1", "V2"):
        rec.exact(f"shortfall {view}", len(short), result.table.shortfall[view])
    exact_hits = sum(
        1
        for s in result.scores
        if s.start in short
        and s.status is Status.SCORED
        and all(v.shortfall and not v.pivotal_gas for v in s.views)
    )
    rec.exact("planted shortfalls classified", len(short), exact_hits)
    rec.exact("common base", len(planted.labels) - len(short), result.table.common_base)


def check_g10(rec: Recorder, planted: Planted, ctx: Context) -> None:
    """None pivotal alone (exactly 0); two together within the band."""
    result = ctx.score(planted)
    _common(rec, planted, result)
    rec.exact("primary V0", 0, _value(result, "primary V0"))
    rec.banded(
        "jointly pivotal, two", planted.share("joint2"), _value(result, "joint2 V0")
    )


def check_g11(rec: Recorder, planted: Planted, ctx: Context) -> None:
    """A portfolio's own battery counts for it, not its rivals."""
    result = ctx.score(planted)
    _common(rec, planted, result)
    owner = [p for p in result.portfolios if OWNER_GAS in p.units]
    together = len(owner) == 1 and OWNER_BATTERY in owner[0].units
    rec.exact("owner's battery in its portfolio", 1, int(together))
    for view in ("V0", "V1", "V2"):
        rec.banded(
            f"primary {view}",
            planted.share("pivotal"),
            _value(result, f"primary {view}"),
        )


# --- Group 12: the event audit's planted events (§5.7) ----------------------------

T12 = datetime(2035, 1, 15, 17, 0, tzinfo=UTC)
END12 = T12 + timedelta(minutes=30)
AUDIT_SPEC = RunSpec(
    "primary", frozenset({UnitRole.GAS}), frozenset({UnitRole.BATTERY}), True
)


def _flat(level: float, hours_before: float = 26.0) -> Segment:
    start = T12 - timedelta(hours=hours_before)
    return Segment(start, END12 + timedelta(hours=2), level, level)


def _gas_unit(
    pn: float, accepted: float, starts: datetime, issued: datetime, mnzt: float | None
) -> UnitData:
    unit = UnitData(AuditUnit("T_GAS-1", UnitRole.GAS, "inside"))
    unit.pn = [_flat(pn)]
    unit.acceptances = (
        Acceptance(7, issued, True, (Segment(starts, END12, accepted, accepted),)),
    )
    unit.mnzt = [] if mnzt is None else [(T12 - timedelta(days=1), mnzt)]
    return unit


def _battery_unit(
    name: str, price: float, offer: float, mel: float, pn: float
) -> UnitData:
    unit = UnitData(AuditUnit(name, UnitRole.BATTERY, "inside"))
    unit.pn = [_flat(pn)]
    unit.mel = [MelNotice(_flat(mel), T12 - timedelta(days=1), 1)]
    unit.bod = {
        settlement_of(T12): [
            OfferPair(1, offer, price, price - 5),
            OfferPair(-1, -offer, price - 10, price - 20),
        ]
    }
    return unit


def check_g12(rec: Recorder, rng: np.random.Generator, ctx: Context) -> None:
    """Planted explanations: each event's E1-E4 results recovered exactly.

    The gas unit runs at PN + `step` MW, so its energy in t is step x 0.5 h,
    called 20 minutes before t (after the batteries' gate closure). Margins
    are at least 5 MWh and £5/MWh, far above the tolerances.
    """
    step = float(rng.uniform(40, 120))  # MW above PN
    gas_price = float(rng.uniform(80, 150))
    cheap, dear = (
        gas_price - float(rng.uniform(5, 40)),
        gas_price + float(rng.uniform(5, 40)),
    )
    big = step + float(rng.uniform(10, 60))  # MW: headroom above the gas energy
    small = step - float(rng.uniform(10, 30))
    called = T12 - timedelta(minutes=20)

    def run(
        name: str, battery_list: list[UnitData], gas_unit: UnitData | None = None
    ) -> None:
        gas_unit = gas_unit or _gas_unit(100.0, 100.0 + step, T12, called, None)
        events, _ = build_events(
            AUDIT_SPEC,
            [T12],
            {u.unit.bm_unit: u for u in [gas_unit, *battery_list]},
            {
                settlement_of(T12): [
                    {
                        "bmUnit": "T_GAS-1",
                        "acceptanceNumber": 7,
                        "bidOfferPairId": 1,
                        "offerPrice": gas_price,
                    }
                ]
            },
            float(ctx.audit.energy_tolerance_mwh),
            float(ctx.audit.price_tolerance_gbp_per_mwh),
            timedelta(minutes=ctx.definitions.gate_closure_minutes_before_start),
        )
        rec.exact(f"{name}: one event", 1, len(events))
        if len(events) != 1:
            return
        event = events[0]
        planted = planted_results[name]
        for test, result in planted.items():
            got = (
                event.headline_result()
                if test == "headline"
                else event.any_result(test)
            )
            rec.exact(f"{name}: {test} {result.value}", 1, int(got is result))

    R, N = Result.RULED_OUT, Result.NOT_RULED_OUT
    planted_results = {
        "cheaper battery": {"E1": R, "E3": R, "E4": R, "headline": R},
        "dearer battery": {"E1": N, "headline": N},
        "gas inside its MNZT": {"E2": N, "headline": N},
        "too little headroom": {"E3": N, "headline": N},
        "too little declared energy": {"E3": R, "E4": N, "headline": N},
        "two batteries, one rule each": {"E1": R, "E3": R, "headline": N},
    }
    run("cheaper battery", [_battery_unit("E_B-1", cheap, big, big, 0.0)])
    run("dearer battery", [_battery_unit("E_B-1", dear, big, big, 0.0)])
    mnzt_gas = _gas_unit(
        0.0, step, T12 - timedelta(minutes=20), T12 - timedelta(minutes=30), 120.0
    )
    run("gas inside its MNZT", [_battery_unit("E_B-1", cheap, big, big, 0.0)], mnzt_gas)
    run("too little headroom", [_battery_unit("E_B-1", cheap, small, small, 0.0)])
    # Charging at PN -40: headroom covers the gas energy, MEL x 0.5 h does not.
    mel = step - 30.0
    run(
        "too little declared energy",
        [_battery_unit("E_B-1", cheap, step + 10, mel, -40.0)],
    )
    run(
        "two batteries, one rule each",
        [
            _battery_unit("E_B-1", cheap, small, small, 0.0),
            _battery_unit("E_B-2", dear, big, big, 0.0),
        ],
    )


# --- Running -----------------------------------------------------------------------

Generator = Callable[[np.random.Generator], Planted]
Checker = Callable[[Recorder, Planted, Context], None]

GROUPS: tuple[tuple[str, str, Generator, Checker], ...] = (
    ("G1", "Thermal only, one dominant portfolio", g1_thermal, check_g1),
    ("G2", "Batteries cover the shortfall", g2_batteries_cover, check_g2),
    ("G3", "MDO 25% unsupported", g3_mdo_overstated, check_g3),
    ("G4", "R wrong by 20%", g4_r_wrong, check_g4),
    ("G5", "One parent, two lead parties", g5_parent, check_g5),
    ("G6", "No accepted relief", g6_no_relief, check_g6),
    ("G7", "Large MDO, no offer", g7_mdo_no_offer, check_g7),
    ("G8", "Many portfolios, like FLOWSTH", g8_many, check_g8),
    ("G9", "Gas offering nothing in a shortfall", g9_gas_offers_nothing, check_g9),
    ("G10", "Two jointly pivotal", g10_joint, check_g10),
    ("G11", "Owner's gas and battery", g11_own_battery, check_g11),
)
EVENT_GROUP = ("G12", "Event audit, planted explanations")
NAMES = (*(g[0] for g in GROUPS), EVENT_GROUP[0])


def run_group(name: str, run: int, ctx: Context) -> list[Check]:
    """One run of one group: child stream `run` of the known-answer seed."""
    rng = child_generator(ctx.known.seed, run)
    rec = Recorder(name, run, ctx.known.pass_band)
    if name == EVENT_GROUP[0]:
        check_g12(rec, rng, ctx)
        return rec.checks
    for group, _, generate, checker in GROUPS:
        if group == name:
            checker(rec, generate(rng), ctx)
            return rec.checks
    raise KeyError(name)


def load_context(config: Path) -> Context:
    """Read the config's definitions and known-answer settings."""
    return Context(
        read_definitions(config), read_known_answer(config), read_event_audit(config)
    )


def _run_task(task: tuple[str, int, str]) -> list[Check]:
    """One group's run in a worker process, which reads the config itself."""
    name, run, config = task
    return run_group(name, run, load_context(Path(config)))


def run_all(
    groups: Sequence[str], runs: int, config: Path, workers: int
) -> list[Check]:
    """Every run of every group, in group and run order.

    With more than one worker the runs are spread over processes. Each run
    has its own stream, so the checks do not depend on the number of workers.
    """
    tasks = [(g, i, str(config)) for g in groups for i in range(runs)]
    if workers <= 1:
        results = [_run_task(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(_run_task, tasks, chunksize=4))
    return [c for checks in results for c in checks]


def report(checks: Sequence[Check], out: TextIO) -> bool:
    """Write the Gate 1 table; True if every check passed."""
    keys = sorted(
        {(c.group, c.name) for c in checks}, key=lambda k: (NAMES.index(k[0]), k[1])
    )
    out.write("group\tcheck\truns passed\truns\tlargest miss\tband\n")
    for group, name in keys:
        mine = [c for c in checks if (c.group, c.name) == (group, name)]
        misses = [c.miss for c in mine if c.miss is not None]
        worst = f"{float(max(misses)):.4f}" if misses else "none"
        band = "exact" if mine[0].band is None else f"±{float(mine[0].band):.2f}"
        passed = sum(c.passed for c in mine)
        out.write(f"{group}\t{name}\t{passed}\t{len(mine)}\t{worst}\t{band}\n")
    ok = all(c.passed for c in checks)
    out.write(f"Gate 1: {'PASS' if ok else 'FAIL'}\n")
    return ok


def main(argv: Sequence[str] | None = None, out: TextIO = sys.stdout) -> int:
    """Run every group's known-answer runs and print the Gate 1 table."""
    parser = argparse.ArgumentParser(prog="python -m cmpd.known_answer")
    parser.add_argument("--runs", type=int, default=None, help="runs per group")
    parser.add_argument("--group", choices=NAMES, default=None)
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    args = parser.parse_args(argv)
    ctx = load_context(CONFIG)
    runs = ctx.known.runs if args.runs is None else args.runs
    groups = NAMES if args.group is None else (args.group,)
    checks = run_all(groups, runs, CONFIG, args.workers)
    return 0 if report(checks, out) else 1


if __name__ == "__main__":
    sys.exit(main())
