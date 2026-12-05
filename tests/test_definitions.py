"""Tests for Part 2's definitions block (PLAN §5.1-5.6, §5.7 step 3)."""

from __future__ import annotations

import copy
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
import yaml

from cmpd.definitions import (
    DefinitionsError,
    parse_definitions,
    parse_event_audit,
    parse_known_answer,
    read_definitions,
    read_event_audit,
    read_known_answer,
)

CONFIG = Path(__file__).resolve().parents[1] / "config" / "preregistration.yaml"


def _loaded() -> dict[str, Any]:
    loaded = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def test_repository_definitions_match_the_plan() -> None:
    """Each value is the one PLAN §5.1-5.6 states."""
    d = read_definitions(CONFIG)
    assert (d.primary.code, d.primary.relief_side) == ("SEIMPPR23", "inside")
    assert (d.negative_control.code, d.negative_control.relief_side) == (
        "FLOWSTH",
        "south",
    )
    assert d.primary.scoring_flow_sign == d.negative_control.scoring_flow_sign
    assert d.primary.scoring_flow_sign == "positive"
    assert d.excluded_codes == {"SEIMPPR21", "SEIMPPR33", "SEIMP"}
    assert d.max_pivotal_share_v0 == Fraction(1, 100)
    assert d.min_flow_to_limit_ratio == Fraction(98, 100)
    assert d.require_so_flag
    assert d.min_r_mwh == 1
    assert d.r_scale_sensitivities == (Fraction(4, 5), Fraction(6, 5))
    assert d.gate_closure_minutes_before_start == 60
    assert d.views == ("V0", "V1", "V2")
    assert d.v1_declaration_cut == Fraction(1, 4)
    assert d.pivotal_below == 1
    assert d.jointly_pivotal_k == (2, 3)
    assert d.interval.level == Fraction(95, 100)
    assert d.enfield_runs == ("inside", "outside")


def test_bootstrap_settings_match_the_plan() -> None:
    interval = read_definitions(CONFIG).interval
    assert (interval.replicates, interval.seed) == (10000, 20261204)
    assert interval.sensitivity_block_days == 7


def test_known_answer_settings_match_the_plan() -> None:
    settings = read_known_answer(CONFIG)
    assert (settings.runs, settings.seed) == (100, 20261205)
    assert settings.pass_band == Fraction(2, 100)


def test_definitions_name_the_plan_version() -> None:
    assert _loaded()["definitions"]["plan_version"] == "2.1.24"


def _broken(path: list[str], value: object) -> dict[str, Any]:
    loaded = copy.deepcopy(_loaded())
    node = loaded["definitions"]
    for key in path[:-1]:
        node = node[key]
    if value is _DELETE:
        del node[path[-1]]
    else:
        node[path[-1]] = value
    return loaded


_DELETE = object()


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (["groups"], _DELETE),
        (["groups", "primary", "scoring_flow_sign"], "inwards"),
        (["groups", "primary", "code"], ""),
        (["groups", "negative_control", "code"], "SEIMPPR23"),
        (["groups", "excluded_codes"], ["SEIMPPR23"]),
        (["groups", "excluded_codes"], "SEIMP"),
        (["groups", "negative_control", "max_pivotal_share_v0"], 0),
        (["near_limit", "min_flow_to_limit_ratio"], 1.5),
        (["near_limit", "min_flow_to_limit_ratio"], True),
        (["relief_actions", "require_so_flag"], "yes"),
        (["relief_actions", "min_r_mwh"], 0),
        (["relief_actions", "r_scale_sensitivities"], [1.0]),
        (["relief_actions", "r_scale_sensitivities"], []),
        (["offered_energy", "gate_closure_minutes_before_start"], 0),
        (["offered_energy", "offer_headroom"], "min_highest_level_and_mel_minus_pn"),
        (["offered_energy", "views"], {"V0": {}, "V1": {}}),
        (["offered_energy", "sensitivities", "v1_declaration_cut"], 1.0),
        (["pivotality", "pivotal_below"], 0),
        (["pivotality", "jointly_pivotal_k"], [1, 2]),
        (["pivotality", "interval", "level"], 95),
        (["pivotality", "interval", "level"], 1),
        (["pivotality", "interval", "replicates"], None),
        (["pivotality", "interval", "replicates"], 0),
        (["pivotality", "interval", "replicates"], 1e4),
        (["pivotality", "interval", "replicates"], True),
        (["pivotality", "interval", "seed"], None),
        (["pivotality", "interval", "seed"], -1),
        (["pivotality", "interval", "seed"], "20261204"),
        (["pivotality", "interval", "bounds"], "bca"),
        (["pivotality", "interval", "draws"], "separate_for_each_view"),
        (["pivotality", "interval", "resample"], _DELETE),
        (["pivotality", "interval", "sensitivity_block_days"], 1),
        (["pivotality", "enfield_runs"], ["inside"]),
    ],
)
def test_a_broken_rule_is_refused(path: list[str], value: object) -> None:
    with pytest.raises(DefinitionsError):
        parse_definitions(_broken(path, value))


def test_a_config_that_is_not_a_mapping_is_refused() -> None:
    with pytest.raises(DefinitionsError):
        parse_definitions(["definitions"])


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("runs", 0),
        ("runs", None),
        ("seed", None),
        ("seed", 1.5),
        ("streams", "one_stream_for_every_run"),
        ("pass_band", 0),
        ("pass_band", None),
    ],
)
def test_a_broken_known_answer_setting_is_refused(key: str, value: object) -> None:
    loaded = copy.deepcopy(_loaded())
    loaded["known_answer"][key] = value
    with pytest.raises(DefinitionsError):
        parse_known_answer(loaded)


def test_a_missing_known_answer_block_is_refused() -> None:
    loaded = copy.deepcopy(_loaded())
    del loaded["known_answer"]
    with pytest.raises(DefinitionsError):
        parse_known_answer(loaded)


# --- Event audit (PLAN §5.7, step 4) ---------------------------------------


def test_repository_event_audit_matches_the_plan() -> None:
    rules = read_event_audit(CONFIG)
    assert rules.group == "SEIMPPR23"
    assert rules.require_so_flag
    assert rules.testable == ("E1", "E2", "E3", "E4")
    assert rules.untestable == ("E5", "E6", "E7", "E8")
    assert len(rules.e2_clauses) == 2
    assert rules.energy_tolerance_mwh == Fraction(1, 2)
    assert rules.price_tolerance_gbp_per_mwh == Fraction(1, 100)
    assert (
        rules.min_gas_portfolios,
        rules.min_battery_lead_parties,
        rules.min_peaker_portfolios,
    ) == (3, 3, 3)
    assert _loaded()["event_audit"]["plan_version"] == "2.1.16"


def _broken_audit(path: list[str], value: object) -> dict[str, Any]:
    loaded = copy.deepcopy(_loaded())
    node = loaded["event_audit"]
    for key in path[:-1]:
        node = node[key]
    if value is _DELETE:
        del node[path[-1]]
    else:
        node[path[-1]] = value
    return loaded


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (["group"], "FLOWSTH"),
        (["event", "gas_acceptance", "require_so_flag"], False),
        (["event", "unit_of_count"], "t_p_b"),
        (["event", "mixed_gas_and_storage", "primary"], "counted_as_gas_p"),
        (["event", "mixed_gas_and_storage"], _DELETE),
        (["event", "storage_with_pv", "primary"], "neither_p_nor_b_listed_with_reason"),
        (["event", "storage_with_pv", "sensitivity"], None),
        (["event", "storage_with_pv"], _DELETE),
        (["event", "no_register_plant_type", "primary"], "counted_as_b"),
        (["event", "no_register_plant_type"], _DELETE),
        (["tests", "E4"], _DELETE),
        (["tests", "E3"], "cannot_be_tested"),
        (["tests", "E5"], "ruled_out"),
        (["tests", "E7", "result"], "ruled_out"),
        (["tests", "E2", "not_ruled_out_when_any"], ["only_one"]),
        (["aggregation", "headline"], "any_battery_per_explanation"),
        (["tolerances", "energy_mwh"], 0),
        (["tolerances", "price_gbp_per_mwh"], "a penny"),
        (["disclosure", "min_gas_portfolios"], 0),
        (["disclosure", "min_battery_lead_parties"], True),
    ],
)
def test_a_broken_event_audit_rule_is_refused(path: list[str], value: object) -> None:
    loaded = _broken_audit(path, value)
    with pytest.raises(DefinitionsError):
        parse_event_audit(loaded, parse_definitions(loaded))


def test_event_audit_needs_a_mapping() -> None:
    with pytest.raises(DefinitionsError):
        parse_event_audit([], read_definitions(CONFIG))
