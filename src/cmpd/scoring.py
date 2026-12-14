"""Score one plan window from saved records to public shares (PLAN §5, §8, §10).

This joins the window loader (`cmpd.window`) to the scorer (`cmpd.score`)
for a whole plan window and both groups, and writes every result the plan
asks for:

- the coverage check of §8 item 7: at least 95% of each group's near-limit
  half-hours must have complete records, in every main run;
- FLOWSTH's negative control (§5.1): a pivotal share above 1% under V0 in
  its main run means the pipeline is checked before any other result;
- every share of §5.5 under every view, with 95% intervals from the shared
  single-day draws and the 7-day-block sensitivity;
- the count table of §5.5 for every run;
- each labelled sensitivity of §5.2-5.4 as a run of its own;
- §10's disclosure rules, applied by code to the public table.

Deviation D2 (PLAN §14, 6 December 2026): a unit whose only missing record
is part of its MEL, a hole in BMRS's own published data, is bounded rather
than incomplete. Its half-hour is scored when every view's result is the
same for any offered energy between zero and its uncapped offer
(`cmpd.pivotality`); otherwise it stays incomplete. Coverage is reported
under both rules.

Deviation D3 (PLAN §14, 14 December 2026, before any confirmatory value was
read): an adopted battery with no MDO at gate closure is bounded the same
way. `summary.json` counts those half-hours apart, as `bounded_mdo_gap`, in
windows after MDO began.

Runs. SEIMPPR23 is scored with Enfield inside and outside (§8, Gate 0's
bracket), and every sensitivity is run under both placements, because a
SEIMPPR23 result holds only if it holds in both. FLOWSTH's unassigned units
are off the relief side in its main run; a sensitivity places them on it
(§8, unassigned capacity). Each sensitivity changes one thing from the
main run:

- `parent_company`: units grouped by parent (§5.4);
- `v1_declaration_cut`, `capability_without_offer_rule` and
  `interconnectors_at_offered_volume` (§5.3);
- `r_x0.8` and `r_x1.2`, R scaled (§5.2);
- `unstated_fuel_as_gas`: "Oil & AGT", CHP and "Thermal" entries count as
  gas (§5.3, v2.1.24);
- `untyped_storage_as_battery`: Hutton counted as a battery (§5.3).

The SEIMP daily cross-check (§5.1): every SEIMPPR23 share again over the
near-limit half-hours on days with a SEIMP thermal constraint cost above
zero, with how many near-limit half-hours fall on such days and how many
such days have none. Only whether a day's cost is above zero is used. It is
labelled PROVISIONAL until NESO confirms that SEIMP covers SEIMPPR23.

What the output names as missing (PIPELINE_RULES §10): the cross-check
when no costs are saved for the window, and, in a window that ends before
MDO began (25 June 2026), MDO, since every battery is then before its
adoption date (§5.6).

Added after the freeze, before any value in the baseline window was read,
as a logged deviation (PLAN §14, 5 December 2026).

    python -m cmpd.scoring --window baseline
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
from fractions import Fraction
from pathlib import Path
from typing import Any, TextIO

import yaml

from cmpd.access import AccessError, AccessPolicy, DateWindow, read_policy, run_git
from cmpd.bootstrap import Draws, Interval, block_draws, interval, primary_draws
from cmpd.definitions import (
    Definitions,
    DisclosureRules,
    read_definitions,
    read_disclosure,
)
from cmpd.disclosure import Cell, Published, disclose
from cmpd.offered import Sensitivity
from cmpd.pivotality import PeriodScore, Settings, Share, Status, metrics
from cmpd.portfolios import Grouping, UnitRecord
from cmpd.pull import (
    CONFIG,
    DECLARATIONS_FIRST,
    RAW_ROOT,
    REFERENCE_PATH,
    THERMAL_COSTS_FOLDER,
    interconnector_units,
    meta_path,
    plan_window,
)
from cmpd.relief import forecast_count
from cmpd.score import MDO_GAP, Run, UnitRecords, Window, WindowResult, score_window
from cmpd.unit_assignment import Side, read_hand_table, read_settings
from cmpd.window import (
    build_records,
    forecast_rows,
    interconnector_records,
    lead_parties,
    read_parents,
    relief_records,
    unit_parents,
)

FORMAT_VERSION = 1
SCORING_DIR = Path("data/interim/scoring")
PARENTS_PATH = Path("data/reference/parent_companies.csv")
# PLAN §8 item 7: at least 95% of near-limit periods must have complete records.
COMPLETE_MIN_SHARE = Fraction(95, 100)
# PLAN §5.3 names Hutton (E_ARNKB-2) as the unit with no plant type that a
# labelled sensitivity counts as a battery. The hand table's written source,
# an asset record, calls it "Hutton Battery Storage".
UNTYPED_STORAGE = ("E_ARNKB-2",)
BATTERY_ENTRY = "Battery"  # a register word that cmpd.pull.classify reads as storage


class ScoringError(Exception):
    """A scoring run's inputs break a contract the run relies on."""


class UnitSet(Enum):
    """Which units a run counts, and how (PLAN §5.3 sensitivities)."""

    MAIN = "main"
    UNSTATED_FUEL_GAS = "unstated_fuel_as_gas"
    UNTYPED_STORAGE_BATTERY = "untyped_storage_as_battery"


@dataclass(frozen=True)
class RunSpec:
    """One run of one group: its name and what it changes from the main run."""

    name: str
    placement: str  # where the bracketed or unassigned units go
    bracket_inside: bool
    grouping: Grouping = Grouping.LEAD_PARTY
    sensitivity: Sensitivity = Sensitivity.MAIN
    r_scale: Fraction = Fraction(1)
    unit_set: UnitSet = UnitSet.MAIN

    @property
    def label(self) -> str:
        """The run's name and placement, as written in every output."""
        return f"{self.name} | {self.placement}"

    @property
    def is_main(self) -> bool:
        """True for a main run, whose coverage §8 item 7 checks."""
        return self.name == "main"


def _changes(definitions: Definitions, base: RunSpec) -> tuple[RunSpec, ...]:
    """Each sensitivity as a copy of a main run with one thing changed."""
    return (
        replace(base, name="parent_company", grouping=Grouping.PARENT),
        *(
            replace(base, name=s.value, sensitivity=s)
            for s in (
                Sensitivity.DECLARATION_CUT,
                Sensitivity.CAPABILITY,
                Sensitivity.INTERCONNECTORS,
            )
        ),
        *(
            replace(base, name=f"r_x{float(s):g}", r_scale=s)
            for s in definitions.r_scale_sensitivities
        ),
        *(
            replace(base, name=u.value, unit_set=u)
            for u in (UnitSet.UNSTATED_FUEL_GAS, UnitSet.UNTYPED_STORAGE_BATTERY)
        ),
    )


def run_specs(group: str, definitions: Definitions) -> tuple[RunSpec, ...]:
    """PLAN §5.2-5.4, §8: every run of one group, main runs first.

    The primary group runs everything with its bracketed unit inside and
    outside. The negative control's main run leaves its unassigned units off
    the relief side; one sensitivity places them on it.
    """
    if group == definitions.primary.code:
        placements = [(f"enfield_{p}", p == "inside") for p in definitions.enfield_runs]
        if sorted(definitions.enfield_runs) != ["inside", "outside"]:
            raise ScoringError(f"enfield_runs: {definitions.enfield_runs}")
    elif group == definitions.negative_control.code:
        placements = [("unassigned_outside", False)]
    else:
        raise ScoringError(f"{group}: not a scored group")
    mains = [RunSpec("main", p, inside) for p, inside in placements]
    changed = [_changes(definitions, m) for m in mains]
    # Sensitivity by sensitivity, each under every placement in turn.
    specs = [*mains, *(c for pair in zip(*changed, strict=True) for c in pair)]
    if group == definitions.negative_control.code:
        specs.append(RunSpec("unassigned_on_relief_side", "unassigned_inside", True))
    return tuple(specs)


# --- Units ---------------------------------------------------------------------


@dataclass(frozen=True)
class GroupUnits:
    """One group's units under each unit set, and what each set leaves out."""

    by_set: Mapping[UnitSet, tuple[UnitRecord, ...]]
    left_out: Mapping[UnitSet, tuple[tuple[str, str], ...]]
    interconnectors: tuple[UnitRecord, ...]

    def every_unit(self) -> tuple[str, ...]:
        """Every BM unit any run of the group reads, sorted."""
        found = {u.bm_unit for units in self.by_set.values() for u in units}
        found.update(u.bm_unit for u in self.interconnectors)
        return tuple(sorted(found))


def _hand_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _as_battery(rows: Sequence[Mapping[str, str]]) -> list[dict[str, str]]:
    """The hand rows with each untyped storage unit's entry read as a battery."""
    out = []
    for row in rows:
        copy = dict(row)
        if copy["bmu_id"].strip() in UNTYPED_STORAGE:
            if copy.get("register_plant_type", "").strip() not in {"", "?"}:
                raise ScoringError(f"{copy['bmu_id']}: has a plant type already")
            copy["register_plant_type"] = BATTERY_ENTRY
        out.append(copy)
    return out


def group_units(
    repo_root: Path, raw: Path, group: str, window: DateWindow
) -> GroupUnits:
    """PLAN §5.3-5.4: one group's relief-side units, by unit set.

    Bracketed units are the config's bracketed units and the hand table's
    unassigned ones; whether a run counts them is the run's placement.
    """
    config = repo_root / CONFIG
    settings = read_settings(config, group, repo_root)
    unassigned = [
        u.bmu_id for u in read_hand_table(settings) if u.side is Side.UNASSIGNED
    ]
    bracketed = tuple(sorted({*settings.bracketed, *unassigned}))
    leads = lead_parties(raw)
    parents = unit_parents(leads, read_parents(repo_root / PARENTS_PATH, window))
    rows = _hand_rows(settings.table)
    by_set: dict[UnitSet, tuple[UnitRecord, ...]] = {}
    left: dict[UnitSet, tuple[tuple[str, str], ...]] = {}
    for unit_set in UnitSet:
        these = (
            _as_battery(rows) if unit_set is UnitSet.UNTYPED_STORAGE_BATTERY else rows
        )
        units, out = relief_records(
            these,
            group,
            leads,
            bracketed,
            parents,
            unstated_fuel_as_gas=unit_set is UnitSet.UNSTATED_FUEL_GAS,
        )
        by_set[unit_set], left[unit_set] = units, out
    links = interconnector_units(repo_root, [group], raw / REFERENCE_PATH)
    return GroupUnits(by_set, left, interconnector_records(links, leads, parents))


# --- Scoring -------------------------------------------------------------------


@dataclass(frozen=True)
class GroupRun:
    """One run's result, with the portfolio counts disclosure needs."""

    spec: RunSpec
    result: WindowResult
    gas_portfolios: int
    peaker_portfolios: int


def _settings(definitions: Definitions, spec: RunSpec) -> Settings:
    return Settings(
        definitions.min_r_mwh,
        definitions.pivotal_below,
        definitions.jointly_pivotal_k,
        definitions.v1_declaration_cut,
        spec.sensitivity,
        spec.r_scale,
    )


def score_group(
    window: DateWindow,
    group: str,
    units: GroupUnits,
    records: Mapping[datetime, Mapping[str, UnitRecords]],
    rows: tuple[Mapping[str, Any], ...],
    definitions: Definitions,
) -> tuple[GroupRun, ...]:
    """PLAN §5.1-5.5: every run of one group over one window."""
    gate = timedelta(minutes=definitions.gate_closure_minutes_before_start)
    runs = []
    for spec in run_specs(group, definitions):
        scored = Window(
            group=group,
            first=window.first,
            last=window.last,
            forecast_rows=rows,
            units=(*units.by_set[spec.unit_set], *units.interconnectors),
            records=records,
        )
        result = score_window(
            scored,
            Run(spec.grouping, spec.bracket_inside),
            _settings(definitions, spec),
            definitions.min_flow_to_limit_ratio,
            gate,
        )
        runs.append(
            GroupRun(
                spec,
                result,
                sum(p.gas for p in result.portfolios),
                sum(p.peaker for p in result.portfolios),
            )
        )
    return tuple(runs)


def complete_share(result: WindowResult, frozen_rule: bool = False) -> Fraction | None:
    """PLAN §8 item 7: the share of near-limit half-hours with usable records.

    Under deviation D2 a half-hour scored from bounds on a MEL hole counts;
    `frozen_rule` gives the share under the rule as frozen, where it does not.
    """
    table = result.table
    if table.near_limit == 0:
        return None
    usable = table.near_limit - table.incomplete
    if frozen_rule:
        usable -= table.bounded
    return Fraction(usable, table.near_limit)


def incomplete_reasons(result: WindowResult) -> dict[str, int]:
    """Incomplete half-hours by the first incomplete unit's reason, without times."""
    found: Counter[str] = Counter()
    for s in result.scores:
        if s.status is Status.INCOMPLETE:
            reason = s.reason.split(": ", 1)[-1]
            if ";" in reason:  # a hole the bounds could not settle (D2, D3)
                kind = "MDO gap" if MDO_GAP in reason else "MEL hole"
                found[f"{kind}, result differs within its bounds"] += 1
                continue
            found[reason.split(" at ")[0].split(" from ")[0]] += 1
    return dict(sorted(found.items()))


# --- Results -------------------------------------------------------------------


@dataclass(frozen=True)
class ShareRow:
    """One share of one run, with both intervals."""

    group: str
    run: GroupRun
    metric: str
    share: Share
    single: Interval
    block: Interval


def _cell(row: ShareRow) -> Cell:
    """The disclosure cell for a share (PLAN §10)."""
    metric = row.metric
    joint = metric.startswith("joint")
    return Cell(
        name=f"{row.group} | {row.run.spec.label} | {metric}",
        value=float(row.share.value) if row.share.value is not None else 0.0,
        gas_portfolios=row.run.gas_portfolios,
        peaker_portfolios=row.run.peaker_portfolios
        if metric.startswith("peaker")
        else None,
        joint_k=int(metric.split()[0].removeprefix("joint")) if joint else None,
    )


def share_rows(
    group: str, runs: Sequence[GroupRun], single: Draws, block: Draws, level: Fraction
) -> list[ShareRow]:
    """Every share of every run, with its intervals from the shared draws."""
    rows = []
    for run in runs:
        for metric, share in sorted(run.result.shares.items()):
            rows.append(
                ShareRow(
                    group,
                    run,
                    metric,
                    share,
                    interval(share, single, level),
                    interval(share, block, level),
                )
            )
    return rows


def _f(value: float | Fraction | None) -> str:
    return "" if value is None else f"{float(value):.4f}"


def results_table(
    rows: Sequence[ShareRow], published: Mapping[str, Published]
) -> list[dict[str, object]]:
    """Every share as a table row, internal: values kept, withholding marked."""
    out: list[dict[str, object]] = []
    for r in rows:
        cell = _cell(r)
        released = published[cell.name]
        out.append(
            {
                "group": r.group,
                "run": r.run.spec.name,
                "placement": r.run.spec.placement,
                "metric": r.metric,
                "numerator": sum(r.share.numerator.values()),
                "denominator": sum(r.share.denominator.values()),
                "share": _f(r.share.value),
                "low": _f(r.single.low),
                "high": _f(r.single.high),
                "empty_replicates": r.single.empty_replicates,
                "block7_low": _f(r.block.low),
                "block7_high": _f(r.block.high),
                "block7_empty_replicates": r.block.empty_replicates,
                "withheld": released.reason,
            }
        )
    return out


def public_table(table: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    """PLAN §10: the results table with every withheld cell's numbers blanked."""
    blank = (
        "numerator",
        "denominator",
        "share",
        "low",
        "high",
        "empty_replicates",
        "block7_low",
        "block7_high",
        "block7_empty_replicates",
    )
    return [
        {k: ("" if row["withheld"] and k in blank else v) for k, v in row.items()}
        for row in table
    ]


def count_row(group: str, run: GroupRun) -> dict[str, object]:
    """PLAN §5.5's count table for one run, with the forecast's own counts."""
    t, f = run.result.table, run.result.forecast
    return {
        "group": group,
        "run": run.spec.name,
        "placement": run.spec.placement,
        "half_hours": f.expected,
        "forecast_missing": f.missing,
        "forecast_duplicated": f.duplicated,
        "forecast_autumn_hour": f.autumn_hour,
        "near_limit": t.near_limit,
        "incomplete": t.incomplete,
        "r_below_minimum": t.r_below_minimum,
        **{f"shortfall_{v}": n for v, n in sorted(t.shortfall.items())},
        "common_base": t.common_base,
        "complete_share": _f(complete_share(run.result)),
        "complete_share_frozen_rule": _f(complete_share(run.result, frozen_rule=True)),
        "bounded_mel_hole": t.bounded,  # D2 and D3 together; summary.json splits them
        "gas_portfolios": run.gas_portfolios,
        "peaker_portfolios": run.peaker_portfolios,
    }


def _write_tsv(path: Path, rows: Sequence[Mapping[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        if rows:
            writer = csv.DictWriter(
                handle, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(rows)


# --- Inputs and code: what the run read, and which code ran it ---------------


@dataclass(frozen=True)
class InputFile:
    """One saved raw file the run read, checked against its meta record."""

    path: str  # relative to the window's raw folder, with forward slashes
    rows: int
    sha256: str
    fetched_at: str  # the download time, from the meta record (CODING §4.4)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_inputs(raw: Path) -> tuple[InputFile, ...]:
    """CODING §5.6: every saved file must match its meta record, or the run stops.

    Every *.jsonl under `raw` is checked before any is read. A file without a
    meta record, or whose bytes do not hash to the recorded SHA-256, raises;
    nothing is re-downloaded.
    """
    paths = sorted(raw.rglob("*.jsonl"))
    if not paths:
        raise ScoringError(f"{raw}: no saved files")
    files = []
    for path in paths:
        meta = meta_path(path)
        if not meta.is_file():
            raise ScoringError(f"{path}: no meta record; rerun the pull")
        record = json.loads(meta.read_text(encoding="utf-8"))
        digest = _sha256(path)
        if digest != record.get("sha256"):
            raise ScoringError(f"{path}: bytes do not match the SHA-256 in {meta.name}")
        files.append(
            InputFile(
                path.relative_to(raw).as_posix(),
                int(record["rows"]),
                digest,
                str(record["fetched_at"]),
            )
        )
    return tuple(files)


def inputs_summary(files: Sequence[InputFile]) -> dict[str, object]:
    """PIPELINE_RULES §7's pin: one SHA-256 over every input file's path and hash.

    Download times are left out, so the same bytes fetched again give the
    same hash.
    """
    listing = "".join(f"{f.path}\t{f.sha256}\n" for f in files)
    return {
        "files": len(files),
        "rows": sum(f.rows for f in files),
        "sha256": hashlib.sha256(listing.encode("utf-8")).hexdigest(),
        "manifest": "inputs_manifest.tsv",
    }


def require_committed(repo_root: Path) -> None:
    """The code that scores must be the commit the summary names.

    Refuses when a tracked file differs from HEAD. Untracked and ignored files
    (data/raw, outputs) do not count.
    """
    changed = run_git(["status", "--porcelain", "--untracked-files=no"], repo_root)
    if changed.strip():
        raise ScoringError(
            "tracked files differ from the commit; commit or discard them first:\n"
            + changed
        )


# --- The run -------------------------------------------------------------------


@dataclass(frozen=True)
class GroupReport:
    """What one group's runs found, before disclosure."""

    group: str
    units: GroupUnits
    runs: tuple[GroupRun, ...]

    def main_runs(self) -> tuple[GroupRun, ...]:
        """The runs whose coverage decides whether the group is reported."""
        return tuple(r for r in self.runs if r.spec.is_main)

    def coverage_passes(self, frozen_rule: bool = False) -> bool:
        """PLAN §8 item 7: every main run has at least 95% usable records."""
        shares = [complete_share(r.result, frozen_rule) for r in self.main_runs()]
        return all(s is not None and s >= COMPLETE_MIN_SHARE for s in shares)


def negative_control(report: GroupReport, limit: Fraction) -> dict[str, object]:
    """PLAN §5.1: FLOWSTH's V0 pivotal share in its main run, against 1%."""
    (main,) = report.main_runs()
    share = main.result.shares["primary V0"].value
    return {
        "primary_V0": _f(share),
        "limit": _f(limit),
        "check_pipeline_first": share is not None and share > limit,
    }


def bounded_mdo_gap(scores: Sequence[PeriodScore]) -> int:
    """Deviation D3: near-limit half-hours settled by bounds on an MDO gap."""
    return sum(s.bounded and MDO_GAP in s.bounded_reasons for s in scores)


def _group_summary(report: GroupReport, has_mdo: bool) -> dict[str, object]:
    """One group's coverage. `has_mdo` adds D3's count, for windows after MDO
    began; earlier windows keep the fields they had, so a rerun compares."""
    main_units = report.units.by_set[UnitSet.MAIN]
    return {
        "coverage_passes": report.coverage_passes(),
        "coverage_passes_frozen_rule": report.coverage_passes(frozen_rule=True),
        "complete_share_min": _f(COMPLETE_MIN_SHARE),
        "main_runs": {
            r.spec.label: {
                "complete_share": _f(complete_share(r.result)),
                "complete_share_frozen_rule": _f(
                    complete_share(r.result, frozen_rule=True)
                ),
                "bounded_mel_hole": r.result.table.bounded
                - bounded_mdo_gap(r.result.scores),
                **(
                    {"bounded_mdo_gap": bounded_mdo_gap(r.result.scores)}
                    if has_mdo
                    else {}
                ),
                "incomplete_by_reason": incomplete_reasons(r.result),
                "units_outside_every_portfolio": len(r.result.excluded_units),
            }
            for r in report.main_runs()
        },
        "relief_side_units": len(main_units),
        "interconnector_units": len(report.units.interconnectors),
        "units_left_out": {s.value: len(v) for s, v in report.units.left_out.items()},
    }


def unit_rows(reports: Sequence[GroupReport]) -> list[dict[str, object]]:
    """Internal list of units left out of a relief side, and why (PIPELINE_RULES §3).

    It names BM units, so it stays in data/interim and is never published.
    """
    rows: list[dict[str, object]] = []
    for report in reports:
        for unit_set, left in sorted(
            report.units.left_out.items(), key=lambda x: x[0].value
        ):
            for bm_unit, reason in left:
                rows.append(
                    {
                        "group": report.group,
                        "unit_set": unit_set.value,
                        "bm_unit": bm_unit,
                        "reason": reason,
                    }
                )
        for run in report.main_runs():
            for excluded in run.result.excluded_units:
                rows.append(
                    {
                        "group": report.group,
                        "unit_set": f"main run, {run.spec.placement}",
                        "bm_unit": excluded.bm_unit,
                        "reason": excluded.reason,
                    }
                )
    return rows


def incomplete_rows(reports: Sequence[GroupReport]) -> list[dict[str, object]]:
    """Internal list of each main run's incomplete and bounded half-hours."""
    return [
        {
            "group": report.group,
            "placement": run.spec.placement,
            "start": s.start.isoformat(),
            "status": "bounded" if s.bounded else s.status.value,
            "reason": s.reason,
        }
        for report in reports
        for run in report.main_runs()
        for s in run.result.scores
        if s.status is Status.INCOMPLETE or s.bounded
    ]


def degraded_modes(window: DateWindow, costs_saved: bool = False) -> dict[str, str]:
    """PIPELINE_RULES §10: planned inputs this run goes without, as fields."""
    modes = {}
    if not costs_saved:
        modes["daily_cross_check"] = (
            "not run: no thermal constraint costs saved for this window; run "
            "cmpd.pull relief-side (PLAN §5.1)"
        )
    if window.last < DECLARATIONS_FIRST:
        modes["mdo"] = (
            "none in the window: MDO and MDB start on 25 June 2026, so every "
            "battery is before its adoption date (PLAN §5.6)"
        )
    return modes


@dataclass(frozen=True)
class CrossCheck:
    """PLAN §5.1's daily cross-check settings, from the config."""

    group: str  # the thermal-cost group, SEIMP
    applies_to: str  # the forecast group it is set beside, SEIMPPR23
    label: str


def read_cross_check(config: Path) -> CrossCheck | None:
    """The config's definitions.daily_cross_check block, or None if absent."""
    loaded = yaml.safe_load(config.read_text(encoding="utf-8"))
    block = (loaded.get("definitions") or {}).get("daily_cross_check")
    if not block:
        return None
    if block.get("uses") != "cost_above_zero":
        raise ScoringError("daily_cross_check: only cost_above_zero is defined")
    return CrossCheck(
        str(block["group"]), str(block["applies_to"]), str(block["label"])
    )


@dataclass(frozen=True)
class CostDays:
    """Which days of a window had a thermal constraint cost above zero."""

    rows: int
    days_with_a_row: frozenset[date]
    days_above_zero: frozenset[date]
    days_with_more_than_one_row: int


def read_cost_days(raw: Path, group: str, window: DateWindow) -> CostDays | None:
    """PLAN §5.1: days with the group's cost above zero; its size is never used.

    None when no file is saved. A day with more than one row counts as above
    zero if any row is, and is counted.
    """
    folder = raw / THERMAL_COSTS_FOLDER / group
    if not folder.is_dir():
        return None
    rows = [
        json.loads(line)
        for path in sorted(folder.glob("*.jsonl"))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    seen: Counter[date] = Counter()
    above: set[date] = set()
    for row in rows:
        if row.get("Constraint Group") != group:
            raise ScoringError(
                f"thermal costs: a row for {row.get('Constraint Group')}"
            )
        day = date.fromisoformat(str(row["Settlement Date"])[:10])
        if not window.first <= day <= window.last:
            raise ScoringError(f"thermal costs: {day} outside {window.name}")
        seen[day] += 1
        if Decimal(str(row["Daily Cost GBP"])) > 0:  # value may be "12.5"
            above.add(day)
    return CostDays(
        len(rows),
        frozenset(seen),
        frozenset(above),
        sum(n > 1 for n in seen.values()),
    )


def cross_check_rows(
    label: str,
    runs: Sequence[GroupRun],
    days: frozenset[date],
    ks: Sequence[int],
    draws: tuple[Draws, Draws],
    level: Fraction,
) -> list[ShareRow]:
    """PLAN §5.1: every share again over near-limit half-hours on cost days."""
    out = []
    for run in runs:
        kept = [s for s in run.result.scores if s.day in days]
        for metric, share in sorted(metrics(kept, ks).items()):
            out.append(
                ShareRow(
                    label,
                    run,
                    metric,
                    share,
                    interval(share, draws[0], level),
                    interval(share, draws[1], level),
                )
            )
    return out


def cross_check_summary(
    check: CrossCheck, costs: CostDays, report: GroupReport
) -> dict[str, object]:
    """PLAN §5.1: how the near-limit half-hours sit against the cost days."""
    main = report.main_runs()[0].result
    near_days = [s.day for s in main.scores]
    on_cost = sum(d in costs.days_above_zero for d in near_days)
    return {
        "label": check.label,
        "cost_group": check.group,
        "applies_to": check.applies_to,
        "rows": costs.rows,
        "days_with_a_row": len(costs.days_with_a_row),
        "days_with_more_than_one_row": costs.days_with_more_than_one_row,
        "days_cost_above_zero": len(costs.days_above_zero),
        "near_limit_half_hours": len(near_days),
        "near_limit_on_cost_days": on_cost,
        "share_on_cost_days": _f(
            Fraction(on_cost, len(near_days)) if near_days else None
        ),
        "cost_days_without_near_limit": len(costs.days_above_zero - set(near_days)),
    }


def score_plan_window(
    repo_root: Path,
    raw: Path,
    out_dir: Path,
    name: str,
    policy: AccessPolicy,
) -> dict[str, object]:
    """PLAN §8 item 7: score both groups over one plan window and write the tables.

    Refuses a window the access policy refuses, and (through the loader) any
    window that overlaps the method window.
    """
    config = repo_root / CONFIG
    window = plan_window(config, repo_root, name)
    if name == "method_development":
        raise ScoringError("the method window is never scored (PLAN v2.1.24)")
    reason = policy.refusal(window.first, window.last)
    if reason is not None:
        raise AccessError(f"{name}: {reason}")
    inputs = verify_inputs(raw)
    definitions = read_definitions(config)
    rules = read_disclosure(config)
    days = tuple(
        window.first + timedelta(days=i)
        for i in range((window.last - window.first).days + 1)
    )
    single = primary_draws(days, definitions.interval)
    block = block_draws(days, definitions.interval)
    reports: list[GroupReport] = []
    share_list: list[ShareRow] = []
    level = definitions.interval.level
    check = read_cross_check(config)
    costs = None if check is None else read_cost_days(raw, check.group, window)
    extra: dict[str, object] = {"inputs": inputs_summary(inputs)}
    for group in (definitions.primary.code, definitions.negative_control.code):
        report = _score_one(repo_root, raw, group, window, policy, definitions)
        reports.append(report)
        share_list.extend(share_rows(group, report.runs, single, block, level))
        if check is not None and costs is not None and group == check.applies_to:
            label = f"{group} | {check.group} cost days ({check.label})"
            share_list.extend(
                cross_check_rows(
                    label,
                    report.runs,
                    costs.days_above_zero,
                    definitions.jointly_pivotal_k,
                    (single, block),
                    level,
                )
            )
            extra["daily_cross_check"] = cross_check_summary(check, costs, report)
    summary = _write_outputs(
        repo_root, out_dir, window, definitions, rules, reports, share_list, extra
    )
    _write_tsv(out_dir / "inputs_manifest.tsv", [asdict(f) for f in inputs])
    return summary


def _score_one(
    repo_root: Path,
    raw: Path,
    group: str,
    window: DateWindow,
    policy: AccessPolicy,
    definitions: Definitions,
) -> GroupReport:
    """Load one group's records for its near-limit half-hours and score every run."""
    if policy.method_window is not None and window.overlaps(policy.method_window):
        raise ScoringError(f"{window.name} overlaps the method window")
    units = group_units(repo_root, raw, group, window)
    rows = forecast_rows(raw, group)
    count = forecast_count(
        group, rows, window.first, window.last, definitions.min_flow_to_limit_ratio
    )
    gate = timedelta(minutes=definitions.gate_closure_minutes_before_start)
    records = build_records(raw, units.every_unit(), count.near_limit, gate)
    runs = score_group(window, group, units, records, rows, definitions)
    return GroupReport(group, units, runs)


def _write_outputs(
    repo_root: Path,
    out_dir: Path,
    window: DateWindow,
    definitions: Definitions,
    rules: DisclosureRules,
    reports: Sequence[GroupReport],
    share_list: Sequence[ShareRow],
    extra: Mapping[str, object],
) -> dict[str, object]:
    published = {p.name: p for p in disclose([_cell(r) for r in share_list], (), rules)}
    table = results_table(share_list, published)
    flowsth = next(r for r in reports if r.group == definitions.negative_control.code)
    summary: dict[str, object] = {
        "format_version": FORMAT_VERSION,
        "window": {
            "name": window.name,
            "first": window.first.isoformat(),
            "last": window.last.isoformat(),
        },
        "code_commit": run_git(["rev-parse", "HEAD"], repo_root).strip(),
        "bootstrap": {
            "replicates": definitions.interval.replicates,
            "seed": definitions.interval.seed,
            "block_days": definitions.interval.sensitivity_block_days,
        },
        "groups": {
            r.group: _group_summary(r, window.last >= DECLARATIONS_FIRST)
            for r in reports
        },
        "negative_control": negative_control(flowsth, definitions.max_pivotal_share_v0),
        "degraded_modes": degraded_modes(window, "daily_cross_check" in extra),
        **extra,
        "cells": len(table),
        "cells_withheld": sum(bool(r["withheld"]) for r in table),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    _write_tsv(out_dir / "results_internal.tsv", table)
    _write_tsv(out_dir / "results_public.tsv", public_table(table))
    _write_tsv(
        out_dir / "counts.tsv",
        [count_row(r.group, run) for r in reports for run in r.runs],
    )
    _write_tsv(out_dir / "units_left_out_internal.tsv", unit_rows(reports))
    _write_tsv(out_dir / "incomplete_internal.tsv", incomplete_rows(reports))
    return summary


def headline(out_dir: Path) -> list[str]:
    """The main runs' primary shares from the public table, one line each."""
    path = out_dir / "results_public.tsv"
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    lines = []
    for row in rows:
        if row["run"] != "main" or not row["metric"].startswith("primary"):
            continue
        value = (
            f"withheld ({row['withheld']})"
            if row["withheld"]
            else f"{row['share']} [{row['low']}, {row['high']}] "
            f"of {row['denominator']} half-hours"
        )
        lines.append(f"{row['group']}\t{row['placement']}\t{row['metric']}\t{value}")
    return lines


def main(
    argv: Sequence[str] | None = None,
    repo_root: Path = Path("."),
    out: TextIO = sys.stdout,
    policy: AccessPolicy | None = None,
    check_code: Callable[[Path], None] = require_committed,
) -> int:
    """Score one plan window; print the summary and the headline shares.

    Refuses to run from code that differs from its commit (`require_committed`).
    """
    parser = argparse.ArgumentParser(prog="python -m cmpd.scoring")
    parser.add_argument("--window", required=True)
    parser.add_argument("--raw", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    check_code(repo_root)
    raw = repo_root / (args.raw or RAW_ROOT / args.window)
    out_dir = repo_root / (args.out or SCORING_DIR / args.window)
    if policy is None:
        policy = read_policy(repo_root / CONFIG, repo_root)
    summary = score_plan_window(repo_root, raw, out_dir, args.window, policy)
    print(json.dumps(summary, indent=2, sort_keys=True), file=out)
    for line in headline(out_dir):
        print(line, file=out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
