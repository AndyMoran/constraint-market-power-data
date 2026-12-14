"""Tests for BMRS reads through the access module, and the probe's BMRS commands.

CODING §7.6: unit-level BMRS rows are refused before the freeze outside an
enabled method window; market-wide counts and reference data are allowed.
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import urllib.parse
from datetime import date
from pathlib import Path

import pytest

from cmpd.access import (
    BMRS_BOALF,
    BMRS_BOD,
    BMRS_MDB,
    BMRS_MDO,
    BMRS_MELS,
    BMRS_MNZT,
    BMRS_NDZ,
    BMRS_PN,
    AccessError,
    AccessPolicy,
    BmrsDataStatus,
    BmrsRows,
    BmrsSchema,
    BmrsUnits,
    DateWindow,
    FieldRole,
    FreezeState,
    Response,
    ValueReadBeforeFreeze,
    parse,
    prepare,
)
from cmpd.probe import day_list, main, select_units, summarise_bmrs_status


def _policy(frozen: bool, window: DateWindow | None = None) -> AccessPolicy:
    return AccessPolicy(
        freeze=FreezeState(frozen, "v1.0-freeze", frozen), method_window=window
    )


NOT_FROZEN = _policy(False)
FROZEN = _policy(True)
WINTER_2024 = DateWindow("method_development", date(2024, 11, 6), date(2025, 3, 31))
METHOD_OPEN = _policy(False, WINTER_2024)
UNITS = ("E_CROYD-2", "E_TAYL2G")


def _rows(first: date, last: date, units: tuple[str, ...] = UNITS) -> BmrsRows:
    return BmrsRows(BMRS_BOD, units, first, last)


def _params(url: str) -> list[tuple[str, str]]:
    return urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)


@pytest.mark.parametrize(
    "schema", [BMRS_BOD, BMRS_BOALF, BMRS_PN, BMRS_MELS, BMRS_MNZT, BMRS_NDZ]
)
def test_unit_rows_refused_before_freeze_for_every_dataset(schema: BmrsSchema) -> None:
    request = BmrsRows(schema, UNITS, date(2026, 12, 1), date(2026, 12, 1))
    with pytest.raises(ValueReadBeforeFreeze):
        prepare(request, NOT_FROZEN)


def test_unit_rows_allowed_inside_an_open_method_window() -> None:
    prepared = prepare(_rows(date(2024, 12, 1), date(2024, 12, 1)), METHOD_OPEN)
    assert urllib.parse.urlsplit(prepared.url).path.endswith("/datasets/BOD/stream")
    assert _params(prepared.url) == [
        ("from", "2024-12-01"),
        ("to", "2024-12-01"),
        ("settlementPeriodFrom", "1"),
        ("settlementPeriodTo", "50"),
        ("bmUnit", "E_CROYD-2"),
        ("bmUnit", "E_TAYL2G"),
    ]
    assert prepared.expected_fields == frozenset(BMRS_BOD.fields)


@pytest.mark.parametrize(
    ("first", "last"),
    [
        (date(2024, 11, 5), date(2024, 11, 6)),  # starts the day before
        (date(2025, 3, 31), date(2025, 4, 1)),  # ends the day after
        (date(2025, 11, 6), date(2025, 11, 6)),  # baseline window
    ],
)
def test_unit_rows_refused_outside_the_method_window(first: date, last: date) -> None:
    with pytest.raises(ValueReadBeforeFreeze):
        prepare(_rows(first, last), METHOD_OPEN)


def test_unit_rows_allowed_after_freeze() -> None:
    prepared = prepare(_rows(date(2026, 12, 1), date(2026, 12, 2)), FROZEN)
    assert prepared.kind == "bmrs"


@pytest.mark.parametrize(
    "units",
    [
        (),  # no units: no market-wide value pulls
        ("E_TAYL2G", "E_CROYD-2"),  # unsorted
        ("E_TAYL2G", "E_TAYL2G"),  # repeated
        ("e_tayl2g",),  # not an Elexon ID
        ("E_TAYL2G&x=1",),  # would inject a parameter
    ],
)
def test_bad_unit_lists_refused_even_after_freeze(units: tuple[str, ...]) -> None:
    with pytest.raises(AccessError):
        prepare(_rows(date(2026, 12, 1), date(2026, 12, 1), units), FROZEN)


def test_rows_with_last_before_first_refused() -> None:
    with pytest.raises(AccessError):
        prepare(_rows(date(2026, 12, 2), date(2026, 12, 1)), FROZEN)


def test_status_counts_allowed_before_freeze_in_any_window() -> None:
    request = BmrsDataStatus("BOD", date(2024, 11, 6), date(2024, 11, 30))
    prepared = prepare(request, NOT_FROZEN)
    assert urllib.parse.urlsplit(prepared.url).path.endswith("/data-status/BOD")
    assert _params(prepared.url) == [
        ("settlementDateFrom", "2024-11-06"),
        ("settlementDateTo", "2024-11-30"),
        ("format", "json"),
    ]
    assert prepared.expected_fields == frozenset(
        {"dataPointCount", "settlementDate", "settlementPeriod"}
    )


@pytest.mark.parametrize("dataset", ["MELS", "bod", "BOD&x=1"])
def test_status_refuses_datasets_without_a_status_endpoint(dataset: str) -> None:
    with pytest.raises(AccessError):
        prepare(BmrsDataStatus(dataset, date(2024, 11, 6), date(2024, 11, 6)), FROZEN)


def test_status_with_last_before_first_refused() -> None:
    with pytest.raises(AccessError):
        prepare(BmrsDataStatus("BOD", date(2024, 11, 7), date(2024, 11, 6)), FROZEN)


def test_unit_reference_allowed_before_freeze() -> None:
    prepared = prepare(BmrsUnits(), NOT_FROZEN)
    assert urllib.parse.urlsplit(prepared.url).path.endswith("/reference/bmunits/all")
    assert "generationCapacity" in prepared.expected_fields


def test_schema_rejects_a_bad_dataset_name() -> None:
    with pytest.raises(AccessError):
        BmrsSchema("BOD/../x", {"bmUnit": FieldRole.CODE})


def test_value_fields_are_marked_as_values() -> None:
    assert BMRS_BOD.fields["offer"] is FieldRole.VALUE
    assert BMRS_BOD.fields["levelTo"] is FieldRole.VALUE
    assert BMRS_MNZT.fields["periodMin"] is FieldRole.VALUE
    assert BMRS_NDZ.fields["notice"] is FieldRole.VALUE


STATUS = prepare(BmrsDataStatus("BOD", date(2024, 11, 6), date(2024, 11, 6)), FROZEN)


def _count(day: str, period: int, n: int) -> dict[str, object]:
    return {"settlementDate": day, "settlementPeriod": period, "dataPointCount": n}


def test_parse_accepts_a_wrapped_reply_and_sorts_it() -> None:
    body = json.dumps(
        {"data": [_count("2024-11-06", 2, 5), _count("2024-11-06", 1, 7)]}
    ).encode()
    result = parse(body, STATUS)
    assert [r["settlementPeriod"] for r in result.records] == [1, 2]


def test_parse_accepts_a_bare_list() -> None:
    body = json.dumps([_count("2024-11-06", 1, 7)]).encode()
    assert len(parse(body, STATUS).records) == 1


def test_parse_rejects_an_unrequested_field() -> None:
    row = {**_count("2024-11-06", 1, 7), "offer": 99.0}
    with pytest.raises(AccessError, match="unrequested"):
        parse(json.dumps({"data": [row]}).encode(), STATUS)


@pytest.mark.parametrize("body", [b'{"data": 3}', b'"text"', b"[1]", b"{}"])
def test_parse_rejects_malformed_replies(body: bytes) -> None:
    with pytest.raises(AccessError):
        parse(body, STATUS)


def test_status_summary_allows_for_clock_changes() -> None:
    """27 Oct 2024 has 50 periods (autumn), 30 Mar 2025 has 46 (spring).

    Working: 26 Oct has 48 of 48 periods with records, complete. 27 Oct has
    periods 1-48 only, 48 of 50, partial. 28 Oct has period 1 with a count of
    zero and nothing else, so it is absent. 30 Mar has 46 of 46, complete.
    """
    records = [_count("2024-10-26", p, 3) for p in range(1, 49)]
    records += [_count("2024-10-27", p, 3) for p in range(1, 49)]
    records += [_count("2024-10-28", 1, 0)]
    records += [_count("2025-03-30", p, 3) for p in range(1, 47)]
    autumn = summarise_bmrs_status(records, date(2024, 10, 26), date(2024, 10, 28))
    assert autumn[:4] == ["complete\t1", "partial\t1", "absent\t1", "over\t0"]
    assert "partial\t2024-10-27\t48 of 50" in autumn
    assert "absent\t2024-10-28\t0 of 48" in autumn
    spring = summarise_bmrs_status(records, date(2025, 3, 30), date(2025, 3, 30))
    assert spring[0] == "complete\t1"


def test_status_summary_rejects_a_negative_count() -> None:
    with pytest.raises(ValueError, match="negative"):
        summarise_bmrs_status(
            [_count("2024-11-06", 1, -1)], date(2024, 11, 6), date(2024, 11, 6)
        )


def _unit(elexon: str, grid: str, party: str) -> dict[str, object]:
    return {
        "elexonBmUnit": elexon,
        "nationalGridBmUnit": grid,
        "leadPartyName": party,
        "leadPartyId": party[:4].upper(),
        "fuelType": "OCGT",
        "bmUnitType": "E",
        "generationCapacity": "72",
        "gspGroupId": "_C",
    }


def test_select_units_matches_either_id_and_lists_missing() -> None:
    records = [
        _unit("E_TAYL2G", "TAYL2G", "Uniper"),
        _unit("E_CROYD-2", "CROYD-2", "Croydon"),
        _unit("T_OTHER-1", "OTHER-1", "Other"),
    ]
    lines = select_units(records, ["CROYD-2", "E_TAYL2G", "E_NOPE-1"])
    assert lines[1].startswith("E_CROYD-2\tCROYD-2\tCroydon")
    assert lines[2].startswith("E_TAYL2G\tTAYL2G\tUniper")
    assert lines[3:] == ["missing\tE_NOPE-1"]


def test_select_units_with_no_names_keeps_all() -> None:
    records = [_unit("E_TAYL2G", "TAYL2G", "Uniper")]
    assert len(select_units(records, [])) == 2


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A git repository holding a copy of this repository's config."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "config").mkdir()
    source = Path(__file__).resolve().parents[1] / "config" / "preregistration.yaml"
    shutil.copy(source, tmp_path / "config" / "preregistration.yaml")
    return tmp_path


def test_probe_bmrs_coverage_asks_day_by_day_for_counts(repo: Path) -> None:
    urls: list[str] = []

    def transport(url: str, timeout_s: float) -> Response:
        urls.append(url)
        params = dict(_params(url))
        day = params["settlementDateFrom"]
        assert params["settlementDateTo"] == day
        absent = day == "2024-12-02"
        rows = [] if absent else [_count(day, p, 4) for p in range(1, 49)]
        return Response(200, json.dumps({"data": rows}).encode())

    out = io.StringIO()
    code = main(
        ["bmrs-coverage", "BOD", "2024-11-30", "2024-12-02"], repo, transport, out
    )
    assert code == 0
    assert [dict(_params(u))["settlementDateFrom"] for u in urls] == [
        "2024-11-30",
        "2024-12-01",
        "2024-12-02",
    ]
    assert all("/data-status/BOD" in u for u in urls)
    assert out.getvalue().splitlines()[:3] == [
        "complete\t2",
        "partial\t0",
        "absent\t1",
    ]


def test_probe_bmrs_units_prints_reference_rows(repo: Path) -> None:
    def transport(url: str, timeout_s: float) -> Response:
        rows = [_unit("E_TAYL2G", "TAYL2G", "Uniper")]
        return Response(200, json.dumps(rows).encode())

    out = io.StringIO()
    assert main(["bmrs-units", "E_TAYL2G"], repo, transport, out) == 0
    assert out.getvalue().splitlines()[1].startswith("E_TAYL2G\tTAYL2G\tUniper")


def test_day_list_is_inclusive_and_refuses_reversed_dates() -> None:
    assert day_list(date(2024, 12, 31), date(2025, 1, 1)) == [
        date(2024, 12, 31),
        date(2025, 1, 1),
    ]
    with pytest.raises(ValueError):
        day_list(date(2025, 1, 2), date(2025, 1, 1))


@pytest.mark.parametrize(
    ("first", "last", "start", "stop"),
    [
        # GMT on both ends: UK midnight is 00:00 UTC.
        (
            date(2026, 11, 6),
            date(2026, 11, 30),
            "2026-11-06T00:00Z",
            "2026-12-01T00:00Z",
        ),
        # The spring change on 28 March 2027: midnight on the 29th is BST,
        # so the range ends at 23:00 UTC on the 28th.
        (
            date(2027, 3, 28),
            date(2027, 3, 28),
            "2027-03-28T00:00Z",
            "2027-03-28T23:00Z",
        ),
        # The autumn change on 25 October 2026: the day starts at 23:00 UTC.
        (
            date(2026, 10, 25),
            date(2026, 10, 25),
            "2026-10-24T23:00Z",
            "2026-10-26T00:00Z",
        ),
    ],
)
def test_declarations_use_a_utc_timestamp_range(
    first: date, last: date, start: str, stop: str
) -> None:
    """MDO and MDB take from and to as UTC timestamps covering whole UK days."""
    for schema in (BMRS_MDO, BMRS_MDB):
        prepared = prepare(BmrsRows(schema, ("T_KEMB-1",), first, last), FROZEN)
        assert f"/datasets/{schema.name}/stream?" in prepared.url
        assert _params(prepared.url) == [
            ("from", start),
            ("to", stop),
            ("bmUnit", "T_KEMB-1"),
        ]


def test_declarations_are_values_refused_before_the_freeze() -> None:
    with pytest.raises(ValueReadBeforeFreeze):
        prepare(
            BmrsRows(BMRS_MDO, ("T_KEMB-1",), date(2026, 11, 6), date(2026, 11, 30)),
            NOT_FROZEN,
        )
    assert BMRS_MDO.fields["levelFrom"] is FieldRole.VALUE
    assert BMRS_MDB.fields["publishTime"] is FieldRole.TIME


# One MDO row with every field BMRS returns, as `dispatch-realisation` saw
# them (outputs/pull/probe_mdo.json, 23 November 2026). Values invented.
MDO_REPLY_ROW = {
    "dataset": "MDO",
    "bmUnit": "T_KEMB-1",
    "nationalGridBmUnit": "KEMB-1",
    "settlementDate": "2026-07-01",
    "settlementPeriod": 27,
    "timeFrom": "2026-07-01T12:00:00Z",
    "timeTo": "2026-07-01T12:30:00Z",
    "levelFrom": 40,
    "levelTo": 38.5,
    "publishTime": "2026-07-01T10:59:00Z",
    "serialNumber": "17",
}


@pytest.mark.parametrize("schema", [BMRS_MDO, BMRS_MDB])
def test_declaration_replies_with_every_bmrs_field_are_accepted(
    schema: BmrsSchema,
) -> None:
    """A reply shaped like BMRS's own, settlement fields included, parses."""
    prepared = prepare(
        BmrsRows(schema, ("T_KEMB-1",), date(2026, 7, 1), date(2026, 7, 31)), FROZEN
    )
    row = {**MDO_REPLY_ROW, "dataset": schema.name}
    result = parse(json.dumps({"data": [row]}).encode(), prepared)
    assert [r["levelTo"] for r in result.records] == [38.5]
    with pytest.raises(AccessError, match="unrequested"):
        parse(json.dumps({"data": [{**row, "extra": 1}]}).encode(), prepared)
