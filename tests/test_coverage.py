"""Tests for Gate 0 forecast coverage: timestamps and counts only."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import urllib.parse
from collections import Counter
from datetime import date, datetime
from fractions import Fraction
from pathlib import Path

import pytest

from cmpd.access import (
    CONSTRAINT_FLOWS,
    AccessError,
    AccessPolicy,
    FreezeState,
    HalfHourCounts,
    Response,
    parse,
    prepare,
)
from cmpd.coverage import (
    CoverageError,
    NonexistentLocalTime,
    SlotStatus,
    assess,
    count_rows,
    format_report,
    local_slots,
    parse_slot,
    read_min_share,
)
from cmpd.probe import main, month_segments

TIME = "Date_ Time GMT_BST"
NOT_FROZEN = AccessPolicy(FreezeState(False, "v1.0-freeze", False), None)
NINETY_FIVE = Fraction(19, 20)


def _day(day: date) -> Counter[datetime]:
    """One row at every half-hour of a day."""
    return Counter(local_slots(day, day))


# --- Expected half-hours ---------------------------------------------------------


def test_spring_change_day_has_46_half_hours_and_no_one_oclock() -> None:
    """29 March 2026: clocks go from 01:00 GMT to 02:00 BST, so 01:00 and 01:30
    local never occur, and the day has 48 - 2 = 46 half-hours."""
    slots = local_slots(date(2026, 3, 29), date(2026, 3, 29))
    assert sum(slots.values()) == 46
    assert datetime(2026, 3, 29, 1, 0) not in slots
    assert datetime(2026, 3, 29, 1, 30) not in slots


def test_autumn_change_day_repeats_one_oclock() -> None:
    """26 October 2025: 01:00 and 01:30 local occur twice (BST, then GMT), so
    the day has 48 distinct times and 50 half-hours."""
    slots = local_slots(date(2025, 10, 26), date(2025, 10, 26))
    assert len(slots) == 48
    assert sum(slots.values()) == 50
    assert slots[datetime(2025, 10, 26, 1, 0)] == 2
    assert slots[datetime(2025, 10, 26, 1, 30)] == 2


def test_baseline_window_has_7006_half_hours() -> None:
    """6 Nov 2025 to 31 Mar 2026 is 25 + 31 + 31 + 28 + 31 = 146 days. One is
    the spring change, so 146 x 48 - 2 = 7006 half-hours."""
    slots = local_slots(date(2025, 11, 6), date(2026, 3, 31))
    assert sum(slots.values()) == 7006


def test_local_slots_refuses_reversed_days() -> None:
    with pytest.raises(CoverageError):
        local_slots(date(2025, 1, 2), date(2025, 1, 1))


# --- Parsing ---------------------------------------------------------------------


def test_parse_slot_reads_ckan_timestamps() -> None:
    assert parse_slot("2025-11-06T00:30:00") == datetime(2025, 11, 6, 0, 30)


@pytest.mark.parametrize(
    "raw",
    ["2025-11-06T00:15:00", "2025-11-06T00:30:01", "2025-11-06T00:00:00+00:00", "x"],
)
def test_parse_slot_rejects_what_is_not_a_local_half_hour(raw: str) -> None:
    with pytest.raises(CoverageError):
        parse_slot(raw)


def test_count_rows_sums_across_segments_and_rejects_zero() -> None:
    records = [
        {"slot": "2025-01-01T00:00:00", "n_rows": 1},
        {"slot": "2025-01-01T00:00:00", "n_rows": 1},
    ]
    assert count_rows(records) == Counter({datetime(2025, 1, 1): 2})
    with pytest.raises(CoverageError):
        count_rows([{"slot": "2025-01-01T00:00:00", "n_rows": 0}])


# --- Classification --------------------------------------------------------------


def test_complete_day_is_fully_covered() -> None:
    day = date(2025, 1, 15)
    report = assess("G", _day(day), day, day, NINETY_FIVE)
    assert report.half_hours(SlotStatus.COVERED) == 48
    assert report.share == 1
    assert report.passes


def test_missing_and_duplicated_half_hours_are_excluded() -> None:
    """48 half-hours: one with no row, one with two. Covered 46 of 48."""
    day = date(2025, 1, 15)
    rows = _day(day)
    del rows[datetime(2025, 1, 15, 10, 0)]
    rows[datetime(2025, 1, 15, 11, 0)] = 2
    report = assess("G", rows, day, day, NINETY_FIVE)
    assert report.half_hours(SlotStatus.MISSING) == 1
    assert report.half_hours(SlotStatus.DUPLICATED) == 1
    assert report.share == Fraction(46, 48)


@pytest.mark.parametrize("n_rows", [0, 1, 2, 3])
def test_autumn_hour_is_excluded_whatever_its_row_count(n_rows: int) -> None:
    """26 October 2025: 01:00 and 01:30 local stand for two half-hours each.
    Both are excluded at any row count, so covered is 50 - 4 = 46."""
    day = date(2025, 10, 26)
    rows = Counter({k: 1 for k in local_slots(day, day)})
    rows[datetime(2025, 10, 26, 1, 0)] = n_rows
    rows[datetime(2025, 10, 26, 1, 30)] = n_rows
    rows = +rows  # drop zero counts, as a reply would
    report = assess("G", rows, day, day, NINETY_FIVE)
    assert report.half_hours(SlotStatus.AUTUMN_HOUR) == 4
    assert report.half_hours(SlotStatus.COVERED) == 46
    assert report.expected_half_hours == 50


def test_row_at_a_skipped_spring_time_raises() -> None:
    day = date(2026, 3, 29)
    rows = _day(day)
    rows[datetime(2026, 3, 29, 1, 0)] = 1
    with pytest.raises(NonexistentLocalTime):
        assess("G", rows, day, day, NINETY_FIVE)


def test_row_outside_the_days_asked_for_raises() -> None:
    day = date(2025, 1, 15)
    rows = _day(day)
    rows[datetime(2025, 1, 16, 0, 0)] = 1
    with pytest.raises(CoverageError, match="outside"):
        assess("G", rows, day, day, NINETY_FIVE)


@pytest.mark.parametrize(("n_missing", "passes"), [(2, True), (3, False)])
def test_threshold_is_inclusive_and_exact(n_missing: int, passes: bool) -> None:
    """One day of 48 half-hours; 95% of 48 is 45.6. So 46 covered (2 missing)
    passes and 45 covered (3 missing) fails."""
    day = date(2025, 1, 15)
    rows = _day(day)
    for hour in range(n_missing):
        del rows[datetime(2025, 1, 15, hour, 0)]
    report = assess("G", rows, day, day, NINETY_FIVE)
    assert report.passes is passes


# --- Report ----------------------------------------------------------------------


def test_report_lists_absent_days_once_and_other_exclusions_by_slot() -> None:
    first, last = date(2025, 1, 15), date(2025, 1, 16)
    rows = _day(last)
    rows[datetime(2025, 1, 16, 11, 0)] = 2
    report = assess("G", rows, first, last, NINETY_FIVE)
    assert format_report(report) == [
        "group\tG",
        "days\t2025-01-15\t2025-01-16",
        "expected_half_hours\t96",
        "covered\t47",
        "missing\t48",
        "duplicated\t1",
        "autumn_hour\t0",
        "share\t47/96\t0.4896",
        "min_share\t0.9500",
        "result\tfail",
        "absent_day\t2025-01-15\t48 half-hours",
        "duplicated\t2025-01-16T11:00:00\t2 rows\t1 half-hours",
    ]


# --- Config ----------------------------------------------------------------------


def test_repository_config_holds_the_plan_threshold() -> None:
    config = Path(__file__).resolve().parents[1] / "config" / "preregistration.yaml"
    assert read_min_share(config) == NINETY_FIVE


@pytest.mark.parametrize(
    "text",
    [
        "freeze: {}\n",
        "gate0: {forecast_coverage_min_share: high}\n",
        "gate0: {forecast_coverage_min_share: true}\n",
        "gate0: {forecast_coverage_min_share: 1.5}\n",
        "gate0: {forecast_coverage_min_share: 0}\n",
    ],
)
def test_malformed_threshold_raises(tmp_path: Path, text: str) -> None:
    path = tmp_path / "c.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(CoverageError):
        read_min_share(path)


# --- The access request ----------------------------------------------------------


def _sql(url: str) -> str:
    return urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["sql"][0]


def test_half_hour_counts_allowed_before_freeze_and_name_no_value() -> None:
    request = HalfHourCounts(
        CONSTRAINT_FLOWS,
        "Constraint Group",
        "SEIMPPR23",
        TIME,
        date(2025, 11, 6),
        date(2025, 11, 30),
    )
    prepared = prepare(request, NOT_FROZEN)
    assert _sql(prepared.url) == (
        'SELECT "Date_ Time GMT_BST" AS slot, COUNT(*) AS n_rows '
        'FROM "38a18ec1-9e40-465d-93fb-301e80fd1352" '
        "WHERE \"Constraint Group\" = 'SEIMPPR23' "
        "AND \"Date_ Time GMT_BST\" >= '2025-11-06 00:00:00' "
        "AND \"Date_ Time GMT_BST\" < '2025-12-01 00:00:00' "
        'GROUP BY "Date_ Time GMT_BST"'
    )
    assert prepared.expected_fields == {"slot", "n_rows"}


@pytest.mark.parametrize(
    ("code_field", "time_field", "first", "last"),
    [
        ("Constraint Group", "Flow_MW", date(2025, 1, 1), date(2025, 1, 2)),
        ("Limit_MW", TIME, date(2025, 1, 1), date(2025, 1, 2)),
        ("Constraint Group", TIME, date(2025, 1, 2), date(2025, 1, 1)),
    ],
)
def test_half_hour_counts_refuses_bad_requests(
    code_field: str, time_field: str, first: date, last: date
) -> None:
    request = HalfHourCounts(CONSTRAINT_FLOWS, code_field, "X", time_field, first, last)
    with pytest.raises(AccessError):
        prepare(request, NOT_FROZEN)


def test_half_hour_counts_reply_with_a_value_column_rejected() -> None:
    request = HalfHourCounts(
        CONSTRAINT_FLOWS,
        "Constraint Group",
        "X",
        TIME,
        date(2025, 1, 1),
        date(2025, 1, 1),
    )
    prepared = prepare(request, NOT_FROZEN)
    body = json.dumps(
        {
            "success": True,
            "result": {
                "fields": [{"id": "slot"}, {"id": "n_rows"}, {"id": "Flow_MW"}],
                "records": [],
            },
        }
    ).encode()
    with pytest.raises(AccessError, match="unrequested"):
        parse(body, prepared)


# --- The probe command -----------------------------------------------------------


def test_month_segments_split_on_calendar_months() -> None:
    assert month_segments(date(2025, 11, 6), date(2026, 1, 10)) == [
        (date(2025, 11, 6), date(2025, 11, 30)),
        (date(2025, 12, 1), date(2025, 12, 31)),
        (date(2026, 1, 1), date(2026, 1, 10)),
    ]
    with pytest.raises(ValueError, match="before"):
        month_segments(date(2025, 1, 2), date(2025, 1, 1))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A git repository holding a copy of this repository's config."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "config").mkdir()
    source = Path(__file__).resolve().parents[1] / "config" / "preregistration.yaml"
    shutil.copy(source, tmp_path / "config" / "preregistration.yaml")
    return tmp_path


def test_coverage_command_queries_each_month_for_counts_only(repo: Path) -> None:
    """31 Dec 2025 to 1 Jan 2026: two segments, 96 half-hours, all covered."""
    seen: list[str] = []

    def transport(url: str, timeout_s: float) -> Response:
        seen.append(url)
        day = date(2025, 12, 31) if len(seen) == 1 else date(2026, 1, 1)
        records = [
            {"slot": k.isoformat(), "n_rows": 1} for k in sorted(local_slots(day, day))
        ]
        body = {
            "success": True,
            "result": {
                "fields": [{"id": "slot"}, {"id": "n_rows"}],
                "records": records,
            },
        }
        return Response(200, json.dumps(body).encode())

    out = io.StringIO()
    argv = ["coverage", "SEIMPPR23", "2025-12-31", "2026-01-01"]
    assert main(argv, repo, transport, out) == 0
    lines = out.getvalue().splitlines()
    assert "expected_half_hours\t96" in lines
    assert lines[-1] == "result\tpass"
    assert len(seen) == 2
    assert all("Flow_MW" not in u and "Limit_MW" not in u for u in seen)


# --- Reference rows: registered capacity, never a value --------------------------


def test_reference_rows_allowed_before_freeze() -> None:
    from cmpd.access import TEC_REGISTER, ReferenceRows

    request = ReferenceRows(TEC_REGISTER, ("Connection Site", "MW Connected"))
    prepared = prepare(request, NOT_FROZEN)
    assert _sql(prepared.url) == (
        'SELECT "Connection Site", "MW Connected" '
        'FROM "17becbab-e3e8-473f-b303-3806f43a6a10"'
    )
    assert prepared.expected_fields == {"Connection Site", "MW Connected"}


def test_reference_rows_refuse_a_value_field_even_after_freeze() -> None:
    from cmpd.access import ReferenceRows, ValueReadBeforeFreeze

    frozen = AccessPolicy(FreezeState(True, "v1.0-freeze", True), None)
    request = ReferenceRows(CONSTRAINT_FLOWS, ("Constraint Group", "Flow_MW"))
    with pytest.raises(ValueReadBeforeFreeze):
        prepare(request, frozen)


@pytest.mark.parametrize("fields", [(), ("Not A Field",)])
def test_reference_rows_refuse_empty_or_unknown_fields(
    fields: tuple[str, ...],
) -> None:
    from cmpd.access import TEC_REGISTER, ReferenceRows

    with pytest.raises(AccessError):
        prepare(ReferenceRows(TEC_REGISTER, fields), NOT_FROZEN)


def test_reference_reply_with_an_unrequested_field_rejected() -> None:
    from cmpd.access import TEC_REGISTER, ReferenceRows

    prepared = prepare(ReferenceRows(TEC_REGISTER, ("Connection Site",)), NOT_FROZEN)
    body = json.dumps(
        {
            "success": True,
            "result": {
                "fields": [{"id": "Connection Site"}, {"id": "MW Connected"}],
                "records": [],
            },
        }
    ).encode()
    with pytest.raises(AccessError, match="unrequested"):
        parse(body, prepared)


def test_tec_command_prints_sorted_rows(repo: Path) -> None:
    from cmpd.probe import TEC_KEYS

    record = {k: "x" for k in TEC_KEYS}
    body = json.dumps(
        {
            "success": True,
            "result": {"fields": [{"id": k} for k in TEC_KEYS], "records": [record]},
        }
    ).encode()
    seen: list[str] = []

    def transport(url: str, timeout_s: float) -> Response:
        seen.append(url)
        return Response(200, body)

    out = io.StringIO()
    assert main(["tec"], repo, transport, out) == 0
    lines = out.getvalue().splitlines()
    assert lines[0].split("\t") == list(TEC_KEYS)
    assert len(lines) == 2
    assert "17becbab" in urllib.parse.unquote(seen[0])
