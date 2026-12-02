"""Tests for Part 2's definitions block (PLAN §5.1-5.6, §5.7 step 3)."""

from __future__ import annotations

import copy
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
import yaml

from cmpd.definitions import DefinitionsError, parse_definitions, read_definitions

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
    assert d.interval_level == Fraction(95, 100)
    assert d.enfield_runs == ("inside", "outside")


def test_bootstrap_settings_are_listed_as_pending_not_defaulted() -> None:
    assert read_definitions(CONFIG).pending == ("replicates", "seed")


def test_definitions_name_the_plan_version() -> None:
    assert _loaded()["definitions"]["plan_version"] == "2.1.12"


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
        (["pivotality", "enfield_runs"], ["inside"]),
    ],
)
def test_a_broken_rule_is_refused(path: list[str], value: object) -> None:
    with pytest.raises(DefinitionsError):
        parse_definitions(_broken(path, value))


def test_a_config_that_is_not_a_mapping_is_refused() -> None:
    with pytest.raises(DefinitionsError):
        parse_definitions(["definitions"])
