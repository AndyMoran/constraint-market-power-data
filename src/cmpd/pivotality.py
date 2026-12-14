"""Pivotality: the residual supply index and the shares built from it (PLAN §5.5).

For gas portfolio g in a half-hour and view,

    RSI = (sum of every other portfolio's offered energy) / R

and g is pivotal when RSI < 1 and g itself offers some energy. The code
tests `others < pivotal_below x R`, which is the same rule without dividing.

Each near-limit half-hour is scored once per view. It is excluded, with its
reason, when any record is incomplete or R is below the minimum; under each
view it is a shortfall period when all offered energy together falls short
of R. The common base is every scored half-hour that is not a shortfall
under V0. Shares are kept as per-day numerators and denominators, so the
bootstrap (`cmpd.bootstrap`) can redraw days.

Method choices this module makes that §5.5 does not spell out, each in the
decision log when Gate 1 is recorded:

- The k gas portfolios "offering the most energy" are chosen per view and
  per half-hour, ties broken by portfolio code. They are jointly pivotal when
  all other offered energy falls short of R and each of the k offers some.
- A unit outside every portfolio (no lead party, or Enfield in its outside
  run) adds nothing to any portfolio's offered energy.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from fractions import Fraction
from itertools import pairwise

from cmpd.event_audit import settlement_of
from cmpd.offered import (
    Bounded,
    Incomplete,
    Sensitivity,
    UnitPeriod,
    View,
    energy_high_mwh,
    offered_energy_mwh,
)
from cmpd.portfolios import Portfolio
from cmpd.quantities import MWh
from cmpd.relief import ReliefPeriod

VIEWS = (View.V0, View.V1, View.V2)


class PivotalityError(Exception):
    """An input to scoring breaks a contract the code relies on."""


class Status(Enum):
    """What happened to a near-limit half-hour (PIPELINE_RULES §3)."""

    SCORED = "scored"
    INCOMPLETE = "incomplete"
    LOW_R = "r_below_minimum"


@dataclass(frozen=True)
class PeriodInputs:
    """Everything one near-limit half-hour is scored from."""

    start: datetime
    relief: ReliefPeriod | Incomplete
    units: tuple[UnitPeriod | Incomplete | Bounded, ...]


@dataclass(frozen=True)
class Settings:
    """One run's rules: the config's numbers and the run's sensitivity."""

    min_r_mwh: Fraction
    pivotal_below: Fraction
    jointly_pivotal_k: tuple[int, ...]
    v1_declaration_cut: Fraction
    sensitivity: Sensitivity = Sensitivity.MAIN
    r_scale: Fraction = Fraction(1)


@dataclass(frozen=True)
class ViewScore:
    """One half-hour under one view."""

    shortfall: bool
    pivotal_gas: bool
    pivotal_peaker: bool
    jointly_pivotal: tuple[bool, ...]  # one per k in Settings.jointly_pivotal_k


@dataclass(frozen=True)
class PeriodScore:
    """One near-limit half-hour, scored under every view or excluded."""

    start: datetime
    day: date
    status: Status
    reason: str
    opposing: bool
    views: tuple[ViewScore, ...]  # in VIEWS order; empty unless scored
    bounded: bool = False  # had a MEL hole (D2) or MDO gap (D3) the bounds settled
    bounded_reasons: tuple[str, ...] = ()  # each bounded unit's reason

    def view(self, view: View) -> ViewScore:
        """This half-hour's score under one view."""
        return self.views[VIEWS.index(view)]


def portfolio_q(
    units: Iterable[UnitPeriod],
    portfolios: Sequence[Portfolio],
    view: View,
    settings: Settings,
) -> dict[str, MWh]:
    """PLAN §5.4-5.5: each portfolio's offered energy Q in one half-hour."""
    owner = {u: p.code for p in portfolios for u in p.units}
    q = dict.fromkeys((p.code for p in portfolios), 0.0)
    for unit in units:
        code = owner.get(unit.bm_unit)
        if code is not None:
            q[code] += offered_energy_mwh(
                unit, view, settings.sensitivity, settings.v1_declaration_cut
            )
    return {code: MWh(v) for code, v in q.items()}


def _pivotal(q: Mapping[str, float], r_mwh: float, code: str, below: float) -> bool:
    """RSI < pivotal_below and the portfolio's own Q above zero."""
    others = sum(v for c, v in q.items() if c != code)
    return q[code] > 0 and others < below * r_mwh


def _jointly(
    q: Mapping[str, float], r_mwh: float, gas: Sequence[str], k: int, below: float
) -> bool:
    """The k gas portfolios offering most are pivotal together (PJM style)."""
    if len(gas) < k:
        return False
    top = sorted(gas, key=lambda c: (-q[c], c))[:k]
    if any(q[c] <= 0 for c in top):
        return False
    others = sum(v for c, v in q.items() if c not in top)
    return others < below * r_mwh


def score_view(
    q: Mapping[str, MWh],
    r_mwh: MWh,
    portfolios: Sequence[Portfolio],
    settings: Settings,
) -> ViewScore:
    """PLAN §5.5: shortfall, single, peaker and joint pivotality in one view."""
    below = float(settings.pivotal_below)
    gas = [p.code for p in portfolios if p.gas]
    peakers = {p.code for p in portfolios if p.peaker}
    shortfall = sum(q.values()) < r_mwh
    if shortfall:
        return ViewScore(True, False, False, (False,) * len(settings.jointly_pivotal_k))
    pivotal = {c for c in gas if _pivotal(q, r_mwh, c, below)}
    return ViewScore(
        shortfall=False,
        pivotal_gas=bool(pivotal),
        pivotal_peaker=bool(pivotal & peakers),
        jointly_pivotal=tuple(
            _jointly(q, r_mwh, gas, k, below) for k in settings.jointly_pivotal_k
        ),
    )


def _breakpoints(
    q0: Mapping[str, float],
    code: str,
    gas: Sequence[str],
    r_mwh: float,
    ks: Sequence[int],
    below: float,
) -> set[float]:
    """Deviation D2: every y at which a view's score can change as portfolio
    `code`'s offered energy rises from q0[code] to q0[code] + y.

    `score_view` compares sums of portfolios' Q with R and ranks portfolios
    by Q. Each comparison involving `code` is linear in y, so it can change
    only where it is an equality: these are those points.
    """
    a0 = q0[code]
    total = sum(q0.values())
    others = sorted((v for c, v in q0.items() if c != code), reverse=True)
    points = {r_mwh - total, -a0}
    points.update(below * r_mwh - (total - v) for c, v in q0.items() if c != code)
    points.update(v - a0 for v in others)
    rivals = sorted((q0[c] for c in gas if c != code), reverse=True)
    for k in ks:
        points.add(below * r_mwh - total + sum(rivals[:k]))
    return points


def _determined_view(
    q0: Mapping[str, MWh],
    code: str,
    high: float,
    r_mwh: MWh,
    portfolios: Sequence[Portfolio],
    settings: Settings,
) -> ViewScore | None:
    """Deviation D2: a view's score if it is the same for every energy from
    zero to `high` added to portfolio `code`, else None.

    The score is constant between consecutive breakpoints, so it is tested at
    zero, at `high`, at every breakpoint between, and between each pair.
    """
    below = float(settings.pivotal_below)
    gas = [p.code for p in portfolios if p.gas]
    inner = sorted(
        y
        for y in _breakpoints(q0, code, gas, r_mwh, settings.jointly_pivotal_k, below)
        if 0 < y < high
    )
    top = high if math.isfinite(high) else (inner[-1] if inner else 0.0) + 1.0
    points = sorted({0.0, *inner, top})
    tests = [*points, *((a + b) / 2 for a, b in pairwise(points))]
    found = set()
    for y in tests:
        q = {c: MWh(v + y) if c == code else v for c, v in q0.items()}
        found.add(score_view(q, r_mwh, portfolios, settings))
    return found.pop() if len(found) == 1 else None


def _bounded_views(
    units: Sequence[UnitPeriod],
    bounded: Sequence[Bounded],
    portfolios: Sequence[Portfolio],
    r_mwh: MWh,
    settings: Settings,
) -> tuple[ViewScore, ...] | str:
    """Deviation D2: every view's score with MEL holes bounded, or why not.

    Bounded units outside every portfolio add nothing to any Q. Those in more
    than one portfolio would need more than one unknown: not scored.
    """
    owner = {u: p.code for p in portfolios for u in p.units}
    owned = [b for b in bounded if b.bm_unit in owner]
    codes = {owner[b.bm_unit] for b in owned}
    hole = "MEL hole" if all(b.reason.startswith("MEL ") for b in bounded) else "gap"
    if len(codes) > 1:
        return f"{hole}s in more than one portfolio"
    views = []
    for v in VIEWS:
        q0 = portfolio_q(units, portfolios, v, settings)
        if not codes:
            views.append(score_view(q0, r_mwh, portfolios, settings))
            continue
        high = sum(
            energy_high_mwh(b, v, settings.sensitivity, settings.v1_declaration_cut)
            for b in owned
        )
        (code,) = codes
        found = _determined_view(q0, code, high, r_mwh, portfolios, settings)
        if found is None:
            return f"{hole}; {v.value} differs within its bounds"
        views.append(found)
    return tuple(views)


def score_period(
    period: PeriodInputs, portfolios: Sequence[Portfolio], settings: Settings
) -> PeriodScore:
    """PLAN §5.5: score one near-limit half-hour, or say why it is excluded.

    A unit with a hole in its MEL is bounded, and the half-hour is scored
    only if every view's score is the same across the bounds (deviation D2).
    """
    day = settlement_of(period.start)[0]
    incomplete = [
        x for x in (period.relief, *period.units) if isinstance(x, Incomplete)
    ]
    if incomplete:
        first = min(incomplete, key=lambda x: x.bm_unit)
        reason = f"{first.bm_unit}: {first.reason}"
        return PeriodScore(period.start, day, Status.INCOMPLETE, reason, False, ())
    relief = period.relief
    if not isinstance(relief, ReliefPeriod) or relief.start != period.start:
        raise PivotalityError(f"R does not belong to {period.start}")
    if relief.r_mwh < 0:
        raise PivotalityError(f"R below zero at {period.start}")
    r_mwh = MWh(relief.r_mwh * float(settings.r_scale))
    units = [u for u in period.units if isinstance(u, UnitPeriod)]
    bounded = sorted(
        (u for u in period.units if isinstance(u, Bounded)), key=lambda b: b.bm_unit
    )
    if r_mwh < settings.min_r_mwh:
        # R needs no MEL, so a MEL hole cannot change this exclusion (D2). It
        # is still marked, because the rule as frozen counted it incomplete.
        return PeriodScore(
            period.start,
            day,
            Status.LOW_R,
            "R below minimum",
            relief.opposing,
            (),
            bool(bounded),
            tuple(b.reason for b in bounded),
        )
    if bounded:
        views_or_reason = _bounded_views(units, bounded, portfolios, r_mwh, settings)
        if isinstance(views_or_reason, str):
            hole = bounded[0]
            reason = f"{hole.bm_unit}: {hole.reason}; {views_or_reason}"
            return PeriodScore(period.start, day, Status.INCOMPLETE, reason, False, ())
        holes = ", ".join(f"{b.bm_unit}: {b.reason}" for b in bounded)
        return PeriodScore(
            period.start,
            day,
            Status.SCORED,
            f"bounded ({holes})",
            relief.opposing,
            views_or_reason,
            True,
            tuple(b.reason for b in bounded),
        )
    views = tuple(
        score_view(
            portfolio_q(units, portfolios, v, settings), r_mwh, portfolios, settings
        )
        for v in VIEWS
    )
    return PeriodScore(period.start, day, Status.SCORED, "", relief.opposing, views)


@dataclass(frozen=True)
class Share:
    """A share kept as per-day counts, so days can be redrawn (§5.5)."""

    numerator: Mapping[date, int]
    denominator: Mapping[date, int]

    @property
    def value(self) -> Fraction | None:
        """The pooled share, or None for an empty denominator."""
        den = sum(self.denominator.values())
        return None if den == 0 else Fraction(sum(self.numerator.values()), den)


Test = Callable[[PeriodScore], bool]


def _share(scores: Sequence[PeriodScore], in_base: Test, counts: Test) -> Share:
    num: Counter[date] = Counter()
    den: Counter[date] = Counter()
    for s in scores:
        if in_base(s):
            den[s.day] += 1
            num[s.day] += int(counts(s))
    return Share(dict(sorted(num.items())), dict(sorted(den.items())))


def _scored(s: PeriodScore) -> bool:
    return s.status is Status.SCORED


def _in_base(s: PeriodScore) -> bool:
    """The common base: scored and not a shortfall under V0 (§5.5)."""
    return _scored(s) and not s.view(View.V0).shortfall


def _gas(i: int) -> Test:
    return lambda s: s.views[i].pivotal_gas


def _peaker(i: int) -> Test:
    return lambda s: s.views[i].pivotal_peaker


def _own_base(i: int) -> Test:
    return lambda s: _scored(s) and not s.views[i].shortfall


def _joint(i: int, j: int) -> Test:
    return lambda s: s.views[i].jointly_pivotal[j]


def metrics(scores: Sequence[PeriodScore], ks: Sequence[int]) -> dict[str, Share]:
    """PLAN §5.5: every share, by name, as per-day counts.

    `primary Vn` and `peaker Vn` are over the common base; `own_base Vn` is
    over that view's own non-shortfall periods; `secondary` is pivotal under
    V0 and not V1; `jointK Vn` is K portfolios jointly pivotal; `opposing` is
    the share of near-limit half-hours with R computed that hold an opposing
    action (§5.2).
    """
    for s in scores:
        if _in_base(s) and any(v.shortfall for v in s.views):
            raise PivotalityError(f"{s.start}: shortfall in V1 or V2 but not V0")
    out: dict[str, Share] = {}
    for i, v in enumerate(VIEWS):
        name = v.value
        out[f"primary {name}"] = _share(scores, _in_base, _gas(i))
        out[f"own_base {name}"] = _share(scores, _own_base(i), _gas(i))
        out[f"peaker {name}"] = _share(scores, _in_base, _peaker(i))
        for j, k in enumerate(ks):
            out[f"joint{k} {name}"] = _share(scores, _in_base, _joint(i, j))
    out["secondary"] = _share(
        scores,
        _in_base,
        lambda s: s.views[0].pivotal_gas and not s.views[1].pivotal_gas,
    )
    out["peaker secondary"] = _share(
        scores,
        _in_base,
        lambda s: s.views[0].pivotal_peaker and not s.views[1].pivotal_peaker,
    )
    out["opposing"] = _share(
        scores, lambda s: s.status is not Status.INCOMPLETE, lambda s: s.opposing
    )
    return dict(sorted(out.items()))


@dataclass(frozen=True)
class CountTable:
    """PLAN §5.5: near-limit half-hours by what happened to them."""

    near_limit: int
    incomplete: int
    r_below_minimum: int
    shortfall: Mapping[str, int]  # by view
    common_base: int
    bounded: int = 0  # settled by bounds (deviations D2, D3), inside the counts above


def count_table(scores: Sequence[PeriodScore]) -> CountTable:
    """Count every near-limit half-hour once, by status and by view."""
    return CountTable(
        near_limit=len(scores),
        incomplete=sum(s.status is Status.INCOMPLETE for s in scores),
        r_below_minimum=sum(s.status is Status.LOW_R for s in scores),
        shortfall={
            v.value: sum(_scored(s) and s.view(v).shortfall for s in scores)
            for v in VIEWS
        },
        common_base=sum(_in_base(s) for s in scores),
        bounded=sum(s.bounded for s in scores),
    )
