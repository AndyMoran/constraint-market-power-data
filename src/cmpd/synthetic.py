"""Synthetic constraint groups with known answers (PLAN §7, Gate 1).

Each group builds a synthetic winter, 6 November 2034 to 31 March 2035, on
the real calendar: 7,006 half-hours, the spring clock change included. It
writes forecast rows and, for every near-limit half-hour, each relief-side
unit's records as the pipeline reads them: BOD offer and bid pairs, PN and
MEL ramps, MDO notices, and BOALF acceptances. The pipeline (`cmpd.score`)
then scores them like real data.

Each half-hour is planted in a class whose answer is fixed by construction,
with margins of at least 3% of R, so the truth is the class label and is
never recomputed by the pipeline's arithmetic. A run's truth is its own
count of labels, so the band compares the pipeline with that run, not with
the nominal share the classes were drawn from (decided 4 December 2026).

Records are built so that each unit's offer headroom equals its planted
offered energy exactly: either the offer binds, with MEL above PN plus the
offer at every instant (PN may ramp), or MEL binds, with the offer above
MEL - PN. Noise that the rules must ignore is added: bid pairs, unflagged
acceptances outranked by flagged ones, MDO published after gate closure,
ramps wider than the half-hour, and three missing and two duplicated
forecast half-hours. The overstated-MDO group plants "25% of declared MDO is
unsupported": true energy is 0.75 x MDO (decided 4 December 2026).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from zoneinfo import ZoneInfo

import numpy as np

from cmpd.coverage import local_slots
from cmpd.offered import MdoNotice, OfferPair, Ramp, UnitKind
from cmpd.portfolios import UnitRecord
from cmpd.pull import TIME
from cmpd.quantities import MW, MWh
from cmpd.relief import Action
from cmpd.score import UnitRecords, Window

UK = ZoneInfo("Europe/London")
FIRST = date(2034, 11, 6)
LAST = date(2035, 3, 31)
HALF_HOUR = timedelta(minutes=30)
NEAR_SHARE = 0.05
N_MISSING = 3
N_DUPLICATED = 2
MARGIN = 0.03  # every planted comparison clears R by at least 3%

Rng = np.random.Generator


class SyntheticError(Exception):
    """A generator broke one of its own construction rules."""


@dataclass(frozen=True)
class Spec:
    """One near-limit half-hour's plan: R, each unit's energies, its labels."""

    r_mwh: float
    q_mwh: Mapping[str, float]  # planted offer headroom, by unit
    declared_mwh: Mapping[str, float] = field(default_factory=dict)  # MDO
    silent: frozenset[str] = frozenset()  # units with no offer at all
    labels: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Planted:
    """A synthetic window and the labels planted in its countable half-hours."""

    window: Window
    labels: Mapping[datetime, frozenset[str]]  # near-limit, one forecast row
    missing: int
    duplicated: int

    def count(self, label: str) -> int:
        """Half-hours planted with a label."""
        return sum(label in ls for ls in self.labels.values())

    def share(self, label: str) -> Fraction:
        """A label's share of every countable near-limit half-hour."""
        return Fraction(self.count(label), len(self.labels))


# --- Forecast ---------------------------------------------------------------------


def _row(local: datetime, flow: float, limit: float) -> dict[str, object]:
    return {TIME: local.isoformat(), "Flow_MW": flow, "Limit_MW": limit}


def forecast(
    rng: Rng,
) -> tuple[tuple[dict[str, object], ...], list[datetime], int, int]:
    """Forecast rows for the window, the countable near-limit starts (UTC),
    and the numbers of missing and duplicated half-hours planted."""
    slots = sorted(local_slots(FIRST, LAST))
    picked = rng.choice(len(slots), size=N_MISSING + N_DUPLICATED, replace=False)
    missing = {slots[int(i)] for i in picked[:N_MISSING]}
    duplicated = {slots[int(i)] for i in picked[N_MISSING:]}
    rows: list[dict[str, object]] = []
    near: list[datetime] = []
    for local in slots:
        limit = float(rng.uniform(500, 3000))
        is_near = bool(rng.random() < NEAR_SHARE)
        ratio = rng.uniform(0.985, 1.1) if is_near else rng.uniform(0.2, 0.97)
        if local in missing:
            continue
        copies = 2 if local in duplicated else 1
        rows.extend(_row(local, float(ratio * limit), limit) for _ in range(copies))
        if is_near and copies == 1:
            near.append(local.replace(tzinfo=UK).astimezone(UTC))
    return tuple(rows), near, N_MISSING, N_DUPLICATED


# --- Records ----------------------------------------------------------------------


def _split(rng: Rng, total: float, n: int) -> list[float]:
    """Split a total into n non-negative parts."""
    if n == 1:
        return [total]
    weights = rng.dirichlet(np.ones(n))
    return [float(total * w) for w in weights]


def _even(rng: Rng, total: float, n: int) -> list[float]:
    """Split a total into n parts within 10% of equal."""
    weights = rng.uniform(0.9, 1.1, size=n)
    return [float(total * w / weights.sum()) for w in weights]


def _line(start: datetime, a: float, b: float, rng: Rng) -> tuple[Ramp, ...]:
    """A straight line over the half-hour, as two ramps cut at a random minute,
    the first starting an hour early and the second ending an hour late."""
    end = start + HALF_HOUR
    cut = start + timedelta(minutes=int(rng.integers(1, 30)))
    slope = (b - a) / HALF_HOUR.total_seconds()
    early, late = start - timedelta(hours=1), end + timedelta(hours=1)

    def at(t: datetime) -> MW:
        return MW(a + slope * (t - start).total_seconds())

    return (Ramp(early, cut, at(early), at(cut)), Ramp(cut, late, at(cut), at(late)))


def _shifted(ramps: tuple[Ramp, ...], by: float) -> tuple[Ramp, ...]:
    return tuple(
        Ramp(r.start, r.end, MW(r.from_mw + by), MW(r.to_mw + by)) for r in ramps
    )


def _pairs(rng: Rng, level: float) -> tuple[OfferPair, ...]:
    parts = _split(rng, level, int(rng.integers(1, 4)))
    offers = tuple(OfferPair(i + 1, MW(p)) for i, p in enumerate(parts))
    return (OfferPair(-1, MW(-float(rng.uniform(10, 50)))), *offers)


def unit_records(
    rng: Rng,
    start: datetime,
    q_mwh: float,
    relief_mwh: float,
    declared_mwh: float | None,
    silent: bool,
) -> UnitRecords:
    """One unit's records for a half-hour whose offer headroom is q_mwh exactly."""
    level = q_mwh / 0.5
    pn0 = float(rng.uniform(0, 200))
    if silent or level <= 0:
        pn = _line(start, pn0, pn0, rng)
        mel = _line(start, pn0 + float(rng.uniform(50, 300)), pn0 + 50, rng)
        pairs: tuple[OfferPair, ...] = (OfferPair(-1, MW(-20.0)), OfferPair(1, MW(0.0)))
    elif rng.random() < 0.5:  # the offer binds; PN may ramp
        pn1 = pn0 + float(rng.uniform(-30, 30))
        pn = _line(start, pn0, pn1, rng)
        top = max(pn0, pn1) + level + float(rng.uniform(5, 50))
        mel = _line(start, top, top, rng)
        pairs = _pairs(rng, level)
    else:  # MEL binds
        pn = _line(start, pn0, pn0, rng)
        mel = _line(start, pn0 + level, pn0 + level, rng)
        pairs = _pairs(rng, level * float(rng.uniform(1.2, 2.0)))
    actions: list[Action] = []
    number = int(rng.integers(10, 1000))
    if relief_mwh > 0:
        actions.append(Action(number, True, _shifted(pn, relief_mwh / 0.5)))
        # Outranked by the flagged acceptance, so it adds nothing.
        actions.append(Action(number - 1, False, _shifted(pn, 3 * relief_mwh)))
    elif rng.random() < 0.3:
        # An unflagged acceptance above PN: not a system action, so R stays 0.
        actions.append(Action(number, False, _shifted(pn, 40.0)))
    mdo: tuple[MdoNotice, ...] = ()
    if declared_mwh is not None:
        day = start - timedelta(hours=12)
        late = 2 * declared_mwh + 100  # published after gate closure: ignored
        mdo = (
            MdoNotice(
                start - timedelta(hours=3),
                day,
                day + timedelta(days=1),
                MWh(declared_mwh),
            ),
            MdoNotice(
                start - timedelta(minutes=30), day, day + timedelta(days=1), MWh(late)
            ),
        )
    return UnitRecords(pairs, pn, mel, tuple(actions), declared_mwh is not None, mdo)


def _records(
    rng: Rng, start: datetime, spec: Spec, roster: Sequence[UnitRecord]
) -> dict[str, UnitRecords]:
    units = [u.bm_unit for u in roster]
    if set(spec.q_mwh) - set(units):
        raise SyntheticError(
            f"planted units not on the roster: {set(spec.q_mwh) - set(units)}"
        )
    carriers = list(rng.choice(units, size=int(rng.integers(1, 4)), replace=False))
    relief = dict(zip(carriers, _split(rng, spec.r_mwh, len(carriers)), strict=True))
    out = {}
    for unit in roster:
        name = unit.bm_unit
        declared = spec.declared_mwh.get(name)
        if unit.kind is UnitKind.BATTERY and declared is None:
            declared = spec.q_mwh.get(name, 0.0) * float(rng.uniform(1.0, 1.5))
        out[name] = unit_records(
            rng,
            start,
            spec.q_mwh.get(name, 0.0),
            relief.get(name, 0.0),
            declared,
            name in spec.silent,
        )
    return out


Planner = Callable[[Rng, float], Spec]


def plant(
    rng: Rng, group: str, roster: Sequence[UnitRecord], planner: Planner
) -> Planted:
    """Build a synthetic window: forecast, then one planned half-hour at a time."""
    rows, near, missing, duplicated = forecast(rng)
    records: dict[datetime, dict[str, UnitRecords]] = {}
    labels: dict[datetime, frozenset[str]] = {}
    for start in near:
        r_mwh = float(rng.uniform(50, 400))
        spec = planner(rng, r_mwh)
        records[start] = _records(rng, start, spec, roster)
        labels[start] = spec.labels
    window = Window(group, FIRST, LAST, rows, tuple(roster), records)
    return Planted(window, labels, missing, duplicated)


# --- Rosters ----------------------------------------------------------------------


def gas(
    unit: str, lead: str, peaker: bool = False, parent: str | None = None
) -> UnitRecord:
    """A gas unit with 100 MW of registered gas capacity."""
    return UnitRecord(unit, lead, UnitKind.NON_STORAGE, 100.0, peaker, parent)


def battery(unit: str, lead: str) -> UnitRecord:
    """A battery: storage only."""
    return UnitRecord(unit, lead, UnitKind.BATTERY, 0.0, False)


def other(unit: str, lead: str) -> UnitRecord:
    """A unit that is neither gas nor storage, such as wind."""
    return UnitRecord(unit, lead, UnitKind.NON_STORAGE, 0.0, False)


DOMINANT = ("T_D-1", "T_D-2")
RIVALS = ("T_P1-1", "T_P2-1", "T_P3-1", "T_P4-1")
THERMAL = (
    gas(DOMINANT[0], "Dominant"),
    gas(DOMINANT[1], "Dominant"),
    *(gas(u, f"Rival {i + 1}") for i, u in enumerate(RIVALS)),
)


def _thermal(rng: Rng, r: float, pivotal: bool) -> dict[str, float]:
    """Dominant pivotal (its rivals offer 30-85% of R) or no gas portfolio
    pivotal (each portfolio offers 35-60% of R, so any one's rivals offer at
    least 140%)."""
    if pivotal:
        o = r * rng.uniform(0.3, 0.85)
        d = r - o + r * rng.uniform(0.15, 0.6)
        q = dict(zip(RIVALS, _split(rng, o, 4), strict=True))
    else:
        d = r * rng.uniform(0.35, 0.6)
        q = {u: r * float(rng.uniform(0.35, 0.6)) for u in RIVALS}
    q.update(zip(DOMINANT, _split(rng, d, 2), strict=True))
    return q


def _choose(rng: Rng, probabilities: Sequence[float]) -> int:
    return int(
        rng.choice(len(probabilities), p=np.array(probabilities) / sum(probabilities))
    )


# --- The groups of PLAN §7 ----------------------------------------------------------


def g1_thermal(rng: Rng) -> Planted:
    """Thermal units only, one dominant portfolio, pivotal in a set share."""
    share = float(rng.uniform(0.2, 0.5))

    def planner(rng: Rng, r: float) -> Spec:
        pivotal = bool(rng.random() < share)
        labels = frozenset({"pivotal"}) if pivotal else frozenset()
        return Spec(r, _thermal(rng, r, pivotal), labels=labels)

    return plant(rng, "G1", THERMAL, planner)


STORES = ("E_S1-1", "E_S1-2", "E_S2-1")
WITH_STORES = (
    *THERMAL,
    battery(STORES[0], "Store 1"),
    battery(STORES[1], "Store 1"),
    battery(STORES[2], "Store 2"),
)


def _batteries(
    rng: Rng, headroom: float, declared: float
) -> tuple[dict[str, float], dict[str, float]]:
    weights = rng.dirichlet(np.ones(len(STORES)))
    q = {u: float(headroom * w) for u, w in zip(STORES, weights, strict=True)}
    d = {u: float(declared * w) for u, w in zip(STORES, weights, strict=True)}
    return q, d


def g2_batteries_cover(rng: Rng) -> Planted:
    """As G1, plus batteries that cover the shortfall: pivotal under V0, not
    under V1 or V2, in a planted share."""
    probs = [float(rng.uniform(0.15, 0.35)), float(rng.uniform(0.1, 0.25))]
    probs.append(1 - sum(probs))

    def planner(rng: Rng, r: float) -> Spec:
        kind = _choose(rng, probs)
        if kind == 2:  # no gas portfolio pivotal; small batteries
            q = _thermal(rng, r, False)
            b = r * rng.uniform(0, 0.2)
            bq, bd = _batteries(rng, b, b * rng.uniform(1.0, 1.5))
            return Spec(r, {**q, **bq}, bd)
        o = r * rng.uniform(0.3, 0.55)
        q = dict(zip(RIVALS, _split(rng, o, 4), strict=True))
        q.update(
            zip(
                DOMINANT,
                _split(rng, r - o + r * rng.uniform(0.15, 0.4), 2),
                strict=True,
            )
        )
        if kind == 0:  # batteries relieve: o + B >= 1.1 R under V1
            b = r - o + r * rng.uniform(0.1, 0.4)
            bq, bd = _batteries(rng, b, b * rng.uniform(1.0, 1.5))
            return Spec(
                r, {**q, **bq}, bd, labels=frozenset({"pivotal_v0", "secondary"})
            )
        # Large headroom, small declarations: still pivotal under V1.
        declared = max(0.0, (1 - MARGIN) * r - o) * rng.uniform(0, 0.9)
        bq, bd = _batteries(rng, r * rng.uniform(0.3, 0.6), declared)
        bq = {u: max(bq[u], bd[u]) for u in bq}
        return Spec(r, {**q, **bq}, bd, labels=frozenset({"pivotal_v0"}))

    return plant(rng, "G2", WITH_STORES, planner)


def g3_mdo_overstated(rng: Rng) -> Planted:
    """Batteries whose declared MDO is 25% unsupported: true energy is
    0.75 x MDO, so V1 understates pivotality by a planted amount."""
    probs = [float(rng.uniform(0.15, 0.35)), float(rng.uniform(0.15, 0.35))]
    probs.append(1 - sum(probs))

    def planner(rng: Rng, r: float) -> Spec:
        kind = _choose(rng, probs)
        o = r * rng.uniform(0.2, 0.4)
        q = dict(zip(RIVALS, _split(rng, o, 4), strict=True))
        q.update(zip(DOMINANT, _split(rng, r * rng.uniform(1.05, 1.3), 2), strict=True))
        if kind == 0:  # pivotal on true energy, not on the declaration
            low, high = (1 + MARGIN) * r - o, ((1 - MARGIN) * r - o) / 0.75
            m, labels = rng.uniform(low, high), {"true_pivotal", "bias"}
        elif kind == 1:  # pivotal either way
            m, labels = (
                ((1 - MARGIN) * r - o) * rng.uniform(0.1, 0.9),
                {"true_pivotal", "v1_pivotal"},
            )
        else:  # pivotal neither way
            m, labels = ((1 + MARGIN) * r - o) / 0.75 * rng.uniform(1.0, 1.5), set()
        bq, bd = _batteries(rng, m * rng.uniform(1.05, 1.5), m)
        return Spec(r, {**q, **bq}, bd, labels=frozenset(labels))

    return plant(rng, "G3", WITH_STORES, planner)


def g4_r_wrong(rng: Rng) -> Planted:
    """R off by 20% either way: classes pivotal at R x 0.8, R and R x 1.2."""
    probs = [float(p) for p in rng.dirichlet(np.ones(4))]
    bands = ((0.3, 0.75), (0.82, 0.97), (1.03, 1.17), (1.25, 1.5))
    scales: tuple[set[str], ...] = (
        {"s0.8", "s1", "s1.2"},
        {"s1", "s1.2"},
        {"s1.2"},
        set(),
    )

    def planner(rng: Rng, r: float) -> Spec:
        kind = _choose(rng, probs)
        o = r * rng.uniform(*bands[kind])
        q = dict(zip(RIVALS, _split(rng, o, 4), strict=True))
        q.update(zip(DOMINANT, _split(rng, r * rng.uniform(1.3, 1.6), 2), strict=True))
        return Spec(r, q, labels=frozenset(scales[kind]))

    return plant(rng, "G4", THERMAL, planner)


PARENT_UNITS = ("T_X-1", "T_Y-1")
SMALL_RIVALS = ("T_P1-1", "T_P2-1", "T_P3-1")
PARENTED = (
    gas(PARENT_UNITS[0], "Lead X", parent="Omega"),
    gas(PARENT_UNITS[1], "Lead Y", parent="Omega"),
    *(gas(u, f"Rival {i + 1}") for i, u in enumerate(SMALL_RIVALS)),
)


def g5_parent(rng: Rng) -> Planted:
    """Two units of one parent under different lead parties."""
    probs = [float(p) for p in rng.dirichlet(np.ones(3))]

    def planner(rng: Rng, r: float) -> Spec:
        kind = _choose(rng, probs)
        if kind == 0:  # the parent is pivotal; neither lead party alone
            o = r * rng.uniform(0.3, 0.5)
            x = r - o + r * rng.uniform(0.05, 0.3)
            y = r - o + r * rng.uniform(0.05, 0.3)
            labels = {"parent_pivotal", "bias"}
        elif kind == 1:  # X alone is pivotal, so the parent is too
            o, y = r * rng.uniform(0.2, 0.4), r * rng.uniform(0.05, 0.3)
            x = r * rng.uniform(1.05, 1.3)
            labels = {"parent_pivotal", "lead_pivotal"}
        else:  # neither
            o = r * rng.uniform(1.8, 2.2)
            x, y = r * rng.uniform(0.1, 0.3), r * rng.uniform(0.1, 0.3)
            labels = set()
        q = dict(zip(SMALL_RIVALS, _even(rng, o, 3), strict=True))
        q.update({PARENT_UNITS[0]: x, PARENT_UNITS[1]: y})
        return Spec(r, q, labels=frozenset(labels))

    return plant(rng, "G5", PARENTED, planner)


def g6_no_relief(rng: Rng) -> Planted:
    """Near-limit half-hours with no accepted relief, in a planted share."""
    zero_share = float(rng.uniform(0.1, 0.3))

    def planner(rng: Rng, r: float) -> Spec:
        if rng.random() < zero_share:
            return Spec(
                0.0, _thermal(rng, 100.0, False), labels=frozenset({"no_relief"})
            )
        pivotal = bool(rng.random() < 0.3)
        labels = frozenset({"pivotal"}) if pivotal else frozenset()
        return Spec(r, _thermal(rng, r, pivotal), labels=labels)

    return plant(rng, "G6", THERMAL, planner)


IDLE_STORE = "E_IDLE-1"


def g7_mdo_no_offer(rng: Rng) -> Planted:
    """A battery with a large MDO and no offer: it adds nothing in any view."""
    share = float(rng.uniform(0.2, 0.5))
    roster = (*THERMAL, battery(IDLE_STORE, "Idle store"))

    def planner(rng: Rng, r: float) -> Spec:
        pivotal = bool(rng.random() < share)
        labels = frozenset({"pivotal"}) if pivotal else frozenset()
        q = {**_thermal(rng, r, pivotal), IDLE_STORE: 0.0}
        return Spec(r, q, {IDLE_STORE: 10 * r}, frozenset({IDLE_STORE}), labels)

    return plant(rng, "G7", roster, planner)


def _many_roster() -> tuple[UnitRecord, ...]:
    units: list[UnitRecord] = []
    for i in range(10):
        units += [
            gas(f"T_G{i:02d}-{j}", f"Gas {i:02d}") for j in range(3 if i < 5 else 2)
        ]
    for i in range(3):
        units += [battery(f"E_B{i}-{j}", f"Battery {i}") for j in range(3)]
    for i in range(2):
        units += [other(f"T_O{i}-{j}", f"Other {i}") for j in range(3)]
    return tuple(units)


MANY = _many_roster()


def g8_many(rng: Rng) -> Planted:
    """A large group like FLOWSTH, 40 units in 15 portfolios: no portfolio
    offers more than about 21% of the non-battery total, which is 1.4 to 2.5
    x R, so every portfolio's rivals cover R."""
    leads = sorted({u.lead_party for u in MANY})
    members = {
        lead: [u.bm_unit for u in MANY if u.lead_party == lead] for lead in leads
    }
    batteries = [lead for lead in leads if lead.startswith("Battery")]
    thermal = [lead for lead in leads if lead not in batteries]

    def planner(rng: Rng, r: float) -> Spec:
        total = r * rng.uniform(1.4, 2.5)
        weights = rng.uniform(0.5, 1.5, size=len(thermal))
        q: dict[str, float] = {}
        for lead, w in zip(thermal, weights, strict=True):
            q.update(
                zip(
                    members[lead],
                    _split(rng, total * w / weights.sum(), len(members[lead])),
                    strict=True,
                )
            )
        for lead in batteries:
            q.update(
                zip(members[lead], _split(rng, r * rng.uniform(0, 0.3), 3), strict=True)
            )
        return Spec(r, q)

    return plant(rng, "G8", MANY, planner)


def g9_gas_offers_nothing(rng: Rng) -> Planted:
    """A gas portfolio offering nothing while the others fall short."""
    short_share = float(rng.uniform(0.1, 0.3))

    def planner(rng: Rng, r: float) -> Spec:
        if rng.random() < short_share:
            q = dict(
                zip(RIVALS, _split(rng, r * rng.uniform(0.3, 0.9), 4), strict=True)
            )
            q.update(dict.fromkeys(DOMINANT, 0.0))
            return Spec(
                r, q, silent=frozenset(DOMINANT), labels=frozenset({"shortfall"})
            )
        pivotal = bool(rng.random() < 0.3)
        labels = frozenset({"pivotal"}) if pivotal else frozenset()
        return Spec(r, _thermal(rng, r, pivotal), labels=labels)

    return plant(rng, "G9", THERMAL, planner)


FIRMS = ("T_A-1", "T_B-1", "T_C-1")
FRINGE = ("T_F-1", "T_F-2")
THREE = (
    *(gas(u, f"Firm {c}") for u, c in zip(FIRMS, "ABC", strict=True)),
    *(other(u, "Fringe") for u in FRINGE),
)


def g10_joint(rng: Rng) -> Planted:
    """Three portfolios, none pivotal alone, two pivotal together in a
    planted share. Each firm offers 45-55% of R. With a fringe of 20%, any
    one's rivals offer at least 110% of R, and the top two's rivals at most
    75%. With a fringe of 60-80%, the top two's rivals offer at least 105%."""
    share = float(rng.uniform(0.2, 0.5))

    def planner(rng: Rng, r: float) -> Spec:
        joint = bool(rng.random() < share)
        fringe = r * (0.2 if joint else rng.uniform(0.6, 0.8))
        q = {u: r * float(rng.uniform(0.45, 0.55)) for u in FIRMS}
        q.update(zip(FRINGE, _split(rng, fringe, 2), strict=True))
        return Spec(r, q, labels=frozenset({"joint2"}) if joint else frozenset())

    return plant(rng, "G10", THREE, planner)


OWNER_GAS, OWNER_BATTERY = "T_OWN-1", "E_OWN-1"
OWNED = (
    gas(OWNER_GAS, "Owner"),
    battery(OWNER_BATTERY, "Owner"),
    gas("T_R1-1", "Rival 1"),
    gas("T_R2-1", "Rival 2"),
    battery("E_ST-1", "Store"),
)


def g11_own_battery(rng: Rng) -> Planted:
    """A portfolio owning a gas plant and a battery: the battery counts in its
    own offered energy, never its rivals'. In the pivotal class the rivals
    fall short of R, but would cover it if the owner's battery counted for
    them."""
    share = float(rng.uniform(0.2, 0.5))

    def planner(rng: Rng, r: float) -> Spec:
        pivotal = bool(rng.random() < share)
        store = r * rng.uniform(0, 0.1)
        if pivotal:
            o = r * rng.uniform(0.3, 0.6)
            own_gas = r - o + r * rng.uniform(0.1, 0.4)
            own_battery = (1 + MARGIN) * r - o - store + r * rng.uniform(0.05, 0.3)
        else:
            o = r * rng.uniform(1.05, 1.4)
            own_gas = r * rng.uniform(1.05, 1.3)
            own_battery = r * rng.uniform(0, 0.2)
        q = dict(zip(("T_R1-1", "T_R2-1"), _even(rng, o, 2), strict=True))
        q.update({OWNER_GAS: own_gas, OWNER_BATTERY: own_battery, "E_ST-1": store})
        return Spec(r, q, labels=frozenset({"pivotal"}) if pivotal else frozenset())

    return plant(rng, "G11", OWNED, planner)
