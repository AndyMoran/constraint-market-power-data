"""Tests for the scoring run over a plan window (PLAN §5, §8 item 7, §10)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from cmpd.access import AccessError, AccessPolicy, DateWindow, FreezeState
from cmpd.definitions import read_definitions
from cmpd.pull import CONFIG, meta_path
from cmpd.scoring import (
    ScoringError,
    UnitSet,
    _as_battery,
    degraded_modes,
    inputs_summary,
    main,
    read_cost_days,
    require_committed,
    run_specs,
    score_plan_window,
    verify_inputs,
)

ROOT = Path(__file__).resolve().parents[1]
# 10 December 2025, 11:00 GMT: settlement period 23, inside the baseline.
T0 = datetime(2025, 12, 10, 11, 0, tzinfo=UTC)
T1 = T0 + timedelta(minutes=30)
METHOD = DateWindow("method_development", date(2024, 11, 6), date(2025, 3, 31))
FROZEN = AccessPolicy(FreezeState(True, "v1.0-freeze", True), METHOD, None)
LINKS = ("BRITNED", "ELECLINK", "FRANCE", "GREENLINK", "IFA2", "NEMOLINK")


def _z(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _span(a: datetime, b: datetime, level: float) -> dict[str, object]:
    return {"timeFrom": _z(a), "timeTo": _z(b), "levelFrom": level, "levelTo": level}


def _write(path: Path, rows: Sequence[Mapping[str, object]]) -> None:
    """A raw file and its meta record, as the pull saves them."""
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)
    path.write_text(body, encoding="utf-8")
    meta_path(path).write_text(
        json.dumps(
            {
                "rows": len(rows),
                "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
                "fetched_at": "2026-12-06T10:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )


def _unit(raw: Path, unit: str, mel: float, offer: float, accepted: float) -> None:
    """One unit with PN zero for the half-hour, MEL, one offer pair, and an
    acceptance at `accepted` MW above PN when that is above zero."""
    period = {"settlementDate": "2025-12-10", "settlementPeriod": 23}
    month = "2025-12-01.jsonl"
    _write(raw / "bmrs" / "PN" / unit / month, [{**period, **_span(T0, T1, 0)}])
    mels = {
        **_span(T0 - timedelta(hours=1), T1, mel),
        "notificationTime": _z(T0 - timedelta(hours=2)),
        "notificationSequence": 1,
    }
    _write(raw / "bmrs" / "MELS" / unit / month, [mels])
    bod = {**period, **_span(T0, T1, offer), "pairId": 1, "offer": 90.0, "bid": 0.0}
    _write(raw / "bmrs" / "BOD" / unit / month, [bod])
    if accepted > 0:
        boalf = {
            **_span(T0, T1, accepted),
            "acceptanceNumber": 1,
            "soFlag": True,
            "acceptanceTime": _z(T0 - timedelta(minutes=10)),
            "amendmentFlag": "ORI",
            "deemedBoFlag": False,
        }
        _write(raw / "bmrs" / "BOALF" / unit / month, [boalf])


def _raw(tmp_path: Path) -> Path:
    """A baseline window with one near-limit half-hour for each group.

    Damhead (Alpha) offers 500 MW above a zero PN: 250 MWh, and is accepted
    at 100 MW: R = 50 MWh. Medway (Bravo) offers 10 MWh. Kemsley's battery
    (Charlie) offers 50 MWh, and before adoption declares MEL x 0.5 h =
    50 MWh. Shoreham (Delta) and Enfield (Echo) have no records: absent, but
    their portfolios are gas portfolios, since gas is what a portfolio owns.

    V0: Alpha's rivals offer 10 < 50, so Alpha is pivotal. V1 and V2: they
    offer 60 >= 50, so no one is. Under the 25% cut, Kemsley's V1 energy is
    37.5 MWh and Alpha's rivals offer 47.5 < 50: pivotal again.
    """
    raw = tmp_path / "raw"
    for group in ("SEIMPPR23", "FLOWSTH"):
        row = {
            "Constraint Group": group,
            "Date_ Time GMT_BST": "2025-12-10T11:00:00",
            "Flow_MW": 99.0,
            "Limit_MW": 100.0,
        }
        _write(raw / "flows" / group / "2025-12-01.jsonl", [row])
    _unit(raw, "T_DAMC-1", mel=812, offer=500, accepted=100)
    _unit(raw, "T_MEDP-1", mel=20, offer=20, accepted=0)
    _unit(raw, "T_KEMB-1", mel=100, offer=100, accepted=0)
    leads = {
        "T_DAMC-1": "Alpha",
        "T_MEDP-1": "Bravo",
        "T_KEMB-1": "Charlie",
        "E_SHOS-1": "Delta",
        "T_EECL-1": "Echo",
    }
    reference = [
        {"elexonBmUnit": u, "leadPartyName": lead} for u, lead in leads.items()
    ] + [
        {"elexonBmUnit": f"I_X{k[:3]}-1", "interconnectorId": k, "leadPartyName": "T"}
        for k in LINKS
    ]
    _write(raw / "reference" / "bmunits.jsonl", reference)
    return raw


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def _plain(summary: Mapping[str, object]) -> Any:
    """The summary as JSON gives it back, for indexing in tests."""
    return json.loads(json.dumps(summary))


def _share(rows: Sequence[Mapping[str, str]], **want: str) -> Mapping[str, str]:
    (found,) = [r for r in rows if all(r[k] == v for k, v in want.items())]
    return found


def test_run_specs_pair_every_sensitivity_with_both_enfield_runs() -> None:
    definitions = read_definitions(ROOT / CONFIG)
    seimp = run_specs("SEIMPPR23", definitions)
    assert [s.label for s in seimp[:2]] == [
        "main | enfield_inside",
        "main | enfield_outside",
    ]
    names = {s.name for s in seimp}
    assert names == {
        "main",
        "parent_company",
        "v1_declaration_cut",
        "capability_without_offer_rule",
        "interconnectors_at_offered_volume",
        "r_x0.8",
        "r_x1.2",
        "unstated_fuel_as_gas",
        "untyped_storage_as_battery",
    }
    assert len(seimp) == 2 * len(names)
    flowsth = run_specs("FLOWSTH", definitions)
    assert flowsth[0].label == "main | unassigned_outside"
    assert flowsth[-1].bracket_inside
    assert len(flowsth) == len(names) + 1
    assert sum(s.is_main for s in flowsth) == 1
    with pytest.raises(ScoringError):
        run_specs("SCOTEX", definitions)


def test_as_battery_reads_hutton_as_storage_and_refuses_a_typed_unit() -> None:
    rows = [{"bmu_id": "E_ARNKB-2", "register_plant_type": "?"}]
    assert _as_battery(rows)[0]["register_plant_type"] == "Battery"
    assert rows[0]["register_plant_type"] == "?"  # the caller's rows unchanged
    with pytest.raises(ScoringError):
        _as_battery([{"bmu_id": "E_ARNKB-2", "register_plant_type": "CCGT"}])


def test_score_plan_window_end_to_end(tmp_path: Path) -> None:
    raw = _raw(tmp_path)
    out = tmp_path / "out"
    summary = _plain(score_plan_window(ROOT, raw, out, "baseline", FROZEN))
    groups = summary["groups"]
    assert groups["SEIMPPR23"]["coverage_passes"] is True
    assert groups["FLOWSTH"]["coverage_passes"] is True
    # FLOWSTH's relief side holds the same three units, so its V0 share is
    # 1: far above 1%, which sends the pipeline for checking first.
    assert summary["negative_control"]["check_pipeline_first"] is True
    assert "mdo" in summary["degraded_modes"]
    rows = _rows(out / "results_internal.tsv")
    main_in = {"group": "SEIMPPR23", "run": "main", "placement": "enfield_inside"}
    assert _share(rows, **main_in, metric="primary V0")["share"] == "1.0000"
    assert _share(rows, **main_in, metric="primary V1")["share"] == "0.0000"
    assert _share(rows, **main_in, metric="secondary")["share"] == "1.0000"
    assert _share(rows, **main_in, metric="joint2 V0")["share"] == "1.0000"
    cut = {**main_in, "run": "v1_declaration_cut"}
    assert _share(rows, **cut, metric="primary V1")["share"] == "1.0000"
    first = _share(rows, **main_in, metric="primary V0")
    assert (first["low"], first["high"]) == ("1.0000", "1.0000")
    # One near-limit day of 146: a replicate misses it with probability
    # (145/146)^146, about 1/e, and then has no denominator.
    assert 3400 < int(first["empty_replicates"]) < 3900
    counts = _rows(out / "counts.tsv")
    main_count = _share(
        counts, group="SEIMPPR23", run="main", placement="enfield_inside"
    )
    assert main_count["near_limit"] == "1"
    assert main_count["common_base"] == "1"
    assert main_count["half_hours"] == "7006"
    # Gas portfolios: Alpha, Bravo, Delta, and Echo when Enfield is inside.
    assert main_count["gas_portfolios"] == "4"
    outside = {**main_in, "placement": "enfield_outside"}
    assert (
        _share(counts, group="SEIMPPR23", run="main", placement="enfield_outside")[
            "gas_portfolios"
        ]
        == "3"
    )
    public = _rows(out / "results_public.tsv")
    assert _share(public, **outside, metric="primary V0")["share"] == "1.0000"
    joint = _share(public, **outside, metric="joint2 V0")
    assert joint["share"] == ""
    assert joint["withheld"] == "fewer than 4 gas portfolios for 2 jointly"
    peaker = _share(public, **main_in, metric="peaker V0")
    assert peaker["withheld"] == "fewer than 3 peaker portfolios"
    left = _rows(out / "units_left_out_internal.tsv")
    hutton = [r for r in left if r["bm_unit"] == "E_ARNKB-2"]
    assert {r["unit_set"] for r in hutton} == {
        UnitSet.MAIN.value,
        UnitSet.UNSTATED_FUEL_GAS.value,
    }
    # Determinism: a second run writes the same bytes.
    again = tmp_path / "again"
    score_plan_window(ROOT, raw, again, "baseline", FROZEN)
    for name in ("summary.json", "results_internal.tsv", "counts.tsv"):
        assert (out / name).read_bytes() == (again / name).read_bytes()


def _cut_mel(raw: Path, unit: str, level: float) -> None:
    """Leave a unit's MEL covering only the first ten minutes: a MEL hole."""
    path = raw / "bmrs" / "MELS" / unit / "2025-12-01.jsonl"
    short = {
        **_span(T0 - timedelta(hours=1), T0 + timedelta(minutes=10), level),
        "notificationTime": _z(T0 - timedelta(hours=2)),
        "notificationSequence": 1,
    }
    _write(path, [short])


def test_a_mel_hole_that_could_change_a_result_fails_coverage(
    tmp_path: Path,
) -> None:
    """Medway offers 20 MW, so with its MEL unknown it offers 0 to 10 MWh.
    At 0 the two largest gas portfolios include one offering nothing, so
    they are not jointly pivotal; above 0 they are. Deviation D2 leaves the
    half-hour incomplete."""
    raw = _raw(tmp_path)
    _cut_mel(raw, "T_MEDP-1", 20)
    summary = _plain(score_plan_window(ROOT, raw, tmp_path / "o", "baseline", FROZEN))
    seimp = summary["groups"]["SEIMPPR23"]
    assert seimp["coverage_passes"] is False
    assert seimp["coverage_passes_frozen_rule"] is False
    run = seimp["main_runs"]["main | enfield_inside"]
    assert run["complete_share"] == "0.0000"
    assert run["incomplete_by_reason"] == {
        "MEL hole, result differs within its bounds": 1
    }
    rows = _rows(tmp_path / "o" / "incomplete_internal.tsv")
    assert {r["reason"].split(":")[0] for r in rows} == {"T_MEDP-1"}
    assert {r["status"] for r in rows} == {"incomplete"}


def test_a_mel_hole_that_changes_nothing_is_scored_from_bounds(
    tmp_path: Path,
) -> None:
    """A London Array unit (lead party F) offers 1 MW with a MEL hole:
    0 to 0.5 MWh, which moves no comparison with R = 50 MWh. The half-hour
    is scored under deviation D2 and fails only under the frozen rule."""
    raw = _raw(tmp_path)
    _unit(raw, "T_LARYW-1", mel=100, offer=1, accepted=0)
    _cut_mel(raw, "T_LARYW-1", 100)
    reference = raw / "reference" / "bmunits.jsonl"
    rows = [json.loads(line) for line in reference.read_text().splitlines()]
    _write(reference, [*rows, {"elexonBmUnit": "T_LARYW-1", "leadPartyName": "F"}])
    out = tmp_path / "o"
    summary = _plain(score_plan_window(ROOT, raw, out, "baseline", FROZEN))
    seimp = summary["groups"]["SEIMPPR23"]
    assert seimp["coverage_passes"] is True
    assert seimp["coverage_passes_frozen_rule"] is False
    run = seimp["main_runs"]["main | enfield_inside"]
    assert run["bounded_mel_hole"] == 1
    assert run["complete_share_frozen_rule"] == "0.0000"
    results = _rows(out / "results_internal.tsv")
    main_in = {"group": "SEIMPPR23", "run": "main", "placement": "enfield_inside"}
    assert _share(results, **main_in, metric="primary V0")["share"] == "1.0000"
    listed = _rows(out / "incomplete_internal.tsv")
    assert {r["status"] for r in listed} == {"bounded"}


def test_refuses_the_running_confirmatory_window_and_the_method_window(
    tmp_path: Path,
) -> None:
    raw = _raw(tmp_path)
    running = DateWindow("confirmatory", date(2026, 11, 6), date(2027, 3, 31))
    policy = AccessPolicy(FreezeState(True, "v1.0-freeze", True), METHOD, running)
    with pytest.raises(AccessError):
        score_plan_window(ROOT, raw, tmp_path / "o", "confirmatory", policy)
    with pytest.raises(ScoringError):
        score_plan_window(ROOT, raw, tmp_path / "o", "method_development", FROZEN)
    unfrozen = AccessPolicy(FreezeState(True, "v1.0-freeze", False), METHOD, None)
    with pytest.raises(AccessError):
        score_plan_window(ROOT, raw, tmp_path / "o", "baseline", unfrozen)


def test_degraded_modes_name_mdo_only_before_it_began() -> None:
    before = DateWindow("baseline", date(2025, 11, 6), date(2026, 3, 31))
    after = DateWindow("confirmatory", date(2026, 11, 6), date(2027, 3, 31))
    assert "mdo" in degraded_modes(before)
    assert "mdo" not in degraded_modes(after)
    assert "daily_cross_check" in degraded_modes(after)


def test_main_prints_summary_and_headline(tmp_path: Path) -> None:
    raw = _raw(tmp_path)
    out = io.StringIO()
    argv = ["--window", "baseline", "--raw", str(raw), "--out", str(tmp_path / "o")]
    assert main(argv, ROOT, out, FROZEN, check_code=lambda _: None) == 0
    text = out.getvalue()
    assert '"format_version": 1' in text
    assert "SEIMPPR23\tenfield_inside\tprimary V0\t1.0000 [1.0000, 1.0000]" in text


def test_the_seimp_cross_check_rescored_over_cost_days(tmp_path: Path) -> None:
    """SEIMP has a cost above zero on 10 December 2025, the near-limit day,
    and on 11 December; zero on 12 December. So the one near-limit
    half-hour falls on a cost day, one cost day has no near-limit
    half-hour, and every SEIMPPR23 share is repeated over cost days."""
    raw = _raw(tmp_path)
    costs = [
        {"Constraint Group": "SEIMP", "Daily Cost GBP": c, "Settlement Date": d}
        for d, c in (("2025-12-10", 5000), ("2025-12-11", "12.37"), ("2025-12-12", 0.0))
    ]
    _write(raw / "thermal_costs" / "SEIMP" / "2025-11-06.jsonl", costs)
    out = tmp_path / "o"
    summary = _plain(score_plan_window(ROOT, raw, out, "baseline", FROZEN))
    check = summary["daily_cross_check"]
    assert check["label"] == "PROVISIONAL: GROUP MAPPING"
    assert check["days_cost_above_zero"] == 2
    assert check["near_limit_on_cost_days"] == 1
    assert check["share_on_cost_days"] == "1.0000"
    assert check["cost_days_without_near_limit"] == 1
    assert "daily_cross_check" not in summary["degraded_modes"]
    rows = _rows(out / "results_internal.tsv")
    label = "SEIMPPR23 | SEIMP cost days (PROVISIONAL: GROUP MAPPING)"
    got = _share(
        rows, group=label, run="main", placement="enfield_inside", metric="primary V0"
    )
    assert (got["share"], got["denominator"]) == ("1.0000", "1")


def test_cost_days_refuse_another_group_and_days_outside(tmp_path: Path) -> None:
    window = DateWindow("baseline", date(2025, 11, 6), date(2026, 3, 31))
    folder = tmp_path / "thermal_costs" / "SEIMP"
    assert read_cost_days(tmp_path, "SEIMP", window) is None
    row = {
        "Constraint Group": "ESTEX",
        "Daily Cost GBP": 1,
        "Settlement Date": "2025-12-01",
    }
    _write(folder / "a.jsonl", [row])
    with pytest.raises(ScoringError):
        read_cost_days(tmp_path, "SEIMP", window)
    late = {**row, "Constraint Group": "SEIMP", "Settlement Date": "2026-04-01"}
    _write(folder / "a.jsonl", [late])
    with pytest.raises(ScoringError):
        read_cost_days(tmp_path, "SEIMP", window)
    twice = [{**late, "Settlement Date": "2025-12-01"}] * 2
    _write(folder / "a.jsonl", twice)
    got = read_cost_days(tmp_path, "SEIMP", window)
    assert got is not None
    assert got.days_with_more_than_one_row == 1


def test_the_run_pins_every_input_file(tmp_path: Path) -> None:
    """CODING §5.6, PIPELINE_RULES §7: each file is checked against its meta
    record before any is read, and the summary carries one hash over all."""
    raw = _raw(tmp_path)
    saved = sorted(raw.rglob("*.jsonl"))
    out = tmp_path / "o"
    summary = _plain(score_plan_window(ROOT, raw, out, "baseline", FROZEN))
    pinned = summary["inputs"]
    assert pinned["files"] == len(saved)
    assert len(pinned["sha256"]) == 64
    with (out / "inputs_manifest.tsv").open(encoding="utf-8", newline="") as handle:
        listed = list(csv.DictReader(handle, delimiter="\t"))
    assert [r["path"] for r in listed] == [p.relative_to(raw).as_posix() for p in saved]

    first = saved[0]
    first.write_text(first.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ScoringError, match="do not match the SHA-256"):
        score_plan_window(ROOT, raw, tmp_path / "o2", "baseline", FROZEN)
    meta_path(first).unlink()
    with pytest.raises(ScoringError, match="no meta record"):
        verify_inputs(raw)
    with pytest.raises(ScoringError, match="no saved files"):
        verify_inputs(tmp_path / "empty")


def test_the_input_hash_ignores_download_times(tmp_path: Path) -> None:
    raw = _raw(tmp_path)
    before = inputs_summary(verify_inputs(raw))
    for meta in raw.rglob("*.meta.json"):
        record = json.loads(meta.read_text(encoding="utf-8"))
        record["fetched_at"] = "2027-04-01T09:00:00+00:00"
        meta.write_text(json.dumps(record), encoding="utf-8")
    assert inputs_summary(verify_inputs(raw)) == before


def test_scoring_refuses_code_that_differs_from_its_commit(tmp_path: Path) -> None:
    git = shutil.which("git")
    assert git is not None
    repo = tmp_path / "repo"
    repo.mkdir()

    def call(*args: str) -> None:
        subprocess.run([git, *args], cwd=repo, check=True, capture_output=True)

    call("init", "-q")
    (repo / "a.py").write_text("x = 1\n", encoding="utf-8")
    call("add", "a.py")
    call("-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qm", "a")
    require_committed(repo)
    (repo / "untracked.txt").write_text("data\n", encoding="utf-8")
    require_committed(repo)
    (repo / "a.py").write_text("x = 2\n", encoding="utf-8")
    with pytest.raises(ScoringError, match="differ from the commit"):
        require_committed(repo)
    with pytest.raises(ScoringError, match="differ from the commit"):
        main(["--window", "baseline"], repo, io.StringIO(), FROZEN)


# --- Deviation D3: an adopted battery's MDO gap is bounded ----------------------


def _adopt_without_mdo(raw: Path, unit: str) -> None:
    """An MDB, published a day ahead, adopts the unit (PLAN §5.6); no MDO
    is saved, so it has no MDO at gate closure."""
    mdb = {
        **_span(T0 - timedelta(hours=2), T1, -40.0),
        "dataset": "MDB",
        "bmUnit": unit,
        "publishTime": _z(T0 - timedelta(days=1)),
        "serialNumber": "1",
    }
    _write(raw / "bmrs" / "MDB" / unit / "2025-12-01.jsonl", [mdb])


def test_an_mdo_gap_that_could_change_a_result_stays_incomplete(
    tmp_path: Path,
) -> None:
    """Kemsley's battery offers 50 MWh; with its MDO unknown its V1 energy
    lies between 0 and 50 MWh. At 0 Alpha is pivotal under V1, at 50 it is
    not, so deviation D3 leaves the half-hour incomplete."""
    raw = _raw(tmp_path)
    _adopt_without_mdo(raw, "T_KEMB-1")
    summary = _plain(score_plan_window(ROOT, raw, tmp_path / "o", "baseline", FROZEN))
    run = summary["groups"]["SEIMPPR23"]["main_runs"]["main | enfield_inside"]
    assert run["complete_share"] == "0.0000"
    assert run["incomplete_by_reason"] == {
        "MDO gap, result differs within its bounds": 1
    }


def test_an_mdo_gap_that_changes_nothing_is_scored_from_bounds(
    tmp_path: Path,
) -> None:
    """Richborough's battery (lead party G) offers 1 MW with no MDO at gate
    closure: 0 to 0.5 MWh in V1, which moves no comparison with R = 50 MWh.
    The half-hour is scored under D3 and fails only under the frozen rule."""
    raw = _raw(tmp_path)
    _unit(raw, "T_RICHB-1", mel=50, offer=1, accepted=0)
    _adopt_without_mdo(raw, "T_RICHB-1")
    reference = raw / "reference" / "bmunits.jsonl"
    rows = [json.loads(line) for line in reference.read_text().splitlines()]
    _write(reference, [*rows, {"elexonBmUnit": "T_RICHB-1", "leadPartyName": "G"}])
    out = tmp_path / "o"
    summary = _plain(score_plan_window(ROOT, raw, out, "baseline", FROZEN))
    seimp = summary["groups"]["SEIMPPR23"]
    assert seimp["coverage_passes"] is True
    assert seimp["coverage_passes_frozen_rule"] is False
    listed = _rows(out / "incomplete_internal.tsv")
    assert {r["status"] for r in listed} == {"bounded"}
    assert all("MDO missing after adoption" in r["reason"] for r in listed)
    assert "bounded_mdo_gap" not in seimp["main_runs"]["main | enfield_inside"]


def test_d3_is_counted_apart_only_in_windows_with_mdo() -> None:
    from cmpd.pivotality import PeriodScore, Status
    from cmpd.scoring import bounded_mdo_gap

    def score(reasons: tuple[str, ...]) -> PeriodScore:
        return PeriodScore(T0, T0.date(), Status.SCORED, "", False, (), True, reasons)

    scores = [score(("MDO missing after adoption",)), score(("MEL gap from 10:00",))]
    assert bounded_mdo_gap(scores) == 1
