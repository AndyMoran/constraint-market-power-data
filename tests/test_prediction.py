"""Tests for the comparison with the event audit's second prediction (PLAN §5.7)."""

from __future__ import annotations

import io
import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from cmpd.prediction import (
    PREDICTION,
    PredictionError,
    Row,
    compare,
    derive_counts,
    main,
    public_rows,
    read_prediction,
    sheaf_fleet,
)

ROOT = Path(__file__).resolve().parents[1]


def test_derived_counts_match_the_figures_plan_records() -> None:
    """PLAN §5.7 step 8: 194 events (48 to 915), 6 headline (0 to 106),
    9 pooled (0 to 149)."""
    counts = derive_counts(read_prediction(ROOT / PREDICTION))
    got = {
        s: {k: round(v) for k, v in counts[s].items()}
        for s in ("low_event", "central", "high_event")
    }
    assert got["central"] == {
        "near_limit": 240,
        "events_t_p": 194,
        "unexplained_headline": 6,
        "unexplained_pooled": 9,
    }
    assert got["low_event"]["events_t_p"] == 48
    assert got["high_event"]["events_t_p"] == 915
    assert (
        got["low_event"]["unexplained_headline"],
        got["high_event"]["unexplained_headline"],
    ) == (0, 106)
    assert (
        got["low_event"]["unexplained_pooled"],
        got["high_event"]["unexplained_pooled"],
    ) == (0, 149)


def test_position_against_the_interval() -> None:
    assert Row("r", "f", 1, 2, 3, 0.5).position == "below"
    assert Row("r", "f", 1, 2, 3, 1.0).position == "inside"
    assert Row("r", "f", 1, 2, 3, 3.5).position == "above"
    assert Row("r", "f", 1, 2, 3, None).position == "not_observed"


def _summary(run: str, events: int = 100) -> dict[str, Any]:
    tests = {
        t: {"ruled_out": n, "not_ruled_out": events - n, "cannot_be_tested": 0}
        for t, n in (("E1", 70), ("E2", 10), ("E3", 15), ("E4", 35), ("E4_whole", 30))
    }
    return {
        "run": run,
        "near_limit": 250,
        "events_t_p": events,
        "unexplained_headline": 3,
        "unexplained_pooled": 200,
        "tests_any_battery": tests,
        "E7": {"events_on_marked_days": 90},
        "reported_beside": {"gas_energy_below_tolerance": 2},
    }


def test_compare_places_each_figure() -> None:
    prediction = read_prediction(ROOT / PREDICTION)
    rows = compare(
        prediction,
        [_summary("primary_enfield_inside"), _summary("primary_enfield_outside")],
    )
    got = {r.figure: r for r in rows if r.run == "primary_enfield_inside"}
    assert got["events_t_p"].position == "inside"
    assert got["unexplained_pooled"].position == "above"
    assert got["E2_ruled_out_share"].observed == 0.10
    assert got["E2_ruled_out_share"].position == "below"
    assert got["E7_share_of_events_on_marked_days"].observed == 0.90
    assert got["gas_energy_below_tolerance_per_event"].position == "inside"
    assert len(rows) == 2 * 10


def test_compare_needs_both_enfield_runs() -> None:
    with pytest.raises(PredictionError, match="enfield_outside"):
        compare(
            read_prediction(ROOT / PREDICTION), [_summary("primary_enfield_inside")]
        )


def _write(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def _bod(day: str, period: int, level: float) -> dict[str, object]:
    return {
        "settlementDate": day,
        "settlementPeriod": period,
        "pairId": 1,
        "levelFrom": level,
        "levelTo": level,
        "offer": 80,
        "bid": 70,
    }


def test_sheaf_fleet_reads_when_sheaf_offered(tmp_path: Path) -> None:
    """Sheaf offers nothing on 1 December, then from 3 December period 35."""
    _write(
        tmp_path / "bmrs" / "BOD" / "T_SANDB-1" / "2026-12-01.jsonl",
        [_bod("2026-12-01", 35, 0), _bod("2026-12-03", 35, 120)],
    )
    near = [
        datetime(2026, 12, 1, 17, 0, tzinfo=UTC),  # 1 Dec period 35
        datetime(2026, 12, 3, 17, 0, tzinfo=UTC),  # 3 Dec period 35
    ]
    got = sheaf_fleet(tmp_path, near)
    assert got.first_day_offering == date(2026, 12, 3)
    assert (got.near_limit_half_hours, got.near_limit_half_hours_offering) == (2, 1)


def test_main_writes_the_table_and_the_sheaf_line(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    _write(
        raw / "flows" / "SEIMPPR23" / "2026-12-01.jsonl",
        [
            {
                "Constraint Group": "SEIMPPR23",
                "Date_ Time GMT_BST": "2026-12-03T17:00:00",
                "Flow_MW": 990,
                "Limit_MW": 1000,
            }
        ],
    )
    _write(
        raw / "bmrs" / "BOD" / "T_SANDB-1" / "2026-12-01.jsonl",
        [_bod("2026-12-03", 35, 120)],
    )
    audit = tmp_path / "audit"
    audit.mkdir()
    (audit / "summary.json").write_text(
        json.dumps(
            [_summary("primary_enfield_inside"), _summary("primary_enfield_outside")]
        ),
        encoding="utf-8",
    )
    out = io.StringIO()
    assert main(["--raw", str(raw), "--audit", str(audit)], ROOT, out) == 0
    result = json.loads((audit / "prediction_check.json").read_text(encoding="utf-8"))
    assert result["sheaf"]["first_day_offering"] == "2026-12-03"
    assert result["sheaf"]["near_limit_half_hours_offering"] == 1
    table = (audit / "prediction_check.tsv").read_text(encoding="utf-8").splitlines()
    assert table[0].split("\t")[-1] == "position"
    assert len(table) == 1 + 20
    assert result["public"].startswith("not written")
    assert not (audit / "prediction_check_public.tsv").exists()
    public = ["run\tcount\tvalue\twithheld_because"]
    for run in ("primary_enfield_inside", "primary_enfield_outside"):
        public += [
            f"{run}\tnear_limit\t250\t",
            f"{run}\tevents t_p\t100\t",
            f"{run}\theadline ruled_out t_p\t\tfewer than 3 gas portfolios",
        ]
    (audit / "counts_public.tsv").write_text("\n".join(public) + "\n", "utf-8")
    assert main(["--raw", str(raw), "--audit", str(audit)], ROOT, io.StringIO()) == 0
    lines = (audit / "prediction_check_public.tsv").read_text("utf-8").splitlines()
    assert lines[0].split("\t")[-1] == "withheld_because"
    rows = {tuple(r.split("\t")[:2]): r.split("\t") for r in lines[1:]}
    assert rows[("primary_enfield_inside", "events_t_p")][5:7] == ["100.000", "inside"]
    assert rows[("primary_enfield_inside", "unexplained_headline")][5:7] == [
        "",
        "withheld",
    ]


def test_public_rows_need_every_count_behind_a_figure() -> None:
    rows = compare(
        read_prediction(ROOT / PREDICTION),
        [_summary("primary_enfield_inside"), _summary("primary_enfield_outside")],
    )
    run = "primary_enfield_inside"
    counts = {(run, "E1 ruled_out t_p"): 70, (run, "events t_p"): None}
    got = {
        r.figure: (r.observed, why)
        for r, why in public_rows(rows, counts)
        if r.run == run
    }
    assert got["E1_ruled_out_share"] == (
        None,
        "withheld in counts_public.tsv (PLAN §10)",
    )
    assert got["gas_energy_below_tolerance_per_event"][0] is None
