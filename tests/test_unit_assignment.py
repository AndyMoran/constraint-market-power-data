"""Tests for Gate 0's unit-assignment check (PLAN §8), from hand tables."""

from __future__ import annotations

import csv
import io
from fractions import Fraction
from pathlib import Path

import pytest
import yaml

from cmpd.probe import main
from cmpd.unit_assignment import (
    Flag,
    Settings,
    Side,
    UnitAssignmentError,
    assess,
    format_report,
    parse_capacity,
    parse_flag,
    parse_side,
    parse_units,
    read_hand_table,
    read_settings,
    sensitivity_units,
    tally,
)

REPO = Path(__file__).resolve().parents[1]
HEADER = (
    "bmu_id",
    "bmrs_name",
    "bmrs_fuel_type",
    "bmrs_gsp_group",
    "generation_capacity_mw",
    "flowsth_side",
    "site",
    "source",
    "side_source",
    "evidence",
    "quality_flag",
)
SENSITIVITIES = [
    "group_rule_as_unassigned",
    "off_diagram_and_name_only_as_unassigned",
    "both",
    "out_of_service_as_unassigned",
    "not_generating_at_registered_mw",
    "provisional_landing_points_as_unassigned",
    "postcode_placements_as_unassigned",
    "ecr_substation_links_as_unassigned",
]
FLAGS = [
    "FIRM",
    "PROVISIONAL: <reason>",
    "GROUP RULE",
    "OFF-DIAGRAM SITE",
    "NAME ONLY",
    "NO SIDE: <reason>",
    "NO MATCH",
    "BRACKETED",
    "EXCLUDED",
]


def _row(
    bmu_id: str,
    mw: str,
    side: str,
    flag: str = "FIRM",
    fuel: str = "",
    evidence: str = "",
) -> dict[str, str]:
    return {
        "bmu_id": bmu_id,
        "bmrs_name": bmu_id,
        "bmrs_fuel_type": fuel,
        "bmrs_gsp_group": "",
        "generation_capacity_mw": mw,
        "flowsth_side": side,
        "site": "",
        "source": "",
        "side_source": "",
        "evidence": evidence,
        "quality_flag": flag,
    }


def _config(bracketed: list[str] | None = None) -> dict[str, object]:
    return {
        "gate0": {
            "forecast_coverage_min_share": 0.95,
            "unit_assignment": {
                "min_assigned_share": 0.95,
                "max_unassigned_share": 0.05,
                "bracketed_units": {"FLOWSTH": bracketed or []},
                "sensitivities": SENSITIVITIES,
                "hand_table_columns": {
                    "reference": [
                        "bmu_id",
                        "bmrs_name",
                        "bmrs_fuel_type",
                        "bmrs_gsp_group",
                        "generation_capacity_mw",
                    ],
                    "placement": [
                        "side",
                        "site",
                        "source",
                        "side_source",
                        "evidence",
                        "quality_flag",
                    ],
                },
                "quality_flags": FLAGS,
            },
            "hand_tables": {"FLOWSTH": "data/reference/table.csv"},
        }
    }


def _write(
    root: Path, rows: list[dict[str, str]], config: dict[str, object] | None = None
) -> Settings:
    (root / "config").mkdir(exist_ok=True)
    (root / "data" / "reference").mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(config or _config(), sort_keys=True)
    (root / "config" / "preregistration.yaml").write_text(text, encoding="utf-8")
    with (root / "data" / "reference" / "table.csv").open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(rows)
    return read_settings(root / "config" / "preregistration.yaml", "FLOWSTH", root)


# --- The share, the checks and the margin ----------------------------------------


def test_exactly_95_percent_passes_with_no_margin(tmp_path: Path) -> None:
    """Relief 95 MW, unassigned 5 MW, north 900 MW: 95 / (95 + 5) = 95%, which
    meets the minimum exactly. North units are left out of the denominator.
    Margin: 95 x 0.05 / 0.95 - 5 = 0 MW."""
    rows = [
        _row("T_A-1", "95", "south"),
        _row("T_B-1", "5", "unassigned", "NO MATCH"),
        _row("T_C-1", "900", "north"),
    ]
    settings = _write(tmp_path, rows)
    result = tally(read_hand_table(settings), settings)
    assert result.assigned_share == Fraction(95, 100)
    assert result.passes
    assert result.margin_mw == 0


def test_just_under_95_percent_fails(tmp_path: Path) -> None:
    """Relief 94 MW, unassigned 6 MW: 94%, below 95%; margin 94/19 - 6 < 0."""
    rows = [
        _row("T_A-1", "94", "south"),
        _row("T_B-1", "6", "unassigned", "NO SIDE: off diagram"),
    ]
    settings = _write(tmp_path, rows)
    result = tally(read_hand_table(settings), settings)
    assert not result.passes
    assert result.margin_mw < 0


def test_excluded_units_are_left_out(tmp_path: Path) -> None:
    """An excluded 500 MW unit does not enter the share: 100 / 100 = 100%."""
    rows = [
        _row("T_A-1", "100", "south"),
        _row("T_X-1", "500", "excluded", "EXCLUDED", evidence="Out of service: ..."),
    ]
    settings = _write(tmp_path, rows)
    assert tally(read_hand_table(settings), settings).assigned_share == 1


def test_empty_denominator_raises(tmp_path: Path) -> None:
    settings = _write(tmp_path, [_row("T_C-1", "10", "north")])
    with pytest.raises(UnitAssignmentError, match="no relief-side"):
        _ = tally(read_hand_table(settings), settings).assigned_share


# --- Bracketed units ---------------------------------------------------------------


def test_bracketed_unit_scored_three_ways(tmp_path: Path) -> None:
    """Relief 96, unassigned 1, bracketed 10.
    Left out or outside: 96 / 97 = 98.97%. Inside: 106 / 107 = 99.07%.
    Unassigned: 96 / 107 = 89.72%, a fail."""
    rows = [
        _row("T_A-1", "96", "south"),
        _row("T_B-1", "1", "unassigned", "NO MATCH"),
        _row("T_E-1", "10", "unassigned", "BRACKETED: split site"),
    ]
    settings = _write(tmp_path, rows, _config(["T_E-1"]))
    report = assess(read_hand_table(settings), settings)
    assert report.main.assigned_share == Fraction(96, 97)
    shares = [run.tally.assigned_share for run in report.bracket_runs]
    assert shares == [Fraction(106, 107), Fraction(96, 97), Fraction(96, 107)]
    assert [run.tally.passes for run in report.bracket_runs] == [True, True, False]


def test_bracketed_unit_missing_from_table_raises(tmp_path: Path) -> None:
    with pytest.raises(UnitAssignmentError, match="bracketed but not in the table"):
        settings = _write(tmp_path, [_row("T_A-1", "1", "south")], _config(["T_E"]))
        read_hand_table(settings)


def test_bracketed_flag_without_config_raises(tmp_path: Path) -> None:
    rows = [_row("T_E-1", "10", "unassigned", "BRACKETED")]
    settings = _write(tmp_path, rows)
    with pytest.raises(UnitAssignmentError, match="BRACKETED flag and config"):
        read_hand_table(settings)


# --- Sensitivities -------------------------------------------------------------------


def _sensitivity_table(tmp_path: Path) -> Settings:
    rows = [
        _row("T_A-1", "900", "south"),
        _row("E_G-1", "20", "south", "GROUP RULE"),
        _row("E_N-1", "30", "north", "GROUP RULE"),
        _row("T_O-1", "40", "north", "OFF-DIAGRAM SITE"),
        _row("T_W-1", "15", "south", "PROVISIONAL: landing", fuel="WIND"),
        _row("E_P-1", "5", "south", "PROVISIONAL: ASSET MISMATCH (GSP stands)"),
        _row("E_Q-1", "4", "north", "PROVISIONAL: POSTCODE DISTRICT"),
        _row("E_L-1", "3", "south", "PROVISIONAL link"),
        _row("E_S-1", "2", "north", "PROVISIONAL: VIA ECR SUBSTATION (lower voltage)"),
        _row("T_X-1", "50", "excluded", "EXCLUDED", evidence="Out of service: no TEC"),
        _row("T_D-1", "6", "excluded", "EXCLUDED", evidence="Not generating plant: x"),
        _row("T_U-1", "10", "unassigned", "NO MATCH"),
    ]
    return _write(tmp_path, rows)


def test_each_sensitivity_moves_its_units(tmp_path: Path) -> None:
    settings = _sensitivity_table(tmp_path)
    units = read_hand_table(settings)
    expected = {
        "group_rule_as_unassigned": {"E_G-1", "E_N-1"},
        "off_diagram_and_name_only_as_unassigned": {"T_O-1"},
        "both": {"E_G-1", "E_N-1", "T_O-1"},
        "out_of_service_as_unassigned": {"T_X-1"},
        "not_generating_at_registered_mw": {"T_D-1"},
        "provisional_landing_points_as_unassigned": {"T_W-1"},
        "postcode_placements_as_unassigned": {"E_P-1", "E_Q-1"},
        "ecr_substation_links_as_unassigned": {"E_S-1"},
    }
    for name, ids in expected.items():
        assert sensitivity_units(name, units) == frozenset(ids), name


def test_group_rule_sensitivity_by_hand(tmp_path: Path) -> None:
    """Main: relief 900+20+15+5+3 = 943, unassigned 10: 943/953.
    Group rule refused: the south 20 leaves the relief side, and both group-rule
    units (20 + 30) become unassigned: 923 / (923 + 10 + 50) = 923/983."""
    settings = _sensitivity_table(tmp_path)
    report = assess(read_hand_table(settings), settings)
    assert report.main.assigned_share == Fraction(943, 953)
    group_rule = report.sensitivities[0]
    assert group_rule.name == "group_rule_as_unassigned"
    assert group_rule.tally.assigned_share == Fraction(923, 983)


def test_unknown_sensitivity_raises(tmp_path: Path) -> None:
    settings = _sensitivity_table(tmp_path)
    with pytest.raises(UnitAssignmentError, match="unknown sensitivity"):
        sensitivity_units("all_as_south", read_hand_table(settings))


# --- Binding judgments -------------------------------------------------------------


def test_binding_names_judgments_only(tmp_path: Path) -> None:
    """Relief 96 firm + 2 provisional, unassigned 1: 98/99, margin 98/19 - 1.
    Refusing the provisional 2 MW: 96/99 = 96.97%, a pass, so not binding.
    Refusing the excluded 8 MW: 98/107 = 91.6%, a fail, so binding.
    The firm 96 MW station is never named, but is counted in firm_over_margin."""
    rows = [
        _row("T_A-1", "96", "south"),
        _row("T_P-1", "2", "south", "PROVISIONAL: landing"),
        _row("T_U-1", "1", "unassigned", "NO MATCH"),
        _row("T_X-1", "8", "excluded", "EXCLUDED", evidence="Out of service: y"),
    ]
    settings = _write(tmp_path, rows)
    report = assess(read_hand_table(settings), settings)
    assert [b.name for b in report.binding] == ["T_X"]
    lines = format_report(report)
    assert "firm_over_margin\t1 stations\tlargest 96.000" in lines
    assert any(line.startswith("binding\tT_X\t8.000\tEXCLUDED") for line in lines)


def test_firm_with_a_note_is_a_judgment(tmp_path: Path) -> None:
    """A firm flag with a note other than Scotland or 'side' is tested."""
    rows = [
        _row("T_A-1", "50", "south"),
        _row("T_C-1", "50", "south", "FIRM (landing point from a council page)"),
        _row("T_S-1", "60", "north", "FIRM (Scotland)"),
        _row("T_L-1", "70", "north", "FIRM side; PROVISIONAL link"),
    ]
    settings = _write(tmp_path, rows)
    units = {u.bmu_id: u for u in read_hand_table(settings)}
    assert units["T_C-1"].is_judgment
    assert not units["T_S-1"].is_judgment
    assert not units["T_L-1"].is_judgment
    assert not units["T_A-1"].is_judgment


# --- Malformed tables and config ---------------------------------------------------


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([_row("", "1", "south")], "no BM unit ID"),
        ([_row("T_A-1", "1", "south"), _row("T_A-1", "1", "south")], "listed twice"),
        ([_row("T_A-1", "x", "south")], "capacity not a number"),
        ([_row("T_A-1", "-1", "south")], "capacity out of range"),
        ([_row("T_A-1", "NaN", "south")], "capacity out of range"),
        ([_row("T_A-1", "1", "inside")], "is not one of FLOWSTH's"),
        ([_row("T_A-1", "1", "south", "MAYBE")], "not in the config's list"),
        ([_row("T_A-1", "1", "south", "NO MATCH")], "placed but flagged"),
        ([_row("T_A-1", "1", "unassigned", "FIRM")], "unassigned but flagged"),
        ([_row("T_A-1", "1", "excluded", "FIRM")], "EXCLUDED flag disagree"),
        ([_row("T_A-1", "1", "south", "EXCLUDED")], "placed but flagged"),
        (
            [_row("T_A-1", "1", "excluded", "EXCLUDED", evidence="Closed")],
            "without a stated reason",
        ),
    ],
)
def test_bad_rows_raise(
    tmp_path: Path, rows: list[dict[str, str]], message: str
) -> None:
    settings = _write(tmp_path, rows)
    with pytest.raises(UnitAssignmentError, match=message):
        read_hand_table(settings)


def test_missing_column_raises(tmp_path: Path) -> None:
    settings = _write(tmp_path, [_row("T_A-1", "1", "south")])
    text = settings.table.read_text(encoding="utf-8").replace("side_source", "other")
    settings.table.write_text(text, encoding="utf-8")
    with pytest.raises(UnitAssignmentError, match="missing"):
        read_hand_table(settings)


def test_empty_table_gives_no_units(tmp_path: Path) -> None:
    settings = _write(tmp_path, [])
    assert read_hand_table(settings) == ()


def test_parse_helpers() -> None:
    assert parse_capacity(" 12.5 ", "T_A-1") == Fraction(25, 2)
    assert parse_side("north", "FLOWSTH", "T_A-1") is Side.OTHER
    assert parse_side("inside", "SEIMPPR23", "T_A-1") is Side.RELIEF
    heads = ["FIRM", "PROVISIONAL", "NO SIDE"]
    assert parse_flag("PROVISIONAL link", heads) is Flag.PROVISIONAL
    with pytest.raises(UnitAssignmentError, match="head unknown"):
        parse_flag("SOMETIMES", ["SOMETIMES"])


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"min_assigned_share": 1.5}, "out of range"),
        ({"min_assigned_share": True}, "not a number"),
        ({"sensitivities": "both"}, "list of strings"),
        ({"hand_table_columns": None}, "missing or not a mapping"),
    ],
)
def test_bad_config_raises(
    tmp_path: Path, change: dict[str, object], message: str
) -> None:
    config = _config()
    gate0 = config["gate0"]
    assert isinstance(gate0, dict)
    gate0["unit_assignment"].update(change)
    with pytest.raises(UnitAssignmentError, match=message):
        _write(tmp_path, [_row("T_A-1", "1", "south")], config)


def test_unknown_group_and_missing_table_raise(tmp_path: Path) -> None:
    _write(tmp_path, [_row("T_A-1", "1", "south")])
    config_path = tmp_path / "config" / "preregistration.yaml"
    with pytest.raises(UnitAssignmentError, match="unknown group"):
        read_settings(config_path, "SEIMP", tmp_path)
    with pytest.raises(UnitAssignmentError, match="no hand table for SEIMPPR23"):
        read_settings(config_path, "SEIMPPR23", tmp_path)


def test_parse_units_sorts_by_id(tmp_path: Path) -> None:
    settings = _write(tmp_path, [])
    rows = [_row("T_B-1", "1", "south"), _row("T_A-1", "1", "south")]
    assert [u.bmu_id for u in parse_units(rows, settings)] == ["T_A-1", "T_B-1"]


# --- The committed hand tables: PLAN §8's Gate 0 results ---------------------------


@pytest.mark.parametrize(
    ("group", "expected"),
    [
        (
            "SEIMPPR23",
            {
                "assigned_share": "1.0000",
                "result": "pass",
                "bracket\tT_EECL-1 on relief side": "1.0000",
                "bracket\tT_EECL-1 unassigned": "0.9441",
                "sensitivity\tpostcode_placements_as_unassigned": "0.9818",
            },
        ),
        (
            "FLOWSTH",
            {
                "assigned_share": "0.9819",
                "result": "pass",
                "sensitivity\tgroup_rule_as_unassigned": "0.9575",
                "sensitivity\tboth": "0.9438",
                "sensitivity\tout_of_service_as_unassigned": "0.9656",
                "sensitivity\tecr_substation_links_as_unassigned": "0.9712",
            },
        ),
    ],
)
def test_committed_tables_reproduce_gate0_results(
    group: str, expected: dict[str, str]
) -> None:
    """PLAN §8, Gate 0 results of 30 November 2026, from the committed tables.

    Neither group has a single binding placement: no one judgment, refused
    alone, makes it fail."""
    out = io.StringIO()
    assert main(["unit-assignment", group], repo_root=REPO, out=out) == 0
    lines = out.getvalue().splitlines()
    for key, value in expected.items():
        hits = [line for line in lines if line.startswith(key + "\t")]
        assert len(hits) == 1, key
        assert value in hits[0].split("\t"), (key, hits[0])
    assert not [line for line in lines if line.startswith("binding\t")]
