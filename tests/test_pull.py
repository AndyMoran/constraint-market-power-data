"""Tests for the method-window pull (PLAN §5.7 step 7)."""

from __future__ import annotations

import csv
import io
import json
import shutil
import subprocess
import urllib.parse
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from cmpd.access import (
    BMRS_BOD,
    CONSTRAINT_BREAKDOWN_2026_27,
    AccessError,
    AccessPolicy,
    BmrsRows,
    BmrsUnits,
    DateWindow,
    DayValueRows,
    FreezeState,
    Response,
    Transport,
    ValueReadBeforeFreeze,
    ValueRows,
)
from cmpd.pull import (
    CONFIG,
    HAND_TABLE,
    OUT_DIR,
    REFERENCE_PATH,
    THERMAL_COSTS_FOLDER,
    AuditUnit,
    Job,
    UnitRole,
    audit_units,
    breakdown_jobs,
    classify,
    daily_cross_check_group,
    fuel_unstated,
    main,
    month_spans,
    plan_jobs,
    plan_relief_jobs,
    plan_window,
    read_audit_units,
    relief_side_units,
    run,
    thermal_cost_jobs,
)

ROOT = Path(__file__).resolve().parents[1]
WINTER_2024 = DateWindow("method_development", date(2024, 11, 6), date(2025, 3, 31))
OPEN = AccessPolicy(FreezeState(False, "v1.0-freeze", False), WINTER_2024)
CLOSED = AccessPolicy(FreezeState(False, "v1.0-freeze", False), None)
CROYDON = AuditUnit("E_CROYD-2", UnitRole.GAS, "inside")
KEMSLEY = AuditUnit("T_KEMB-1", UnitRole.BATTERY, "inside")


@pytest.mark.parametrize(
    ("plant_type", "role"),
    [
        ("CCGT;Reactive Compensation", UnitRole.GAS),
        ("Gas turbine (OCGT)", UnitRole.GAS),
        ("Energy Storage System", UnitRole.BATTERY),
        ("Demand;ESS;PV", UnitRole.BATTERY),
        ("ESS;PV", UnitRole.BATTERY),
        ("Energy Storage System;Gas Reciprocating", UnitRole.MIXED),
        ("?", UnitRole.UNTYPED),
        ("", UnitRole.UNTYPED),
        ("Wind Offshore", UnitRole.OTHER),
        ("Oil & AGT", UnitRole.OTHER),
        ("Biomass", UnitRole.OTHER),
        ("Batteries", UnitRole.BATTERY),
        ("Stored Energy", UnitRole.BATTERY),
        ("Thermal", UnitRole.OTHER),
        ("Demand;Hydrogen", UnitRole.OTHER),
        ("Nuclear", UnitRole.OTHER),
    ],
)
def test_classify_reads_the_register_plant_type(
    plant_type: str, role: UnitRole
) -> None:
    assert classify(plant_type) is role


def test_audit_units_keep_inside_and_unassigned_units_only() -> None:
    rows = [
        {"bmu_id": "A", "seimppr23_side": "inside", "register_plant_type": "CCGT"},
        {"bmu_id": "B", "seimppr23_side": "outside", "register_plant_type": "CCGT"},
        {"bmu_id": "C", "seimppr23_side": "unassigned", "register_plant_type": "CCGT"},
        {"bmu_id": "D", "seimppr23_side": "inside", "register_plant_type": "Wind"},
    ]
    assert [u.bm_unit for u in audit_units(rows)] == ["A", "C"]


def test_repository_hand_table_gives_the_prediction_facts() -> None:
    """12 gas units inside plus Enfield, 20 batteries, 6 mixed, Hutton untyped."""
    units = read_audit_units(ROOT / HAND_TABLE)
    counts: dict[tuple[UnitRole, str], int] = {}
    for unit in units:
        counts[(unit.role, unit.side)] = counts.get((unit.role, unit.side), 0) + 1
    assert counts == {
        (UnitRole.GAS, "inside"): 12,
        (UnitRole.GAS, "unassigned"): 1,
        (UnitRole.BATTERY, "inside"): 20,
        (UnitRole.MIXED, "inside"): 6,
        (UnitRole.UNTYPED, "inside"): 1,
    }
    assert next(u for u in units if u.side == "unassigned").bm_unit == "T_EECL-1"


def test_month_spans_cover_the_window_by_calendar_month() -> None:
    spans = month_spans(date(2024, 11, 6), date(2025, 3, 31))
    assert spans[0] == (date(2024, 11, 6), date(2024, 11, 30))
    assert spans[-1] == (date(2025, 3, 1), date(2025, 3, 31))
    assert len(spans) == 5
    with pytest.raises(ValueError, match="before"):
        month_spans(date(2025, 1, 2), date(2025, 1, 1))


def test_plan_jobs_asks_for_every_dataset_and_mnzt_for_gas_only() -> None:
    jobs = plan_jobs(
        date(2024, 11, 6), date(2024, 12, 2), ["SEIMPPR23"], [CROYDON, KEMSLEY]
    )
    flows = [j for j in jobs if isinstance(j.request, ValueRows)]
    assert len(flows) == 2
    bmrs = [j.request for j in jobs if isinstance(j.request, BmrsRows)]
    assert len(bmrs) == 4 * 2 * 2 + 1
    mnzt = [r for r in bmrs if r.schema.name == "MNZT"]
    assert [r.bm_units for r in mnzt] == [("E_CROYD-2",)]
    assert len({j.path for j in jobs}) == len(jobs)
    breakdown = [j for j in jobs if j.path.parts[0] == "constraint_breakdown"]
    assert len(breakdown) == 1


def test_plan_jobs_leaves_out_the_breakdown_outside_its_files() -> None:
    for first, last in (
        (date(2025, 11, 6), date(2025, 11, 30)),  # 2025-26: no file in the table
        (date(2025, 3, 6), date(2025, 4, 30)),  # across two files
    ):
        jobs = plan_jobs(first, last, [], [CROYDON])
        assert not [j for j in jobs if j.path.parts[0] == "constraint_breakdown"]


def test_breakdown_jobs_read_the_confirmatory_windows_file() -> None:
    (job,) = breakdown_jobs(date(2026, 11, 6), date(2027, 3, 31))
    assert isinstance(job.request, DayValueRows)
    assert job.request.schema is CONSTRAINT_BREAKDOWN_2026_27
    assert job.path == Path("constraint_breakdown") / "2026-11-06.jsonl"


def test_relief_jobs_add_the_audit_inputs_only_when_asked() -> None:
    first, last = date(2026, 11, 6), date(2027, 3, 31)
    plain = plan_relief_jobs(first, last, GROUPS, ["E_A-1"])
    audit = plan_relief_jobs(first, last, GROUPS, ["E_A-1"], audit_gas=["T_G-1"])
    added = {j.path for j in audit} - {j.path for j in plain}
    assert added == {
        Path("bmrs") / "MNZT" / "T_G-1.jsonl",
        Path("constraint_breakdown") / "2026-11-06.jsonl",
    }


def _transport(calls: list[str]) -> object:
    def send(url: str, timeout_s: float) -> Response:
        calls.append(url)
        if "bmrs" in url:
            return Response(
                200, json.dumps({"data": [{"bmUnit": "E_CROYD-2"}]}).encode()
            )
        if "748557ef" in url:  # the Constraint Breakdown file
            day = {"Date": "2024-11-06", "Voltage constraints cost": 0}
            fields = [{"id": "Date"}, {"id": "Voltage constraints cost"}]
            body = {"success": True, "result": {"fields": fields, "records": [day]}}
            return Response(200, json.dumps(body).encode())
        reply = {
            "success": True,
            "result": {
                "fields": [{"id": "Flow_MW"}],
                "records": [{"Flow_MW": 2.0}, {"Flow_MW": 1.0}],
            },
        }
        return Response(200, json.dumps(reply).encode())

    return send


def _now() -> datetime:
    return datetime(2026, 12, 3, tzinfo=UTC)


def test_run_writes_sorted_rows_and_a_meta_file_then_skips_on_rerun(
    tmp_path: Path,
) -> None:
    jobs = plan_jobs(date(2024, 11, 6), date(2024, 11, 30), ["SEIMPPR23"], [CROYDON])
    calls: list[str] = []
    first = run(jobs, OPEN, tmp_path, _transport(calls), lambda s: None, _now)  # type: ignore[arg-type]
    assert (first.fetched, first.skipped) == (len(jobs), 0)
    flows = tmp_path / "flows" / "SEIMPPR23" / "2024-11-06.jsonl"
    assert flows.read_text(encoding="utf-8").splitlines() == [
        '{"Flow_MW": 1.0}',
        '{"Flow_MW": 2.0}',
    ]
    meta = json.loads(
        (flows.parent / "2024-11-06.meta.json").read_text(encoding="utf-8")
    )
    assert meta["rows"] == 2
    assert meta["format_version"] == 1
    assert meta["fetched_at"] == "2026-12-03T00:00:00+00:00"
    assert not list(tmp_path.rglob("*.partial"))
    bod = urllib.parse.urlparse(next(c for c in calls if "/datasets/BOD/" in c)).query
    assert ("bmUnit", "E_CROYD-2") in urllib.parse.parse_qsl(bod)
    second = run(jobs, OPEN, tmp_path, _transport(calls), lambda s: None, _now)  # type: ignore[arg-type]
    assert (second.fetched, second.skipped) == (0, len(jobs))


def test_run_refetches_a_request_whose_meta_file_is_missing(tmp_path: Path) -> None:
    jobs = plan_jobs(date(2024, 11, 6), date(2024, 11, 30), [], [CROYDON])
    run(jobs, OPEN, tmp_path, _transport([]), lambda s: None, _now)  # type: ignore[arg-type]
    (tmp_path / "bmrs" / "BOD" / "E_CROYD-2" / "2024-11-06.meta.json").unlink()
    again = run(jobs, OPEN, tmp_path, _transport([]), lambda s: None, _now)  # type: ignore[arg-type]
    assert again.fetched == 1


def test_run_refuses_values_when_the_window_is_closed(tmp_path: Path) -> None:
    job = plan_jobs(date(2024, 11, 6), date(2024, 11, 30), [], [CROYDON])[0]
    assert isinstance(job.request, BmrsRows)
    assert job.request.schema is BMRS_BOD
    with pytest.raises(ValueReadBeforeFreeze):
        run([job], CLOSED, tmp_path, _transport([]), lambda s: None, _now)  # type: ignore[arg-type]
    assert not any(tmp_path.iterdir())


def test_main_refuses_to_start_without_an_open_window(tmp_path: Path) -> None:
    git = shutil.which("git")
    assert git is not None
    subprocess.run([git, "init", "-q", str(tmp_path)], check=True)
    config = tmp_path / "config"
    config.mkdir()
    text = (ROOT / "config" / "preregistration.yaml").read_text(encoding="utf-8")
    (config / "preregistration.yaml").write_text(
        text.replace("  enabled: true", "  enabled: false", 1), encoding="utf-8"
    )
    with pytest.raises(AccessError, match="not enabled"):
        main(["method-window"], repo_root=tmp_path, out=io.StringIO())


# --- Relief-side pull ----------------------------------------------------------

GROUPS = ("SEIMPPR23", "FLOWSTH")


def test_relief_side_units_cover_both_groups_and_the_unassigned() -> None:
    units = relief_side_units(ROOT / CONFIG, ROOT, GROUPS)
    assert list(units) == sorted(set(units))
    assert "T_EECL-1" in units  # Enfield, bracketed, unassigned for SEIMPPR23
    assert "T_DAMC-1" in units
    assert "E_ABERDARE" in units  # FLOWSTH's relief side only


def test_plan_relief_jobs_method_window_has_no_declarations() -> None:
    jobs = plan_relief_jobs(date(2024, 11, 6), date(2025, 3, 31), GROUPS, ["T_A-1"])
    names = [
        j.path.parts[0] if j.path.parts[0] != "bmrs" else j.path.parts[1] for j in jobs
    ]
    assert names.count("flows") == 2 * 5
    assert {"BOD", "BOALF", "PN", "MELS"} <= set(names)
    assert "MDO" not in names
    assert jobs[-1] == Job(REFERENCE_PATH, BmrsUnits())


def test_plan_relief_jobs_declarations_run_from_june_2026() -> None:
    jobs = plan_relief_jobs(date(2026, 11, 6), date(2027, 3, 31), GROUPS, ["T_A-1"])
    mdo = [j for j in jobs if j.path.parts[:2] == ("bmrs", "MDO")]
    assert mdo[0].path.name == "2026-06-25.jsonl"
    assert len(mdo) == 10  # June 2026 to March 2027
    first = mdo[0].request
    assert isinstance(first, BmrsRows)
    assert first.first == date(2026, 6, 25)


def test_thermal_cost_jobs_one_per_financial_year_file() -> None:
    assert thermal_cost_jobs(date(2025, 11, 6), date(2026, 3, 31), None) == ()
    baseline = thermal_cost_jobs(date(2025, 11, 6), date(2026, 3, 31), "SEIMP")
    assert [j.path for j in baseline] == [
        THERMAL_COSTS_FOLDER / "SEIMP" / "2025-11-06.jsonl"
    ]
    request = baseline[0].request
    assert isinstance(request, ValueRows)
    assert (request.first, request.last) == (date(2025, 11, 6), date(2026, 3, 31))
    across = thermal_cost_jobs(date(2026, 3, 1), date(2026, 4, 30), "SEIMP")
    assert [j.path.name for j in across] == ["2026-03-01.jsonl", "2026-04-01.jsonl"]


def test_plan_relief_jobs_add_the_cross_check_group() -> None:
    group = daily_cross_check_group(ROOT / CONFIG)
    assert group == "SEIMP"
    jobs = plan_relief_jobs(
        date(2025, 11, 6), date(2026, 3, 31), GROUPS, ["T_A-1"], cost_group=group
    )
    costs = [j for j in jobs if j.path.parts[0] == THERMAL_COSTS_FOLDER.name]
    assert len(costs) == 1
    assert jobs[-1] == Job(REFERENCE_PATH, BmrsUnits())


def test_plan_relief_jobs_need_sorted_units() -> None:
    with pytest.raises(ValueError, match="sorted"):
        plan_relief_jobs(date(2024, 11, 6), date(2024, 11, 30), GROUPS, ["B", "A"])


def test_plan_window_by_name() -> None:
    assert plan_window(ROOT / CONFIG, ROOT, "baseline") == DateWindow(
        "baseline", date(2025, 11, 6), date(2026, 3, 31)
    )
    assert plan_window(ROOT / CONFIG, ROOT, "method_development").first == date(
        2024, 11, 6
    )
    with pytest.raises(AccessError, match="no window named"):
        plan_window(ROOT / CONFIG, ROOT, "summer")


def _repo(tmp_path: Path, method_last: str) -> Path:
    git = shutil.which("git")
    assert git is not None
    subprocess.run([git, "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "config").mkdir()
    text = (ROOT / CONFIG).read_text(encoding="utf-8")
    text = text.replace("last: 2025-03-31", f"last: {method_last}", 1)
    (tmp_path / CONFIG).write_text(text, encoding="utf-8")
    shutil.copytree(ROOT / "data" / "reference", tmp_path / "data" / "reference")
    return tmp_path


LINK_UNITS = [
    {"elexonBmUnit": f"I_X{link[:3]}-{n}", "interconnectorId": link}
    for link in ("BRITNED", "ELECLINK", "FRANCE", "GREENLINK", "IFA2", "NEMOLINK")
    for n in (1, 2)
] + [{"elexonBmUnit": "I_XVIK-1", "interconnectorId": "VIKINGLINK"}]


def _empty(calls: list[str]) -> Transport:
    def send(url: str, timeout_s: float) -> Response:
        calls.append(url)
        if "/reference/bmunits" in url:
            return Response(200, json.dumps({"data": LINK_UNITS}).encode())
        if "bmrs" in url:
            return Response(200, json.dumps({"data": []}).encode())
        body = {"success": True, "result": {"fields": [], "records": []}}
        return Response(200, json.dumps(body).encode())

    return send


def test_main_relief_side_states_its_scope_and_pulls(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "2024-11-06")
    out = io.StringIO()
    calls: list[str] = []
    assert (
        main(
            ["relief-side", "--window", "method_development"],
            repo_root=repo,
            transport=_empty(calls),
            out=out,
        )
        == 0
    )
    lines = out.getvalue().splitlines()
    assert lines[0].startswith("method_development 2024-11-06 to 2024-11-06: ")
    assert "12 interconnector units on 6 links (BRITNED, ELECLINK, FRANCE, " in lines[0]
    # The BM unit list is fetched first, on its own.
    assert "/reference/bmunits" in calls[0]
    assert lines[1].startswith(f"fetched {len(calls) - 1}, already saved 1;")
    assert not any("I_XVIK" in c for c in calls)
    assert sum("I_XFRA-1&bmUnit=I_XFRA-2" in c for c in calls) == 4
    assert (repo / OUT_DIR / REFERENCE_PATH).exists()


def test_main_relief_side_refuses_the_baseline_before_the_freeze(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path, "2024-11-06")
    with pytest.raises(AccessError, match="before the freeze"):
        main(
            ["relief-side", "--window", "baseline"],
            repo_root=repo,
            transport=_empty([]),
            out=io.StringIO(),
        )


def test_plan_relief_jobs_fetch_each_link_in_batches() -> None:
    units = tuple(f"I_IFD-{i:03d}" for i in range(60))
    jobs = plan_relief_jobs(
        date(2024, 11, 6), date(2024, 12, 31), GROUPS, [], {"FRANCE": units}
    )
    linked = [j for j in jobs if "_links" in j.path.parts]
    # Two batches (50 and 10), two months, four datasets.
    assert len(linked) == 2 * 2 * 4
    first = linked[0]
    assert isinstance(first.request, BmrsRows)
    assert first.request.bm_units == units[:50]
    assert first.path.parts[:3] == ("bmrs", "BOD", "_links")
    assert first.path.parts[3].startswith("FRANCE-")


def test_flowsth_hand_table_carries_register_plant_types() -> None:
    """PLAN v2.1.24: every FLOWSTH relief-side or unassigned unit has a type
    column, filled from the register entries Gate 0 linked (F)."""
    path = ROOT / "data" / "reference" / "bmu_hand_table_flowsth.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        rows = {r["bmu_id"]: r for r in csv.DictReader(handle)}
    wanted = [r for r in rows.values() if r["flowsth_side"] in {"south", "unassigned"}]
    assert len(wanted) == 196
    assert all(r["plant_type_source"] for r in wanted)
    roles = {u: classify(r["register_plant_type"]) for u, r in rows.items()}
    assert roles["T_PEMB-11"] is UnitRole.GAS
    assert roles["T_HOWCO-5"] is UnitRole.OTHER
    assert roles["T_SUTBS-1"] is UnitRole.UNTYPED
    assert roles["T_TEBWS-1"] is UnitRole.UNTYPED
    assert roles["E_BROFB-1"] is UnitRole.BATTERY
    assert roles["E_DOLLB-1"] is UnitRole.BATTERY


@pytest.mark.parametrize(
    ("plant_type", "unstated"),
    [
        ("Oil & AGT", True),
        ("CHP (Combined Heat and Power)", True),
        ("CHP", True),
        ("Thermal", True),
        ("CCGT", False),  # gas already
        ("Energy Storage System;CHP", False),  # storage: a battery
        ("Wind Offshore", False),
        ("?", False),
    ],
)
def test_fuel_unstated(plant_type: str, unstated: bool) -> None:
    assert fuel_unstated(plant_type) is unstated
