"""Tests for the probe: metadata only, printed sorted."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from cmpd.access import Response
from cmpd.probe import RANGE_KEYS, format_rows, main


def test_format_rows_sorts_by_first_key() -> None:
    lines = format_rows(
        [
            {
                "Constraint Group": "SEIMPPR23",
                "first_time": "a",
                "last_time": "b",
                "n_rows": 2,
            },
            {
                "Constraint Group": "FLOWSTH",
                "first_time": "c",
                "last_time": "d",
                "n_rows": 1,
            },
        ],
        RANGE_KEYS,
    )
    assert lines == [
        "Constraint Group\tfirst_time\tlast_time\tn_rows",
        "FLOWSTH\tc\td\t1",
        "SEIMPPR23\ta\tb\t2",
    ]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A git repository holding a copy of this repository's config."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "config").mkdir()
    source = Path(__file__).resolve().parents[1] / "config" / "preregistration.yaml"
    shutil.copy(source, tmp_path / "config" / "preregistration.yaml")
    return tmp_path


def _reply(result: object) -> bytes:
    return json.dumps({"success": True, "result": result}).encode()


def test_groups_prints_ranges_and_asks_for_no_values(repo: Path) -> None:
    body = _reply(
        {
            "fields": [{"id": k} for k in RANGE_KEYS],
            "records": [
                {
                    "Constraint Group": "FLOWSTH",
                    "first_time": "x",
                    "last_time": "y",
                    "n_rows": 3,
                }
            ],
        }
    )
    seen: list[str] = []

    def transport(url: str, timeout_s: float) -> Response:
        seen.append(url)
        return Response(200, body)

    out = io.StringIO()
    assert main(["groups"], repo, transport, out) == 0
    assert out.getvalue().splitlines()[-1] == "FLOWSTH\tx\ty\t3"
    assert "Flow_MW" not in seen[0] and "Limit_MW" not in seen[0]


def test_files_prints_names_and_dates(repo: Path) -> None:
    body = _reply(
        {"resources": [{"name": "In Merit 2024-12", "id": "i", "created": "c"}]}
    )
    out = io.StringIO()
    assert (
        main(["files", "skip-rates"], repo, lambda u, t: Response(200, body), out) == 0
    )
    assert out.getvalue().splitlines() == [
        "name\tcreated\tlast_modified\tid",
        "In Merit 2024-12\tc\tNone\ti",
    ]


def test_half_hours_allow_for_clock_changes() -> None:
    from datetime import date

    from cmpd.probe import half_hours_in

    assert half_hours_in(date(2025, 3, 30)) == 46
    assert half_hours_in(date(2025, 10, 26)) == 50
    assert half_hours_in(date(2025, 1, 15)) == 48


def test_summarise_days_classifies_each_day() -> None:
    from datetime import date

    from cmpd.probe import summarise_days

    records = [
        {"day": "2025-03-28T00:00:00", "n_rows": 48},  # complete
        {"day": "2025-03-29T00:00:00", "n_rows": 20},  # partial
        {"day": "2025-03-30T00:00:00", "n_rows": 46},  # complete, clocks go forward
        {"day": "2025-03-31T00:00:00", "n_rows": 49},  # more than expected
    ]
    lines = summarise_days(records, date(2025, 3, 27), date(2025, 3, 31))
    assert lines == [
        "complete\t2",
        "partial\t1",
        "absent\t1",
        "over\t1",
        "partial\t2025-03-29\t20 of 48",
        "absent\t2025-03-27\t0 of 48",
        "over\t2025-03-31\t49 of 48",
    ]


def test_days_command_reads_counts_only(repo: Path) -> None:
    body = _reply(
        {
            "fields": [{"id": "day"}, {"id": "n_rows"}],
            "records": [{"day": "2025-01-02T00:00:00", "n_rows": 48}],
        }
    )
    seen: list[str] = []

    def transport(url: str, timeout_s: float) -> Response:
        seen.append(url)
        return Response(200, body)

    out = io.StringIO()
    argv = ["days", "SEIMPPR23", "2025-01-01", "2025-01-02"]
    assert main(argv, repo, transport, out) == 0
    assert out.getvalue().splitlines()[:3] == ["complete\t1", "partial\t0", "absent\t1"]
    assert "Flow_MW" not in seen[0] and "Limit_MW" not in seen[0]


def test_fields_command_prints_names_only(repo: Path) -> None:
    body = _reply({"fields": [{"id": "bmu"}, {"id": "constraint"}], "records": []})
    out = io.StringIO()
    resource = "26f3a3de-e5fd-43e5-9d8a-d89a9c786812"
    assert main(["fields", resource], repo, lambda u, t: Response(200, body), out) == 0
    assert out.getvalue().splitlines() == ["bmu", "constraint"]


def test_skip_constraints_reads_names_and_months_only(repo: Path) -> None:
    body = _reply(
        {
            "fields": [
                {"id": k} for k in ("constraint", "first_time", "last_time", "n_rows")
            ],
            "records": [
                {
                    "constraint": "SEIMPPR23",
                    "first_time": "2025-01",
                    "last_time": "2026-08",
                    "n_rows": 20,
                }
            ],
        }
    )
    seen: list[str] = []

    def transport(url: str, timeout_s: float) -> Response:
        seen.append(url)
        return Response(200, body)

    out = io.StringIO()
    assert main(["skip-constraints"], repo, transport, out) == 0
    assert out.getvalue().splitlines()[-1] == "SEIMPPR23\t2025-01\t2026-08\t20"
    assert "skipped_volume" not in seen[0] and "skip_rate" not in seen[0]


def test_format_rows_escapes_tabs_and_line_breaks() -> None:
    """A value holding a tab or line break stays in its own column, on one line."""
    lines = format_rows(
        [{"a": "x\ty", "b": "p\nq\r"}, {"a": "back\\slash", "b": "plain"}], ("a", "b")
    )
    assert lines == ["a\tb", "back\\\\slash\tplain", "x\\ty\tp\\nq\\r"]
    assert all(len(line.split("\t")) == 2 for line in lines)
