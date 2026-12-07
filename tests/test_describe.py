"""Tests for the exploratory day-level description (cmpd.describe, PLAN §14)."""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from pathlib import Path

import pytest
from test_scoring import FROZEN, METHOD, ROOT, _raw, _write

from cmpd.access import AccessError, AccessPolicy, DateWindow, FreezeState
from cmpd.describe import (
    DescribeError,
    HalfHourRow,
    day_rows,
    describe_window,
    half_hour_row,
    main,
    stretches,
)
from cmpd.offered import Sensitivity, UnitKind, UnitPeriod
from cmpd.pivotality import PeriodInputs, PeriodScore, Settings, Status, ViewScore
from cmpd.portfolios import Portfolio
from cmpd.quantities import MWh
from cmpd.relief import ReliefPeriod
from cmpd.scoring import CostDays

T = datetime(2025, 12, 17, 13, 30, tzinfo=UTC)
SETTINGS = Settings(
    min_r_mwh=Fraction(1),
    pivotal_below=Fraction(1),
    jointly_pivotal_k=(2, 3),
    v1_declaration_cut=Fraction(1, 4),
    sensitivity=Sensitivity.MAIN,
    r_scale=Fraction(1),
)
K3 = 1  # index of k = 3 in SETTINGS.jointly_pivotal_k


def _view(joint3: bool, single: bool = False) -> ViewScore:
    return ViewScore(False, single, False, (False, joint3))


def _score(
    start: datetime,
    status: Status = Status.SCORED,
    v0: bool = False,
    v1: bool = False,
    bounded: bool = False,
) -> PeriodScore:
    views = (_view(v0), _view(v1), _view(v1)) if status is Status.SCORED else ()
    day = start.date()
    return PeriodScore(start, day, status, "", False, views, bounded)


def test_day_rows_count_each_status_and_mark_cost_days() -> None:
    """Two half-hours on 17 December: one scored and jointly pivotal under V0
    only, one below the R minimum. 18 December has a cost and no half-hour;
    19 December has neither and is left out."""
    scores = [_score(T, v0=True), _score(T + timedelta(hours=1), Status.LOW_R)]
    days = [date(2025, 12, 17), date(2025, 12, 18), date(2025, 12, 19)]
    costs = CostDays(2, frozenset(days[:2]), frozenset(days[1:2]), 0)
    first, second = day_rows(scores, days, costs, K3)
    assert (first.near_limit, first.scored, first.r_below_minimum) == (2, 1, 1)
    assert (first.joint_v0, first.joint_v1, first.cost_above_zero) == (1, 0, False)
    assert (second.day, second.near_limit, second.cost_above_zero) == (
        days[1],
        0,
        True,
    )
    (only,) = day_rows(scores, days, None, K3)
    assert only.cost_above_zero is None


def _unit(
    code: str, kind: UnitKind, headroom: float, declared: float | None = None
) -> UnitPeriod:
    return UnitPeriod(
        code,
        T,
        kind,
        headroom > 0,
        MWh(headroom),
        MWh(headroom),
        None if declared is None else MWh(declared),
    )


def _inputs(r_mwh: float) -> tuple[PeriodInputs, list[Portfolio]]:
    """Five gas portfolios and one battery owner. Gas offers 800, 400, 300,
    150 and 100 MWh; the battery offers 120 MWh of headroom and declares
    200 MWh, so V1 counts 120."""
    gas = [("A", 800.0), ("B", 400.0), ("C", 300.0), ("D", 150.0), ("E", 100.0)]
    units = [_unit(f"G_{c}", UnitKind.NON_STORAGE, mwh) for c, mwh in gas]
    units.append(_unit("B_F", UnitKind.BATTERY, 120.0, 200.0))
    portfolios = [Portfolio(c, (f"G_{c}",), True, False) for c, _ in gas]
    portfolios.append(Portfolio("F", ("B_F",), False, False))
    relief = ReliefPeriod(T, MWh(r_mwh), False)
    return PeriodInputs(T, relief, tuple(units)), portfolios


def test_half_hour_row_shows_the_joint_test_as_energies() -> None:
    """R = 300. The top three offer 800 + 400 + 300 = 1,500. The rest offer
    150 + 100 = 250 without batteries, below 300: jointly pivotal under V0.
    With the battery's 120 they offer 370, above 300: not under V1."""
    period, portfolios = _inputs(300.0)
    row = half_hour_row(_score(T, v0=True), period, portfolios, SETTINGS, K3)
    assert row == HalfHourRow(T, 300.0, 1500.0, 250.0, 370.0, 120.0, True, False, False)


def test_half_hour_row_refuses_a_verdict_its_energies_contradict() -> None:
    period, portfolios = _inputs(300.0)
    with pytest.raises(DescribeError, match="V1 disagrees"):
        half_hour_row(_score(T, v0=True, v1=True), period, portfolios, SETTINGS, K3)
    # A bounded half-hour's energies are lower bounds, so its verdict stands.
    bounded = half_hour_row(
        _score(T, v0=True, v1=True, bounded=True), period, portfolios, SETTINGS, K3
    )
    assert (bounded.joint_v1, bounded.bounded) == (True, True)


def test_half_hour_row_refuses_an_unscored_half_hour_and_foreign_r() -> None:
    period, portfolios = _inputs(300.0)
    with pytest.raises(DescribeError, match="not scored"):
        half_hour_row(_score(T, Status.LOW_R), period, portfolios, SETTINGS, K3)
    other = _score(T + timedelta(minutes=30))
    with pytest.raises(DescribeError, match="R does not belong"):
        half_hour_row(other, period, portfolios, SETTINGS, K3)


def _row(start: datetime) -> HalfHourRow:
    return HalfHourRow(start, 1.0, 0.0, 0.0, 0.0, 0.0, False, False, False)


def test_stretches_split_at_a_gap() -> None:
    """16:30 to 18:00 and 19:00 to 19:30 are two stretches, of 4 and 2."""
    t = datetime(2026, 1, 26, 16, 30, tzinfo=UTC)
    gaps = [0, 30, 60, 90, 150, 180]
    found = stretches([_row(t + timedelta(minutes=m)) for m in reversed(gaps)])
    assert [(s.first.strftime("%H:%M"), s.half_hours) for s in found] == [
        ("16:30", 4),
        ("19:00", 2),
    ]
    assert stretches([]) == ()


def _five_gas(raw: Path) -> None:
    """Add a fifth gas lead party (Grain, absent) so that PLAN §10's k + 2
    rule allows three jointly: Alpha, Bravo, Delta, Echo and Foxtrot."""
    path = raw / "reference" / "bmunits.jsonl"
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    rows.append({"elexonBmUnit": "T_GRAI-6", "leadPartyName": "Foxtrot"})
    _write(path, rows)


def _tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def test_describe_window_end_to_end(tmp_path: Path) -> None:
    """test_scoring's half-hour: R = 50 MWh. Damhead offers 250, Medway 10,
    Kemsley's battery 50. Of the top three gas portfolios, the third offers
    nothing, so they are not jointly pivotal. Everyone else offers 0 under V0
    and the battery's 50 under V1."""
    raw = _raw(tmp_path)
    _five_gas(raw)
    out = tmp_path / "out"
    summary = describe_window(ROOT, raw, out, "baseline", FROZEN)
    assert summary["scored"] == 1
    assert summary["gas_portfolios"] == 5
    (row,) = _tsv(out / "describe" / "half_hours_public.tsv")
    assert row == {
        "start_utc": "2025-12-10T11:00:00+00:00",
        "r_mwh": "50.0",
        "others_v0_mwh": "0.0",
        "others_v1_mwh": "50.0",
        "battery_v1_mwh": "50.0",
        "joint3_v0": "0",
        "joint3_v1": "0",
        "bounded": "0",
    }
    (internal,) = _tsv(out / "describe" / "half_hours_internal.tsv")
    assert internal["top3_v0_mwh"] == "260.0"
    (day,) = _tsv(out / "describe" / "days_public.tsv")
    assert (day["day"], day["near_limit"], day["cost_above_zero"]) == (
        "2025-12-10",
        "1",
        "",
    )
    (stretch,) = _tsv(out / "describe" / "stretches_public.tsv")
    assert stretch["half_hours"] == "1"
    again = tmp_path / "again"
    describe_window(ROOT, raw, again, "baseline", FROZEN)
    for name in ("days_public.tsv", "half_hours_internal.tsv"):
        assert (out / "describe" / name).read_bytes() == (
            again / "describe" / name
        ).read_bytes()


def test_describe_window_refuses_too_few_gas_portfolios(tmp_path: Path) -> None:
    raw = _raw(tmp_path)
    with pytest.raises(DescribeError, match="too few to publish 3 jointly"):
        describe_window(ROOT, raw, tmp_path / "out", "baseline", FROZEN)


def test_describe_window_refuses_what_scoring_refuses(tmp_path: Path) -> None:
    raw = _raw(tmp_path)
    with pytest.raises(DescribeError, match="never scored"):
        describe_window(ROOT, raw, tmp_path / "o", "method_development", FROZEN)
    running = DateWindow("confirmatory", date(2026, 11, 6), date(2027, 3, 31))
    policy = AccessPolicy(FreezeState(True, "v1.0-freeze", True), METHOD, running)
    with pytest.raises(AccessError):
        describe_window(ROOT, raw, tmp_path / "o", "confirmatory", policy)


def test_main_prints_the_summary(tmp_path: Path) -> None:
    raw = _raw(tmp_path)
    _five_gas(raw)
    out = io.StringIO()
    argv = ["--window", "baseline", "--raw", str(raw), "--out", str(tmp_path / "o")]
    assert main(argv, ROOT, out, FROZEN, check_code=lambda _: None) == 0
    text = out.getvalue()
    assert "scored\t1\n" in text
    assert "run\tmain | enfield_inside\n" in text
