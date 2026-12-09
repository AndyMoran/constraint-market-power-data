"""Tests for the exploratory all-gas counts (cmpd.all_gas, PLAN §10, §14)."""

from __future__ import annotations

import csv
import io
import math
from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from pathlib import Path

import pytest
from test_scoring import FROZEN, METHOD, ROOT, _raw

from cmpd.access import AccessError, AccessPolicy, DateWindow, FreezeState
from cmpd.all_gas import (
    AllGasError,
    Verdict,
    all_gas_view,
    all_gas_window,
    half_hour_verdicts,
    main,
    run_counts,
)
from cmpd.offered import Bounded, Sensitivity, UnitKind, UnitPeriod, View
from cmpd.pivotality import PeriodInputs, PeriodScore, Settings, Status, ViewScore
from cmpd.portfolios import Portfolio
from cmpd.quantities import MWh
from cmpd.relief import ReliefPeriod

T = datetime(2025, 12, 17, 13, 30, tzinfo=UTC)
SETTINGS = Settings(
    min_r_mwh=Fraction(1),
    pivotal_below=Fraction(1),
    jointly_pivotal_k=(2, 3),
    v1_declaration_cut=Fraction(1, 4),
    sensitivity=Sensitivity.MAIN,
    r_scale=Fraction(1),
)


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


def _inputs(
    r_mwh: float, extra: tuple[UnitPeriod | Bounded, ...] = ()
) -> tuple[PeriodInputs, list[Portfolio], list[str]]:
    """Gas companies A, B, C offer 1,000, 500 and 250 MWh of gas. A also
    holds a battery offering 60 MWh. Company F holds only a battery offering
    120 MWh. Unit X is held by nobody and never counts."""
    units: list[UnitPeriod | Bounded] = [
        _unit("G_A", UnitKind.NON_STORAGE, 1000.0),
        _unit("G_B", UnitKind.NON_STORAGE, 500.0),
        _unit("G_C", UnitKind.NON_STORAGE, 250.0),
        _unit("B_A", UnitKind.BATTERY, 60.0, 200.0),
        _unit("B_F", UnitKind.BATTERY, 120.0, 200.0),
        _unit("X", UnitKind.NON_STORAGE, 999.0),
        *extra,
    ]
    portfolios = [
        Portfolio("A", ("B_A", "G_A"), True, False),
        Portfolio("B", ("G_B",), True, False),
        Portfolio("C", ("G_C",), True, False),
        Portfolio("F", tuple(["B_F", *(u.bm_unit for u in extra)]), False, False),
    ]
    relief = ReliefPeriod(T, MWh(r_mwh), False)
    return PeriodInputs(T, relief, tuple(units)), portfolios, ["G_A", "G_B", "G_C"]


def test_by_unit_counts_a_gas_company_battery_as_an_alternative() -> None:
    """R = 150. Under V1 non-gas units offer 60 + 120 = 180, not below 150:
    gas units not needed. Non-gas portfolios offer only F's 120: all gas
    portfolios needed. Under V0 both are 0: needed either way."""
    period, portfolios, gas = _inputs(150.0)
    by_unit, by_port = all_gas_view(period, portfolios, gas, View.V1, SETTINGS)
    assert by_unit == Verdict(180.0, 180.0, False)
    assert by_port == Verdict(120.0, 120.0, True)
    v0 = all_gas_view(period, portfolios, gas, View.V0, SETTINGS)
    assert [v.needed for v in v0] == [True, True]


def test_the_threshold_is_strictly_below_r() -> None:
    period, portfolios, gas = _inputs(180.0)
    by_unit, _ = all_gas_view(period, portfolios, gas, View.V1, SETTINGS)
    assert by_unit.needed is False  # 180 is not below 180


def test_a_mel_hole_leaves_a_verdict_open_only_when_its_bounds_straddle() -> None:
    """F gains a battery with a MEL hole, worth 0 to 100 MWh under V1."""
    hole = Bounded("B_H", T, UnitKind.BATTERY, "MEL hole", MWh(100.0))
    period, portfolios, gas = _inputs(150.0, (hole,))
    by_unit, by_port = all_gas_view(period, portfolios, gas, View.V1, SETTINGS)
    assert by_unit == Verdict(180.0, 280.0, False)  # above 150 even at zero
    assert (by_port.low_mwh, by_port.high_mwh, by_port.needed) == (120.0, 220.0, None)
    period, portfolios, gas = _inputs(250.0, (hole,))
    by_unit, _ = all_gas_view(period, portfolios, gas, View.V1, SETTINGS)
    assert by_unit.needed is None  # 180 to 280 straddles 250


def test_capability_without_a_bound_stays_open() -> None:
    hole = Bounded("B_H", T, UnitKind.BATTERY, "MEL hole", MWh(100.0))
    period, portfolios, gas = _inputs(150.0, (hole,))
    settings = Settings(
        SETTINGS.min_r_mwh,
        SETTINGS.pivotal_below,
        SETTINGS.jointly_pivotal_k,
        SETTINGS.v1_declaration_cut,
        Sensitivity.CAPABILITY,
        SETTINGS.r_scale,
    )
    _, by_port = all_gas_view(period, portfolios, gas, View.V2, settings)
    assert math.isinf(by_port.high_mwh) and by_port.needed is None


def test_r_scale_moves_the_threshold() -> None:
    """R = 160. Non-gas units offer 180 under V1: not below 160, but below
    160 x 1.2 = 192."""
    period, portfolios, gas = _inputs(160.0)
    by_unit, _ = all_gas_view(period, portfolios, gas, View.V1, SETTINGS)
    assert by_unit.needed is False
    settings = Settings(
        SETTINGS.min_r_mwh,
        SETTINGS.pivotal_below,
        SETTINGS.jointly_pivotal_k,
        SETTINGS.v1_declaration_cut,
        SETTINGS.sensitivity,
        Fraction(6, 5),
    )
    by_unit, _ = all_gas_view(period, portfolios, gas, View.V1, settings)
    assert by_unit.needed is True


def _score(
    joint: tuple[bool, bool, bool], status: Status = Status.SCORED
) -> PeriodScore:
    views = tuple(ViewScore(False, False, False, (False, j)) for j in joint)
    return PeriodScore(
        T, T.date(), status, "", False, views if status is Status.SCORED else ()
    )


def test_half_hour_verdicts_cover_every_view_and_check_the_joint_verdict() -> None:
    period, portfolios, gas = _inputs(150.0)
    rows = half_hour_verdicts(
        _score((True, True, True)), period, portfolios, gas, SETTINGS
    )
    assert [r.view for r in rows] == [View.V0, View.V1, View.V2]
    assert [r.by_portfolio.needed for r in rows] == [True, True, True]
    assert [r.by_unit.needed for r in rows] == [True, False, False]
    # With R = 100, F's 120 covers R: all gas portfolios are not needed, so a
    # joint verdict of the top three under V1 would contradict the energies.
    period, portfolios, gas = _inputs(100.0)
    with pytest.raises(AllGasError, match="V1 joint without all gas"):
        half_hour_verdicts(
            _score((True, True, True)), period, portfolios, gas, SETTINGS
        )


def test_half_hour_verdicts_refuse_unscored_and_foreign_r() -> None:
    period, portfolios, gas = _inputs(150.0)
    with pytest.raises(AllGasError, match="not scored"):
        half_hour_verdicts(
            _score((False,) * 3, Status.LOW_R), period, portfolios, gas, SETTINGS
        )
    later = PeriodScore(
        T + timedelta(minutes=30),
        T.date(),
        Status.SCORED,
        "",
        False,
        tuple(ViewScore(False, False, False, (False, False)) for _ in range(3)),
    )
    with pytest.raises(AllGasError, match="R does not belong"):
        half_hour_verdicts(later, period, portfolios, gas, SETTINGS)


def test_run_counts_add_up_by_view() -> None:
    period, portfolios, gas = _inputs(150.0)
    rows = half_hour_verdicts(_score((False,) * 3), period, portfolios, gas, SETTINGS)
    v0, v1, v2 = run_counts("main | enfield_inside", [*rows, *rows])
    assert (v0.scored, v0.by_unit, v0.by_portfolio) == (2, 2, 2)
    assert (v1.by_unit, v1.by_portfolio, v1.by_unit_open) == (0, 2, 0)
    assert v2.view is View.V2


def _tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def test_all_gas_window_end_to_end(tmp_path: Path) -> None:
    """test_scoring's half-hour: R = 50 MWh. Damhead offers 250 and Medway 10
    of gas; Kemsley's battery offers 50 under V1. Under V0 nothing but gas
    offers: gas needed both ways. Under V1 the battery's 50 is not below 50:
    not needed."""
    raw = _raw(tmp_path)
    out = tmp_path / "out"
    summary = all_gas_window(ROOT, raw, out, "baseline", FROZEN)
    assert summary["run"] == "main | enfield_inside"
    assert (
        summary["scored_V0"],
        summary["by_unit_V0"],
        summary["by_portfolio_V0"],
    ) == (1, 1, 1)
    assert (summary["by_unit_V1"], summary["by_portfolio_V1"]) == (0, 0)
    counts = _tsv(out / "all_gas" / "counts_public.tsv")
    assert {r["view"] for r in counts} == {"V0", "V1", "V2"}
    assert set(counts[0]) == {
        "run",
        "view",
        "scored",
        "gas_needed_by_unit",
        "open_by_unit",
        "gas_needed_by_portfolio",
        "open_by_portfolio",
    }
    internal = _tsv(out / "all_gas" / "half_hours_internal.tsv")
    main_v1 = [
        r for r in internal if r["run"] == "main | enfield_inside" and r["view"] == "V1"
    ]
    assert main_v1[0]["nongas_units_low_mwh"] == "50.0"
    public = _tsv(out / "all_gas" / "accepted_public.tsv")
    assert [r["view"] for r in public] == ["V0", "V1"]
    assert [r["half_hours_M"] for r in public] == ["0", "1"]
    assert all(r["status"].startswith("withheld") for r in public)
    assert all(r["share_gas"] == "" for r in public)
    sets = _tsv(out / "all_gas" / "accepted_sets_internal.tsv")
    main_v1_set = [
        r for r in sets if r["run"] == "main | enfield_inside" and r["view"] == "V1"
    ]
    assert main_v1_set[0]["share_gas"] == "1.0000"
    assert main_v1_set[0]["battery_offered_v1_mwh"] == "50.000"
    assert main_v1_set[0]["half_hours_battery_accepted"] == "0"
    assert summary["accepted_M_V1"] == 1
    again = tmp_path / "again"
    all_gas_window(ROOT, raw, again, "baseline", FROZEN)
    for name in (
        "counts_public.tsv",
        "half_hours_internal.tsv",
        "accepted_public.tsv",
        "accepted_sets_internal.tsv",
        "accepted_half_hours_internal.tsv",
    ):
        assert (out / "all_gas" / name).read_bytes() == (
            again / "all_gas" / name
        ).read_bytes()


def test_all_gas_window_refuses_what_scoring_refuses(tmp_path: Path) -> None:
    raw = _raw(tmp_path)
    with pytest.raises(AllGasError, match="never scored"):
        all_gas_window(ROOT, raw, tmp_path / "o", "method_development", FROZEN)
    running = DateWindow("confirmatory", date(2026, 11, 6), date(2027, 3, 31))
    policy = AccessPolicy(FreezeState(True, "v1.0-freeze", True), METHOD, running)
    with pytest.raises(AccessError):
        all_gas_window(ROOT, raw, tmp_path / "o", "confirmatory", policy)


def test_main_prints_the_main_run(tmp_path: Path) -> None:
    raw = _raw(tmp_path)
    out = io.StringIO()
    argv = ["--window", "baseline", "--raw", str(raw), "--out", str(tmp_path / "o")]
    assert main(argv, ROOT, out, FROZEN, check_code=lambda _: None) == 0
    text = out.getvalue()
    assert "by_unit_V0\t1\n" in text
    assert "run\tmain | enfield_inside\n" in text
