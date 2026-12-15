"""Part 2's definitions, read and checked from the config.

PLAN §5.1-5.6, committed at §5.7 step 3. The `definitions` block of
config/preregistration.yaml holds the rules; this module loads the parts the
pipeline computes with, checks each against its allowed range or values, and
refuses a config that breaks one. Every number here comes from the config,
never from the code (CODING §2.7).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import yaml

SIGNS = frozenset({"positive", "negative"})
VIEWS = ("V0", "V1", "V2")
ENFIELD_RUNS = ("inside", "outside")
HEADROOM_RULE = "sum_offer_pair_levels_capped_at_mel_minus_pn_floored_at_zero"
BOOTSTRAP_RULES = {
    "method": "block_bootstrap_by_day",
    "resample": "every_day_of_the_window_with_replacement",
    "statistic": "pooled_numerator_over_pooled_denominator",
    "bounds": "percentile",
    "draws": "shared_by_every_view_metric_slice_and_enfield_run",
    "empty_denominator": "counted_and_reported",
}
KNOWN_ANSWER_STREAMS = "seed_sequence_child_i_for_run_i"


class DefinitionsError(Exception):
    """The config's definitions block is missing a rule or breaks one."""


@dataclass(frozen=True)
class GroupRule:
    """A constraint group, the side that relieves it, and its scoring sign."""

    code: str
    relief_side: str
    scoring_flow_sign: str


@dataclass(frozen=True)
class Bootstrap:
    """The interval's bootstrap settings (PLAN §5.5), fixed before Gate 1."""

    level: Fraction
    replicates: int
    seed: int
    sensitivity_block_days: int


@dataclass(frozen=True)
class KnownAnswer:
    """How often each synthetic group runs, and its seed (PLAN §7)."""

    runs: int
    seed: int
    pass_band: Fraction


@dataclass(frozen=True)
class Definitions:
    """The rules Part 2 computes with (PLAN §5.1-5.6)."""

    primary: GroupRule
    negative_control: GroupRule
    excluded_codes: frozenset[str]
    max_pivotal_share_v0: Fraction
    min_flow_to_limit_ratio: Fraction
    require_so_flag: bool
    min_r_mwh: Fraction
    r_scale_sensitivities: tuple[Fraction, ...]
    gate_closure_minutes_before_start: int
    offer_headroom_rule: str
    views: tuple[str, ...]
    v1_declaration_cut: Fraction
    pivotal_below: Fraction
    jointly_pivotal_k: tuple[int, ...]
    interval: Bootstrap
    enfield_runs: tuple[str, ...]


def _block(raw: Mapping[str, object], key: str, where: str) -> Mapping[str, object]:
    value = raw.get(key)
    if not isinstance(value, dict):
        raise DefinitionsError(f"{where}.{key}: missing or not a mapping")
    return value


def _number(raw: Mapping[str, object], key: str, where: str) -> Fraction:
    value = raw.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DefinitionsError(f"{where}.{key}: not a number: {value!r}")
    return Fraction(str(value))


def _whole(raw: Mapping[str, object], key: str, where: str, least: int) -> int:
    value = raw.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < least:
        raise DefinitionsError(f"{where}.{key}: not an integer >= {least}: {value!r}")
    return value


def _share(raw: Mapping[str, object], key: str, where: str) -> Fraction:
    value = _number(raw, key, where)
    if not 0 < value <= 1:
        raise DefinitionsError(f"{where}.{key}: {value} is not in (0, 1]")
    return value


def _group(raw: Mapping[str, object], key: str) -> GroupRule:
    block = _block(raw, key, "groups")
    code, side, sign = (
        block.get("code"),
        block.get("relief_side"),
        block.get("scoring_flow_sign"),
    )
    if not isinstance(code, str) or not code:
        raise DefinitionsError(f"groups.{key}.code: missing")
    if not isinstance(side, str) or not side:
        raise DefinitionsError(f"groups.{key}.relief_side: missing")
    if sign not in SIGNS:
        raise DefinitionsError(f"groups.{key}.scoring_flow_sign: {sign!r}")
    return GroupRule(code, side, str(sign))


def _groups(raw: Mapping[str, object]) -> tuple[GroupRule, GroupRule, frozenset[str]]:
    groups = _block(raw, "groups", "definitions")
    primary = _group(groups, "primary")
    control = _group(groups, "negative_control")
    excluded_raw = groups.get("excluded_codes")
    if not isinstance(excluded_raw, list) or not all(
        isinstance(c, str) for c in excluded_raw
    ):
        raise DefinitionsError("groups.excluded_codes: not a list of codes")
    excluded = frozenset(str(c) for c in excluded_raw)
    if primary.code == control.code:
        raise DefinitionsError("groups: primary and negative control are the same")
    if {primary.code, control.code} & excluded:
        raise DefinitionsError("groups: a scored group is also excluded")
    return primary, control, excluded


def _scales(raw: Mapping[str, object]) -> tuple[Fraction, ...]:
    values = raw.get("r_scale_sensitivities")
    if not isinstance(values, list) or not values:
        raise DefinitionsError("relief_actions.r_scale_sensitivities: not a list")
    scales = tuple(_number({"x": v}, "x", "r_scale") for v in values)
    if any(s <= 0 or s == 1 for s in scales):
        raise DefinitionsError("relief_actions.r_scale_sensitivities: need > 0, != 1")
    return scales


def _offered(raw: Mapping[str, object]) -> tuple[int, str, tuple[str, ...], Fraction]:
    offered = _block(raw, "offered_energy", "definitions")
    minutes = offered.get("gate_closure_minutes_before_start")
    if isinstance(minutes, bool) or not isinstance(minutes, int) or minutes <= 0:
        raise DefinitionsError("offered_energy.gate_closure_minutes_before_start")
    rule = offered.get("offer_headroom")
    if rule != HEADROOM_RULE:
        raise DefinitionsError(f"offered_energy.offer_headroom: {rule!r}")
    views = _block(offered, "views", "offered_energy")
    if tuple(sorted(views)) != VIEWS:
        raise DefinitionsError(f"offered_energy.views: {sorted(views)}")
    sens = _block(offered, "sensitivities", "offered_energy")
    cut = _number(sens, "v1_declaration_cut", "offered_energy.sensitivities")
    if not 0 < cut < 1:
        raise DefinitionsError("offered_energy.sensitivities.v1_declaration_cut")
    return minutes, HEADROOM_RULE, VIEWS, cut


def _bootstrap(interval: Mapping[str, object]) -> Bootstrap:
    where = "pivotality.interval"
    for key, rule in BOOTSTRAP_RULES.items():
        if interval.get(key) != rule:
            raise DefinitionsError(f"{where}.{key}: {interval.get(key)!r}")
    level = _share(interval, "level", where)
    if level == 1:
        raise DefinitionsError(f"{where}.level must be below 1")
    return Bootstrap(
        level=level,
        replicates=_whole(interval, "replicates", where, 1),
        seed=_whole(interval, "seed", where, 0),
        sensitivity_block_days=_whole(interval, "sensitivity_block_days", where, 2),
    )


def _pivotality(
    raw: Mapping[str, object],
) -> tuple[Fraction, tuple[int, ...], Bootstrap, tuple[str, ...]]:
    piv = _block(raw, "pivotality", "definitions")
    below = _number(piv, "pivotal_below", "pivotality")
    if below <= 0:
        raise DefinitionsError("pivotality.pivotal_below must be above zero")
    k_raw = piv.get("jointly_pivotal_k")
    if not isinstance(k_raw, list) or not all(
        isinstance(k, int) and not isinstance(k, bool) and k >= 2 for k in k_raw
    ):
        raise DefinitionsError("pivotality.jointly_pivotal_k: integers of 2 or more")
    interval = _bootstrap(_block(piv, "interval", "pivotality"))
    runs = piv.get("enfield_runs")
    if not isinstance(runs, list) or tuple(runs) != ENFIELD_RUNS:
        raise DefinitionsError(f"pivotality.enfield_runs: {runs!r}")
    return below, tuple(int(k) for k in k_raw), interval, ENFIELD_RUNS


def parse_definitions(loaded: object) -> Definitions:
    """Check a loaded config's definitions block and return its rules.

    PLAN §5.1-5.6. Raises DefinitionsError on any missing rule or value out
    of range. No setting is filled with a default.
    """
    if not isinstance(loaded, dict):
        raise DefinitionsError("config is not a mapping")
    raw = _block(loaded, "definitions", "config")
    primary, control, excluded = _groups(raw)
    control_block = _block(_block(raw, "groups", "definitions"), "negative_control", "")
    near = _block(raw, "near_limit", "definitions")
    relief = _block(raw, "relief_actions", "definitions")
    so_flag = relief.get("require_so_flag")
    if not isinstance(so_flag, bool):
        raise DefinitionsError("relief_actions.require_so_flag: not true or false")
    min_r = _number(relief, "min_r_mwh", "relief_actions")
    if min_r <= 0:
        raise DefinitionsError("relief_actions.min_r_mwh must be above zero")
    minutes, rule, views, cut = _offered(raw)
    below, k, interval, runs = _pivotality(raw)
    return Definitions(
        primary=primary,
        negative_control=control,
        excluded_codes=excluded,
        max_pivotal_share_v0=_share(
            control_block, "max_pivotal_share_v0", "groups.negative_control"
        ),
        min_flow_to_limit_ratio=_share(near, "min_flow_to_limit_ratio", "near_limit"),
        require_so_flag=so_flag,
        min_r_mwh=min_r,
        r_scale_sensitivities=_scales(relief),
        gate_closure_minutes_before_start=minutes,
        offer_headroom_rule=rule,
        views=views,
        v1_declaration_cut=cut,
        pivotal_below=below,
        jointly_pivotal_k=k,
        interval=interval,
        enfield_runs=runs,
    )


COMPLEMENTARY_RULE = "withhold_any_cell_recoverable_from_a_published_total"


@dataclass(frozen=True)
class DisclosureRules:
    """PLAN §10's thresholds for Part 2's public results."""

    min_gas_portfolios: int
    min_peaker_portfolios: int
    joint_extra_gas_portfolios: int
    min_battery_lead_parties: int | None = None  # the event audit's floor only


def parse_disclosure(loaded: object) -> DisclosureRules:
    """Check a loaded config's definitions.disclosure block (PLAN §10)."""
    if not isinstance(loaded, dict):
        raise DefinitionsError("config is not a mapping")
    raw = _block(_block(loaded, "definitions", "config"), "disclosure", "definitions")
    if raw.get("complementary") != COMPLEMENTARY_RULE:
        raise DefinitionsError(
            f"disclosure.complementary: {raw.get('complementary')!r}"
        )
    where = "definitions.disclosure"
    return DisclosureRules(
        min_gas_portfolios=_whole(raw, "min_gas_portfolios", where, 1),
        min_peaker_portfolios=_whole(raw, "min_peaker_portfolios", where, 1),
        joint_extra_gas_portfolios=_whole(raw, "joint_extra_gas_portfolios", where, 0),
    )


def read_disclosure(config_path: Path) -> DisclosureRules:
    """Read and check the definitions.disclosure block of the config file."""
    return parse_disclosure(yaml.safe_load(config_path.read_text(encoding="utf-8")))


def read_definitions(config_path: Path) -> Definitions:
    """Read and check the definitions block of the config file."""
    return parse_definitions(yaml.safe_load(config_path.read_text(encoding="utf-8")))


def parse_known_answer(loaded: object) -> KnownAnswer:
    """Check a loaded config's known_answer block and return its settings.

    PLAN §7. Raises DefinitionsError on a missing or out-of-range setting.
    """
    if not isinstance(loaded, dict):
        raise DefinitionsError("config is not a mapping")
    raw = _block(loaded, "known_answer", "config")
    if raw.get("streams") != KNOWN_ANSWER_STREAMS:
        raise DefinitionsError(f"known_answer.streams: {raw.get('streams')!r}")
    return KnownAnswer(
        runs=_whole(raw, "runs", "known_answer", 1),
        seed=_whole(raw, "seed", "known_answer", 0),
        pass_band=_share(raw, "pass_band", "known_answer"),
    )


def read_known_answer(config_path: Path) -> KnownAnswer:
    """Read and check the known_answer block of the config file."""
    return parse_known_answer(yaml.safe_load(config_path.read_text(encoding="utf-8")))


TESTABLE = ("E1", "E2", "E3", "E4")
UNTESTABLE = ("E5", "E6", "E7", "E8")
HEADLINE_RULE = "one_battery_with_all_of_E1_to_E4_ruled_out"
CANNOT_BE_TESTED = "cannot_be_tested"


@dataclass(frozen=True)
class EventAuditRules:
    """The event audit's fixed rules (PLAN §5.7, step 4)."""

    group: str
    require_so_flag: bool
    testable: tuple[str, ...]
    untestable: tuple[str, ...]
    e2_clauses: tuple[str, ...]
    headline_rule: str
    energy_tolerance_mwh: Fraction
    price_tolerance_gbp_per_mwh: Fraction
    min_gas_portfolios: int
    min_battery_lead_parties: int
    min_peaker_portfolios: int


def _count(raw: Mapping[str, object], key: str) -> int:
    value = raw.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise DefinitionsError(f"event_audit.disclosure.{key}: {value!r}")
    return value


def _tests(raw: Mapping[str, object]) -> tuple[str, ...]:
    tests = _block(raw, "tests", "event_audit")
    if tuple(sorted(tests)) != TESTABLE + UNTESTABLE:
        raise DefinitionsError(f"event_audit.tests: {sorted(tests)}")
    for name in TESTABLE:
        _ = _block(tests, name, "event_audit.tests")
    for name in UNTESTABLE:
        entry = tests[name]
        result = entry.get("result") if isinstance(entry, dict) else entry
        if result != CANNOT_BE_TESTED:
            raise DefinitionsError(f"event_audit.tests.{name}: must be untestable")
    clauses = _block(tests, "E2", "event_audit.tests").get("not_ruled_out_when_any")
    if not isinstance(clauses, list) or len(clauses) != 2:
        raise DefinitionsError("event_audit.tests.E2: needs its two clauses")
    return tuple(str(c) for c in clauses)


def parse_event_audit(loaded: object, definitions: Definitions) -> EventAuditRules:
    """Check the event_audit block against the definitions and return its rules.

    PLAN §5.7. The group must be Part 2's primary group, the system-action
    flag must match R's, E1-E4 must be tests and E5-E8 untestable, and the
    headline count must need one battery with all four ruled out.
    """
    if not isinstance(loaded, dict):
        raise DefinitionsError("config is not a mapping")
    raw = _block(loaded, "event_audit", "config")
    group = raw.get("group")
    if group != definitions.primary.code:
        raise DefinitionsError(f"event_audit.group: {group!r}")
    event = _block(raw, "event", "event_audit")
    acceptance = _block(event, "gas_acceptance", "event_audit.event")
    so_flag = acceptance.get("require_so_flag")
    if so_flag is not definitions.require_so_flag:
        raise DefinitionsError("event_audit: system-action flag differs from R's")
    mixed = _block(event, "mixed_gas_and_storage", "event_audit.event")
    if mixed.get("primary") != "neither_p_nor_b_listed_with_reason":
        raise DefinitionsError("event_audit.event.mixed_gas_and_storage.primary")
    with_pv = _block(event, "storage_with_pv", "event_audit.event")
    if with_pv.get("primary") != "counted_as_b" or not with_pv.get("sensitivity"):
        raise DefinitionsError("event_audit.event.storage_with_pv")
    untyped = _block(event, "no_register_plant_type", "event_audit.event")
    if untyped.get(
        "primary"
    ) != "neither_p_nor_b_listed_with_reason" or not untyped.get("sensitivity"):
        raise DefinitionsError("event_audit.event.no_register_plant_type")
    if event.get("unit_of_count") != "t_p":
        raise DefinitionsError("event_audit.event.unit_of_count must be t_p")
    clauses = _tests(raw)
    aggregation = _block(raw, "aggregation", "event_audit")
    if aggregation.get("headline") != HEADLINE_RULE:
        raise DefinitionsError(f"event_audit.aggregation.headline: {aggregation!r}")
    tolerances = _block(raw, "tolerances", "event_audit")
    energy = _number(tolerances, "energy_mwh", "event_audit.tolerances")
    price = _number(tolerances, "price_gbp_per_mwh", "event_audit.tolerances")
    if energy <= 0 or price <= 0:
        raise DefinitionsError("event_audit.tolerances must be above zero")
    disclosure = _block(raw, "disclosure", "event_audit")
    return EventAuditRules(
        group=str(group),
        require_so_flag=bool(so_flag),
        testable=TESTABLE,
        untestable=UNTESTABLE,
        e2_clauses=clauses,
        headline_rule=HEADLINE_RULE,
        energy_tolerance_mwh=energy,
        price_tolerance_gbp_per_mwh=price,
        min_gas_portfolios=_count(disclosure, "min_gas_portfolios"),
        min_battery_lead_parties=_count(disclosure, "min_battery_lead_parties"),
        min_peaker_portfolios=_count(
            disclosure, "min_peaker_portfolios_for_peaker_counts"
        ),
    )


def read_event_audit(config_path: Path) -> EventAuditRules:
    """Read and check the event_audit block of the config file."""
    loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    return parse_event_audit(loaded, parse_definitions(loaded))
