"""Tests for the method-window pull (PLAN §5.7 step 7)."""

from __future__ import annotations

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
    AccessError,
    AccessPolicy,
    BmrsRows,
    DateWindow,
    FreezeState,
    Response,
    ValueReadBeforeFreeze,
    ValueRows,
)
from cmpd.pull import (
    HAND_TABLE,
    AuditUnit,
    UnitRole,
    audit_units,
    classify,
    main,
    month_spans,
    plan_jobs,
    read_audit_units,
    run,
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


def test_plan_jobs_leaves_out_the_breakdown_outside_its_file() -> None:
    jobs = plan_jobs(date(2026, 11, 6), date(2026, 11, 30), [], [CROYDON])
    assert not [j for j in jobs if j.path.parts[0] == "constraint_breakdown"]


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
