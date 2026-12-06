"""Tests for the access module: the pre-freeze guard and its query patterns.

CODING §7.6: a value column is refused before the freeze, a count is allowed,
and the guard stays on when the config says frozen but the tag is missing.
"""

from __future__ import annotations

import http.client
import json
import subprocess
import urllib.error
import urllib.parse
from datetime import date
from pathlib import Path

import pytest

from cmpd.access import (
    CONSTRAINT_BREAKDOWN_2024_25,
    CONSTRAINT_FLOWS,
    AccessError,
    AccessPolicy,
    DatasetFiles,
    DateWindow,
    DayValueRows,
    DistinctCodes,
    FetchFailed,
    FieldNames,
    FieldRole,
    FreezeState,
    GitRunner,
    PreparedRequest,
    ResourceSchema,
    Response,
    TimeRangeByCode,
    UnknownField,
    ValueReadBeforeFreeze,
    ValueRows,
    fetch,
    parse,
    prepare,
    query,
    read_freeze_state,
    read_policy,
)


def _policy(
    config_frozen: bool, tag_exists: bool, window: DateWindow | None = None
) -> AccessPolicy:
    return AccessPolicy(
        freeze=FreezeState(config_frozen, "v1.0-freeze", tag_exists),
        method_window=window,
    )


NOT_FROZEN = _policy(False, False)
CONFIG_ONLY = _policy(True, False)
TAG_ONLY = _policy(False, True)
FROZEN = _policy(True, True)
WINTER_2024 = DateWindow("method_development", date(2024, 11, 6), date(2025, 3, 31))
METHOD_OPEN = _policy(False, False, WINTER_2024)

TIME = "Date_ Time GMT_BST"


def _values(first: date, last: date, code: str = "SEIMPPR23") -> ValueRows:
    return ValueRows(
        schema=CONSTRAINT_FLOWS,
        fields=(TIME, "Flow_MW", "Limit_MW"),
        code_field="Constraint Group",
        code=code,
        time_field=TIME,
        first=first,
        last=last,
    )


VALUE_REQUEST = _values(date(2026, 12, 1), date(2026, 12, 31))


def _sql(prepared: PreparedRequest) -> str:
    query_string = urllib.parse.urlparse(prepared.url).query
    return urllib.parse.parse_qs(query_string)["sql"][0]


def _ckan(fields: list[str], records: list[dict[str, object]]) -> bytes:
    return json.dumps(
        {
            "success": True,
            "result": {"fields": [{"id": f} for f in fields], "records": records},
        }
    ).encode()


# --- The guard ---------------------------------------------------------------


@pytest.mark.parametrize("state", [NOT_FROZEN, CONFIG_ONLY, TAG_ONLY, METHOD_OPEN])
def test_value_rows_refused_unless_config_and_tag_agree(state: AccessPolicy) -> None:
    with pytest.raises(ValueReadBeforeFreeze):
        prepare(VALUE_REQUEST, state)


def test_value_rows_allowed_after_freeze() -> None:
    prepared = prepare(VALUE_REQUEST, FROZEN)
    assert _sql(prepared) == (
        'SELECT "Date_ Time GMT_BST", "Flow_MW", "Limit_MW" FROM '
        '"38a18ec1-9e40-465d-93fb-301e80fd1352" '
        "WHERE \"Constraint Group\" = 'SEIMPPR23' "
        "AND \"Date_ Time GMT_BST\" >= '2026-12-01 00:00:00' "
        "AND \"Date_ Time GMT_BST\" < '2027-01-01 00:00:00'"
    )
    assert prepared.expected_fields == {"Date_ Time GMT_BST", "Flow_MW", "Limit_MW"}


def test_time_range_by_code_allowed_before_freeze() -> None:
    request = TimeRangeByCode(
        CONSTRAINT_FLOWS, "Constraint Group", "Date_ Time GMT_BST"
    )
    prepared = prepare(request, NOT_FROZEN)
    assert _sql(prepared) == (
        'SELECT "Constraint Group", MIN("Date_ Time GMT_BST") AS first_time, '
        'MAX("Date_ Time GMT_BST") AS last_time, COUNT(*) AS n_rows FROM '
        '"38a18ec1-9e40-465d-93fb-301e80fd1352" GROUP BY "Constraint Group"'
    )


def test_distinct_codes_allowed_before_freeze() -> None:
    prepared = prepare(DistinctCodes(CONSTRAINT_FLOWS, "Constraint Group"), NOT_FROZEN)
    assert _sql(prepared) == (
        'SELECT DISTINCT "Constraint Group" FROM "38a18ec1-9e40-465d-93fb-301e80fd1352"'
    )


def test_field_names_request_asks_for_no_rows() -> None:
    prepared = prepare(FieldNames(CONSTRAINT_FLOWS), NOT_FROZEN)
    params = urllib.parse.parse_qs(urllib.parse.urlparse(prepared.url).query)
    assert params["limit"] == ["0"]
    assert prepared.expected_fields == frozenset()


@pytest.mark.parametrize("field", ["Flow_MW", "Limit_MW", "Date_ Time GMT_BST"])
def test_distinct_refuses_non_code_fields(field: str) -> None:
    with pytest.raises(AccessError):
        prepare(DistinctCodes(CONSTRAINT_FLOWS, field), NOT_FROZEN)


def test_time_range_refuses_a_value_field_as_time() -> None:
    request = TimeRangeByCode(CONSTRAINT_FLOWS, "Constraint Group", "Flow_MW")
    with pytest.raises(AccessError):
        prepare(request, NOT_FROZEN)


def test_unknown_field_refused_even_after_freeze() -> None:
    request = ValueRows(
        CONSTRAINT_FLOWS,
        ("Secret_MW",),
        "Constraint Group",
        "X",
        TIME,
        date(2026, 12, 1),
        date(2026, 12, 1),
    )
    with pytest.raises(UnknownField):
        prepare(request, FROZEN)


def test_value_rows_with_no_fields_refused() -> None:
    request = ValueRows(
        CONSTRAINT_FLOWS,
        (),
        "Constraint Group",
        "X",
        TIME,
        date(2026, 12, 1),
        date(2026, 12, 1),
    )
    with pytest.raises(AccessError):
        prepare(request, FROZEN)


def test_code_literal_is_escaped() -> None:
    request = _values(date(2026, 12, 1), date(2026, 12, 1), code="A'B")
    assert "= 'A''B' AND" in _sql(prepare(request, FROZEN))


def test_schema_rejects_bad_resource_id() -> None:
    with pytest.raises(AccessError):
        ResourceSchema("bad", "not-a-uuid", {"x": FieldRole.CODE})


def test_schema_fields_cannot_be_changed() -> None:
    with pytest.raises(TypeError):
        CONSTRAINT_FLOWS.fields["Flow_MW"] = FieldRole.CODE  # type: ignore[index]


def test_field_with_double_quote_refused() -> None:
    schema = ResourceSchema(
        "quoted", CONSTRAINT_FLOWS.resource_id, {'a"b': FieldRole.CODE}
    )
    with pytest.raises(AccessError):
        prepare(DistinctCodes(schema, 'a"b'), NOT_FROZEN)


# --- Freeze state from config and git ----------------------------------------


def _config(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "preregistration.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def _git_listing(tags: list[str]) -> GitRunner:
    def runner(args: list[str], repo_root: Path) -> str:
        assert args[:2] == ["tag", "--list"]
        return "\n".join(t for t in tags if t == args[2])

    return runner


def test_frozen_only_when_config_and_tag_agree(tmp_path: Path) -> None:
    path = _config(tmp_path, "freeze:\n  frozen: true\n  tag: v1.0-freeze\n")
    state = read_freeze_state(path, tmp_path, _git_listing(["v1.0-freeze"]))
    assert state.is_frozen


def test_config_frozen_but_tag_missing_stays_guarded(tmp_path: Path) -> None:
    path = _config(tmp_path, "freeze:\n  frozen: true\n  tag: v1.0-freeze\n")
    state = read_freeze_state(path, tmp_path, _git_listing(["v0.9"]))
    assert not state.is_frozen
    with pytest.raises(ValueReadBeforeFreeze):
        prepare(VALUE_REQUEST, AccessPolicy(freeze=state, method_window=None))


def test_tag_prefix_does_not_count_as_tag(tmp_path: Path) -> None:
    path = _config(tmp_path, "freeze:\n  frozen: true\n  tag: v1.0\n")
    state = read_freeze_state(path, tmp_path, _git_listing(["v1.0-freeze"]))
    assert not state.tag_exists


@pytest.mark.parametrize(
    "text",
    [
        "other: 1\n",
        "freeze:\n  frozen: yes please\n  tag: v1.0-freeze\n",
        "freeze:\n  frozen: true\n  tag: '1.0; rm -rf'\n",
        "freeze:\n  frozen: true\n",
        "- a list\n",
    ],
)
def test_malformed_freeze_block_raises(tmp_path: Path, text: str) -> None:
    path = _config(tmp_path, text)
    with pytest.raises(AccessError):
        read_freeze_state(path, tmp_path, _git_listing([]))


def test_repository_config_is_frozen() -> None:
    """PLAN §8 item 6: frozen on 5 December 2026; the guard also needs the tag."""
    root = Path(__file__).resolve().parents[1]
    state = read_freeze_state(
        root / "config" / "preregistration.yaml",
        root,
        _git_listing([]),
    )
    assert state.config_frozen is True
    assert not state.is_frozen


# --- Fetching ------------------------------------------------------------------


class Script:
    """A transport that replays a fixed list of outcomes and counts calls."""

    def __init__(self, outcomes: list[Response | Exception]) -> None:
        self.outcomes = outcomes
        self.calls = 0

    def __call__(self, url: str, timeout_s: float) -> Response:
        outcome = self.outcomes[self.calls]
        self.calls += 1
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def test_fetch_retries_transient_failures_then_succeeds() -> None:
    script = Script(
        [
            Response(503, b""),
            TimeoutError("slow"),
            urllib.error.URLError("reset"),
            Response(200, b"ok"),
        ]
    )
    waits: list[float] = []
    assert fetch("u", "scope", script, waits.append) == b"ok"
    assert waits == [2.0, 4.0, 8.0]


def test_fetch_retries_a_body_cut_off_mid_transfer() -> None:
    """BMRS dropped a chunked reply after 11.9 MB on 6 December 2026."""
    script = Script([http.client.IncompleteRead(b"partial"), Response(200, b"ok")])
    waits: list[float] = []
    assert fetch("u", "scope", script, waits.append) == b"ok"
    assert waits == [2.0]


def test_fetch_gives_up_after_four_attempts() -> None:
    script = Script([Response(429, b"")] * 4)
    waits: list[float] = []
    with pytest.raises(FetchFailed, match="HTTP 429"):
        fetch("u", "scope", script, waits.append)
    assert script.calls == 4
    assert waits == [2.0, 4.0, 8.0]


def test_fetch_does_not_retry_a_client_error() -> None:
    script = Script([Response(403, b"")])
    with pytest.raises(FetchFailed, match="HTTP 403"):
        fetch("u", "scope", script, lambda _s: None)
    assert script.calls == 1


# --- Parsing -----------------------------------------------------------------


def test_parse_sorts_records_and_freezes_them() -> None:
    prepared = prepare(DistinctCodes(CONSTRAINT_FLOWS, "Constraint Group"), NOT_FROZEN)
    body = _ckan(
        ["Constraint Group"],
        [{"Constraint Group": "SEIMPPR23"}, {"Constraint Group": "FLOWSTH"}],
    )
    result = parse(body, prepared)
    assert [r["Constraint Group"] for r in result.records] == ["FLOWSTH", "SEIMPPR23"]
    with pytest.raises(TypeError):
        result.records[0]["Constraint Group"] = "X"  # type: ignore[index]


def test_parse_rejects_unrequested_value_field() -> None:
    prepared = prepare(DistinctCodes(CONSTRAINT_FLOWS, "Constraint Group"), NOT_FROZEN)
    body = _ckan(
        ["Constraint Group", "Flow_MW"],
        [{"Constraint Group": "FLOWSTH", "Flow_MW": 1234.0}],
    )
    with pytest.raises(AccessError, match="unrequested"):
        parse(body, prepared)


def test_parse_rejects_rows_on_a_field_name_request() -> None:
    prepared = prepare(FieldNames(CONSTRAINT_FLOWS), NOT_FROZEN)
    body = _ckan(["Flow_MW"], [{"Flow_MW": 1.0}])
    with pytest.raises(AccessError, match="rows returned"):
        parse(body, prepared)


def test_parse_accepts_field_names_without_rows() -> None:
    prepared = prepare(FieldNames(CONSTRAINT_FLOWS), NOT_FROZEN)
    result = parse(_ckan(["Limit_MW", "_id", "Flow_MW"], []), prepared)
    assert result.fields == ("Flow_MW", "Limit_MW", "_id")
    assert result.records == ()


@pytest.mark.parametrize(
    "body",
    [
        b'{"success": false}',
        b'{"success": true}',
        b'{"success": true, "result": {"fields": 3}}',
        b'{"success": true, "result": {"fields": [], "records": 3}}',
        b'{"success": true, "result": {"fields": [], "records": [1]}}',
    ],
)
def test_parse_rejects_malformed_replies(body: bytes) -> None:
    prepared = prepare(DistinctCodes(CONSTRAINT_FLOWS, "Constraint Group"), NOT_FROZEN)
    with pytest.raises(AccessError):
        parse(body, prepared)


def test_query_end_to_end_before_freeze() -> None:
    body = _ckan(
        ["Constraint Group", "first_time", "last_time", "n_rows"],
        [
            {
                "Constraint Group": "SEIMPPR23",
                "first_time": "2024-04-21T00:00:00",
                "last_time": "2026-11-28T23:30:00",
                "n_rows": 43784,
            }
        ],
    )
    request = TimeRangeByCode(
        CONSTRAINT_FLOWS, "Constraint Group", "Date_ Time GMT_BST"
    )
    result = query(request, NOT_FROZEN, Script([Response(200, body)]), lambda _s: None)
    assert result.records[0]["n_rows"] == 43784


def test_query_refuses_before_sending() -> None:
    script = Script([])
    with pytest.raises(ValueReadBeforeFreeze):
        query(VALUE_REQUEST, NOT_FROZEN, script, lambda _s: None)
    assert script.calls == 0


def test_run_git_lists_a_real_tag(tmp_path: Path) -> None:
    from cmpd.access import run_git

    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(
        [
            "git",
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
        cwd=tmp_path,
        check=True,
    )
    subprocess.run(["git", "tag", "v1.0-freeze"], cwd=tmp_path, check=True)
    assert run_git(["tag", "--list", "v1.0-freeze"], tmp_path).split() == [
        "v1.0-freeze"
    ]


# --- The method-development window (PLAN §5.7) ------------------------------


def test_method_window_allows_values_inside_it_before_freeze() -> None:
    prepared = prepare(_values(date(2024, 12, 1), date(2024, 12, 31)), METHOD_OPEN)
    assert "2024-12-01 00:00:00" in _sql(prepared)


@pytest.mark.parametrize(
    ("first", "last"),
    [
        (date(2024, 11, 5), date(2024, 11, 30)),  # starts a day early
        (date(2025, 3, 1), date(2025, 4, 1)),  # ends a day late
        (date(2025, 11, 6), date(2025, 11, 30)),  # inside the baseline window
    ],
)
def test_method_window_refuses_days_outside_it(first: date, last: date) -> None:
    with pytest.raises(ValueReadBeforeFreeze):
        prepare(_values(first, last), METHOD_OPEN)


def test_value_rows_with_last_before_first_refused() -> None:
    with pytest.raises(AccessError):
        prepare(_values(date(2024, 12, 2), date(2024, 12, 1)), METHOD_OPEN)


def test_value_rows_need_a_time_field() -> None:
    request = ValueRows(
        CONSTRAINT_FLOWS,
        ("Flow_MW",),
        "Constraint Group",
        "X",
        "Flow_MW",
        date(2024, 12, 1),
        date(2024, 12, 1),
    )
    with pytest.raises(AccessError):
        prepare(request, FROZEN)


def test_window_ending_before_it_starts_refused() -> None:
    with pytest.raises(AccessError):
        DateWindow("bad", date(2025, 1, 2), date(2025, 1, 1))


PLAN_WINDOWS = """plan_windows:
  baseline:
    first: 2025-11-06
    last: 2026-03-31
  partly_seen:
    first: 2026-06-25
    last: 2026-11-05
  confirmatory:
    first: 2026-11-06
    last: 2027-03-31
"""
FREEZE = "freeze:\n  frozen: false\n  tag: v1.0-freeze\n"


def _method(enabled: str, first: str, last: str) -> str:
    return (
        f"method_development:\n  enabled: {enabled}\n  first: {first}\n  last: {last}\n"
    )


def test_policy_opens_an_enabled_method_window(tmp_path: Path) -> None:
    path = _config(
        tmp_path, FREEZE + PLAN_WINDOWS + _method("true", "2024-11-06", "2025-03-31")
    )
    policy = read_policy(path, tmp_path, _git_listing([]))
    assert policy.method_window == WINTER_2024


def test_policy_keeps_a_disabled_window_closed(tmp_path: Path) -> None:
    path = _config(
        tmp_path, FREEZE + PLAN_WINDOWS + _method("false", "2024-11-06", "2025-03-31")
    )
    policy = read_policy(path, tmp_path, _git_listing([]))
    assert policy.method_window is None
    with pytest.raises(ValueReadBeforeFreeze):
        prepare(_values(date(2024, 12, 1), date(2024, 12, 1)), policy)


@pytest.mark.parametrize("enabled", ["true", "false"])
@pytest.mark.parametrize(
    ("first", "last"),
    [
        ("2024-11-06", "2025-11-06"),  # runs into the baseline window
        ("2026-03-31", "2026-04-30"),  # touches its last day
        ("2026-12-01", "2026-12-31"),  # inside the confirmatory window
    ],
)
def test_overlapping_method_window_stops_every_read(
    tmp_path: Path, enabled: str, first: str, last: str
) -> None:
    path = _config(tmp_path, FREEZE + PLAN_WINDOWS + _method(enabled, first, last))
    with pytest.raises(AccessError, match="overlaps"):
        read_policy(path, tmp_path, _git_listing([]))


@pytest.mark.parametrize(
    "extra",
    [
        "",  # no plan windows, no method block
        PLAN_WINDOWS,  # no method block
        PLAN_WINDOWS + _method("maybe", "2024-11-06", "2025-03-31"),
        PLAN_WINDOWS + "method_development:\n  enabled: false\n",
        "plan_windows:\n  baseline: 3\n" + _method("false", "2024-11-06", "2025-03-31"),
    ],
)
def test_malformed_window_config_raises(tmp_path: Path, extra: str) -> None:
    path = _config(tmp_path, FREEZE + extra)
    with pytest.raises(AccessError):
        read_policy(path, tmp_path, _git_listing([]))


def test_repository_config_matches_the_plan() -> None:
    """The config's windows are PLAN §6's; the method window is still enabled."""
    root = Path(__file__).resolve().parents[1]
    policy = read_policy(
        root / "config" / "preregistration.yaml", root, _git_listing([])
    )
    assert policy.freeze.config_frozen
    assert policy.method_window == WINTER_2024
    config = (root / "config" / "preregistration.yaml").read_text(encoding="utf-8")
    for day in ("2025-11-06", "2026-03-31", "2026-06-25", "2026-11-05", "2027-03-31"):
        assert day in config


# --- The confirmatory window stays shut until it closes (PLAN §8) -----------

CONFIRMATORY = DateWindow("confirmatory", date(2026, 11, 6), date(2027, 3, 31))
FROZEN_RUNNING = AccessPolicy(
    freeze=FreezeState(True, "v1.0-freeze", True),
    method_window=None,
    running=CONFIRMATORY,
)


@pytest.mark.parametrize(
    ("first", "last"),
    [
        (date(2026, 11, 6), date(2026, 11, 6)),  # its first day
        (date(2027, 3, 31), date(2027, 3, 31)),  # its last day
        (date(2026, 3, 1), date(2026, 11, 6)),  # runs into it from before
    ],
)
def test_running_window_refused_even_when_frozen(first: date, last: date) -> None:
    with pytest.raises(ValueReadBeforeFreeze, match="frozen or not"):
        prepare(_values(first, last), FROZEN_RUNNING)


def test_frozen_policy_reads_the_baseline_while_confirmatory_runs() -> None:
    prepared = prepare(_values(date(2025, 11, 6), date(2026, 3, 31)), FROZEN_RUNNING)
    assert "2025-11-06 00:00:00" in _sql(prepared)


@pytest.mark.parametrize(
    ("today", "running"),
    [
        (date(2026, 12, 4), True),
        (date(2027, 3, 31), True),  # its last day: still running
        (date(2027, 4, 1), False),  # the day after: closed
    ],
)
def test_policy_marks_confirmatory_running_until_it_closes(
    tmp_path: Path, today: date, running: bool
) -> None:
    path = _config(
        tmp_path, FREEZE + PLAN_WINDOWS + _method("false", "2024-11-06", "2025-03-31")
    )
    policy = read_policy(path, tmp_path, _git_listing([]), today=today)
    assert (policy.running == CONFIRMATORY) is running


def test_frozen_after_close_reads_the_confirmatory_window(tmp_path: Path) -> None:
    frozen = "freeze:\n  frozen: true\n  tag: v1.0-freeze\n"
    path = _config(
        tmp_path, frozen + PLAN_WINDOWS + _method("false", "2024-11-06", "2025-03-31")
    )
    policy = read_policy(
        path, tmp_path, _git_listing(["v1.0-freeze"]), today=date(2027, 4, 1)
    )
    prepared = prepare(_values(date(2026, 11, 6), date(2027, 3, 31)), policy)
    assert "2026-11-06 00:00:00" in _sql(prepared)


def test_plan_without_a_confirmatory_window_stops_every_read(tmp_path: Path) -> None:
    windows = (
        "plan_windows:\n  baseline:\n    first: 2025-11-06\n    last: 2026-03-31\n"
    )
    path = _config(
        tmp_path, FREEZE + windows + _method("false", "2024-11-06", "2025-03-31")
    )
    with pytest.raises(AccessError, match="confirmatory"):
        read_policy(path, tmp_path, _git_listing([]))


# --- Dataset file listing ------------------------------------------------------


def test_dataset_files_request_is_metadata_only() -> None:
    prepared = prepare(DatasetFiles("skip-rates"), NOT_FROZEN)
    assert "package_show" in prepared.url
    assert prepared.kind == "files"


@pytest.mark.parametrize("bad", ["", "a", "Skip Rates", "../x", "x;y"])
def test_dataset_files_refuses_bad_ids(bad: str) -> None:
    with pytest.raises(AccessError):
        prepare(DatasetFiles(bad), NOT_FROZEN)


def test_dataset_files_keeps_only_names_and_dates() -> None:
    prepared = prepare(DatasetFiles("skip-rates"), NOT_FROZEN)
    body = json.dumps(
        {
            "success": True,
            "result": {
                "resources": [
                    {
                        "name": "In Merit All BM 2025-10",
                        "id": "b",
                        "created": "2025-11-10",
                        "last_modified": None,
                        "url": "https://example/file.csv",
                        "datastore_active": True,
                    },
                    {"name": "In Merit All BM 2024-12", "id": "a", "created": "x"},
                ]
            },
        }
    ).encode()
    result = parse(body, prepared)
    assert [r["name"] for r in result.records] == [
        "In Merit All BM 2024-12",
        "In Merit All BM 2025-10",
    ]
    assert all("url" not in r for r in result.records)


@pytest.mark.parametrize(
    "result",
    [{"resources": 3}, {"resources": [1]}, {"no_resources": []}],
)
def test_dataset_files_rejects_malformed_replies(result: object) -> None:
    prepared = prepare(DatasetFiles("skip-rates"), NOT_FROZEN)
    body = json.dumps({"success": True, "result": result}).encode()
    with pytest.raises(AccessError):
        parse(body, prepared)


# --- Rows per day ----------------------------------------------------------------


def test_daily_counts_allowed_before_freeze_anywhere() -> None:
    from cmpd.access import DailyCounts

    request = DailyCounts(
        CONSTRAINT_FLOWS,
        "Constraint Group",
        "SEIMPPR23",
        TIME,
        date(2026, 12, 1),
        date(2026, 12, 31),
    )
    prepared = prepare(request, NOT_FROZEN)
    assert _sql(prepared) == (
        "SELECT date_trunc('day', \"Date_ Time GMT_BST\") AS day, "
        'COUNT(*) AS n_rows FROM "38a18ec1-9e40-465d-93fb-301e80fd1352" '
        "WHERE \"Constraint Group\" = 'SEIMPPR23' "
        "AND \"Date_ Time GMT_BST\" >= '2026-12-01 00:00:00' "
        "AND \"Date_ Time GMT_BST\" < '2027-01-01 00:00:00' GROUP BY day"
    )
    assert prepared.expected_fields == {"day", "n_rows"}


@pytest.mark.parametrize(
    ("time_field", "first", "last"),
    [
        ("Flow_MW", date(2025, 1, 1), date(2025, 1, 2)),  # a value field as time
        (TIME, date(2025, 1, 2), date(2025, 1, 1)),  # last before first
    ],
)
def test_daily_counts_refuses_bad_requests(
    time_field: str, first: date, last: date
) -> None:
    from cmpd.access import DailyCounts

    request = DailyCounts(
        CONSTRAINT_FLOWS, "Constraint Group", "X", time_field, first, last
    )
    with pytest.raises(AccessError):
        prepare(request, NOT_FROZEN)


def test_daily_counts_reply_with_a_value_column_rejected() -> None:
    from cmpd.access import DailyCounts

    request = DailyCounts(
        CONSTRAINT_FLOWS,
        "Constraint Group",
        "X",
        TIME,
        date(2025, 1, 1),
        date(2025, 1, 1),
    )
    prepared = prepare(request, NOT_FROZEN)
    body = _ckan(["day", "n_rows", "Flow_MW"], [{"day": "d", "n_rows": 1}])
    with pytest.raises(AccessError, match="unrequested"):
        parse(body, prepared)


# --- Day value rows (Constraint Breakdown, E7) ------------------------------------


def _breakdown(first: date, last: date) -> DayValueRows:
    return DayValueRows(
        CONSTRAINT_BREAKDOWN_2024_25,
        ("Date", "Voltage constraints cost"),
        "Date",
        first,
        last,
    )


def test_day_value_rows_need_the_open_window_and_stay_inside_it() -> None:
    request = _breakdown(date(2024, 11, 6), date(2025, 3, 31))
    with pytest.raises(ValueReadBeforeFreeze):
        prepare(request, NOT_FROZEN)
    sql = _sql(prepare(request, METHOD_OPEN))
    assert '"Voltage constraints cost"' in sql
    assert "\"Date\" >= '2024-11-06 00:00:00'" in sql
    assert "\"Date\" < '2025-04-01 00:00:00'" in sql
    with pytest.raises(ValueReadBeforeFreeze):
        prepare(_breakdown(date(2024, 11, 5), date(2024, 11, 30)), METHOD_OPEN)


def test_day_value_rows_refuse_unknown_and_empty_fields() -> None:
    unknown = DayValueRows(
        CONSTRAINT_BREAKDOWN_2024_25,
        ("Secret",),
        "Date",
        date(2026, 12, 1),
        date(2026, 12, 1),
    )
    with pytest.raises(UnknownField):
        prepare(unknown, FROZEN)
    empty = DayValueRows(
        CONSTRAINT_BREAKDOWN_2024_25, (), "Date", date(2026, 12, 1), date(2026, 12, 1)
    )
    with pytest.raises(AccessError):
        prepare(empty, FROZEN)
    backwards = _breakdown(date(2026, 12, 2), date(2026, 12, 1))
    with pytest.raises(AccessError):
        prepare(backwards, FROZEN)
