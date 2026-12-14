"""Tests for the records-only rehearsal of the MDO join (PLAN §5.3, §5.6)."""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import urllib.parse
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from cmpd.access import AccessError, BmrsRows, DateWindow, Response, Transport
from cmpd.declaration_check import (
    DeclarationCheckError,
    UnitCheck,
    battery_units,
    check_unit,
    check_window,
    group_summary,
    half_hours,
    main,
    plan_declaration_jobs,
    run_check,
)
from cmpd.pull import CONFIG, meta_path

ROOT = Path(__file__).resolve().parents[1]
GATE = timedelta(minutes=60)
# 1 August 2026, 12:00 BST = 11:00 UTC: a half-hour in the partly-seen window.
T0 = datetime(2026, 8, 1, 11, 0, tzinfo=UTC)


def _z(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _row(
    dataset: str, start: datetime, minutes: int, level: float, published: datetime
) -> dict[str, Any]:
    """A declaration row with every field BMRS returns (values invented)."""
    return {
        "dataset": dataset,
        "bmUnit": "E_TEST-1",
        "nationalGridBmUnit": "TEST-1",
        "settlementDate": start.date().isoformat(),
        "settlementPeriod": 1,
        "timeFrom": _z(start),
        "timeTo": _z(start + timedelta(minutes=minutes)),
        "levelFrom": level,
        "levelTo": level,
        "publishTime": _z(published),
        "serialNumber": "1",
    }


def test_check_window_leaves_out_the_last_day_and_refuses_early_windows() -> None:
    assert check_window(ROOT / CONFIG, ROOT, "partly_seen") == DateWindow(
        "partly_seen", date(2026, 6, 25), date(2026, 11, 4)
    )
    with pytest.raises(DeclarationCheckError, match="too soon"):
        check_window(ROOT / CONFIG, ROOT, "baseline")
    with pytest.raises(DeclarationCheckError, match="method window"):
        check_window(ROOT / CONFIG, ROOT, "method_development")


def test_battery_units_are_the_relief_side_batteries_and_hutton() -> None:
    """SEIMPPR23 has 20 batteries by the plan's rule (§5.7), plus Hutton."""
    found = battery_units(ROOT / CONFIG, ROOT)
    assert len(found["SEIMPPR23"]) == 21
    assert "E_ARNKB-2" in found["SEIMPPR23"]
    assert "T_KEMB-1" in found["SEIMPPR23"]
    assert "T_DAMC-1" not in found["SEIMPPR23"]  # gas
    for units in found.values():
        assert list(units) == sorted(set(units))


def test_jobs_cover_mdo_and_mdb_by_month_and_stop_a_day_early() -> None:
    window = check_window(ROOT / CONFIG, ROOT, "partly_seen")
    jobs = plan_declaration_jobs(window, ["E_A-1", "E_B-1"])
    assert len(jobs) == 2 * 2 * 6  # MDO, MDB x units x Jun-Nov months
    assert {j.path.parts[1] for j in jobs} == {"MDO", "MDB"}
    requests = [j.request for j in jobs]
    assert all(isinstance(r, BmrsRows) for r in requests)
    assert min(r.first for r in requests if isinstance(r, BmrsRows)) == date(
        2026, 6, 25
    )
    assert max(r.last for r in requests if isinstance(r, BmrsRows)) == date(2026, 11, 4)


def test_half_hours_follow_uk_days_through_a_clock_change() -> None:
    assert len(list(half_hours(date(2026, 10, 25), date(2026, 10, 25)))) == 50
    assert len(list(half_hours(date(2026, 8, 1), date(2026, 8, 1)))) == 48


def test_check_unit_by_hand() -> None:
    """Adopted by an MDB published 3 hours ahead. Half-hour T0 has an MDO
    published 90 minutes ahead (at gate closure); T0 + 30 min only one 20
    minutes ahead (after gate closure, by its start); T0 + 60 min one
    published 5 minutes late; T0 + 90 min none. A default MDO counts as a
    default, not an adoption, and an exact repeat is counted once."""
    starts = [T0 + timedelta(minutes=30 * i) for i in range(4)]
    early = _row("MDO", T0, 30, 40.0, T0 - timedelta(minutes=90))
    rows: Mapping[str, Sequence[Mapping[str, Any]]] = {
        "MDO": [
            early,
            dict(early),
            _row("MDO", starts[1], 30, 38.0, starts[1] - timedelta(minutes=20)),
            _row("MDO", starts[2], 30, 36.0, starts[2] + timedelta(minutes=5)),
            _row("MDO", T0 - timedelta(days=1), 30, 9999.0, T0 - timedelta(days=2)),
        ],
        "MDB": [_row("MDB", T0, 120, -40.0, T0 - timedelta(hours=3))],
    }
    got = check_unit("E_TEST-1", rows, starts, GATE)
    assert got.adopted_at == T0 - timedelta(hours=3)
    assert [got.statuses[h] for h in starts] == [
        "at_gate_closure",
        "after_gate_closure_by_start",
        "after_start",
        "none",
    ]
    assert (got.repeated_rows, got.default_rows) == (1, 1)
    assert got.lead_minutes == (-5.0, 20.0, 90.0)


def test_half_hours_before_adoption_are_not_checked() -> None:
    rows = {
        "MDO": [_row("MDO", T0, 30, 40.0, T0 - timedelta(minutes=10))],
        "MDB": [],
    }
    got = check_unit("E_TEST-1", rows, [T0 - timedelta(hours=2), T0], GATE)
    assert got.adopted_at == T0 - timedelta(minutes=10)
    assert got.statuses == {}  # adopted after T0's gate closure


def test_a_long_mdo_covers_every_half_hour_it_spans() -> None:
    rows = {"MDO": [_row("MDO", T0, 120, 40.0, T0 - timedelta(hours=2))], "MDB": []}
    starts = [T0 + timedelta(minutes=30 * i) for i in range(5)]
    got = check_unit("E_TEST-1", rows, starts, GATE)
    assert [got.statuses[h] for h in starts] == ["at_gate_closure"] * 4 + ["none"]


def _check(statuses: Mapping[datetime, str]) -> UnitCheck:
    return UnitCheck("E_X-1", 0, 0, 0, 0, 0, T0, statuses, ())


def test_group_share_needs_every_adopted_battery_covered() -> None:
    h1, h2, h3 = T0, T0 + timedelta(minutes=30), T0 + timedelta(minutes=60)
    a = _check({h1: "at_gate_closure", h2: "at_gate_closure"})
    b = _check({h1: "at_gate_closure", h2: "none"})
    got = group_summary([a, b], [h1, h2, h3])
    assert got["half_hours_with_an_adopted_battery"] == 2
    assert got["half_hours_every_adopted_battery_has_mdo_at_gate_closure"] == 1
    assert got["share_every_adopted_battery_covered"] == 0.5
    assert got["below_coverage_minimum"] is True


def _save(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)
    path.write_text(body, encoding="utf-8")
    meta = {
        "rows": len(rows),
        "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        "fetched_at": "2026-12-15T10:00:00+00:00",
    }
    meta_path(path).write_text(json.dumps(meta), encoding="utf-8")


def test_run_check_writes_aggregates_and_an_internal_unit_table(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    early = _row("MDO", T0, 30, 40.0, T0 - timedelta(minutes=90))
    _save(raw / "bmrs" / "MDO" / "T_KEMB-1" / "2026-08-01.jsonl", [early])
    summary = run_check(ROOT, "partly_seen", raw=raw, out=tmp_path / "out")
    seimp = json.loads(json.dumps(summary))["groups"]["SEIMPPR23"]
    assert seimp["batteries_adopted"] == 1
    assert seimp["adopted_battery_half_hours"]["at_gate_closure"] == 1
    assert seimp["mdo_lead_minutes"]["median"] == 90.0
    table = (tmp_path / "out" / "units_internal.tsv").read_text(encoding="utf-8")
    assert "T_KEMB-1" in table
    assert "T_KEMB-1" not in (tmp_path / "out" / "summary.json").read_text(
        encoding="utf-8"
    )


def _frozen_repo(tmp_path: Path) -> Path:
    git = shutil.which("git")
    assert git is not None
    shutil.copytree(ROOT / "config", tmp_path / "config")
    shutil.copytree(ROOT / "data" / "reference", tmp_path / "data" / "reference")
    for args in (
        ["init", "-q"],
        [
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@t",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "x",
        ],
        ["tag", "v1.0-freeze"],
    ):
        subprocess.run([git, *args], cwd=tmp_path, check=True)
    return tmp_path


def _empty(calls: list[str]) -> Transport:
    def send(url: str, timeout_s: float) -> Response:
        calls.append(url)
        return Response(200, json.dumps({"data": []}).encode())

    return send


def test_main_pulls_only_declarations(tmp_path: Path) -> None:
    repo = _frozen_repo(tmp_path)
    calls: list[str] = []
    out = io.StringIO()
    argv = ["pull", "--window", "partly_seen"]
    assert main(argv, repo_root=repo, transport=_empty(calls), out=out) == 0
    assert calls
    assert all(
        "/datasets/MDO/stream" in u or "/datasets/MDB/stream" in u for u in calls
    )
    ends = [
        dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(u).query))["to"]
        for u in calls
    ]
    assert max(ends) == "2026-11-05T00:00Z"  # never into 6 November
    assert "batteries" in out.getvalue()


def test_main_refuses_the_running_confirmatory_window(tmp_path: Path) -> None:
    repo = _frozen_repo(tmp_path)
    with pytest.raises(AccessError, match="refused until"):
        main(["pull", "--window", "confirmatory"], repo_root=repo, transport=_empty([]))
