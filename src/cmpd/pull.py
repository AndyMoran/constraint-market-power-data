"""Pull the method-development window's values to disk (PLAN §5.7 step 7).

Reads go through `cmpd.access`, so the pull runs only while the method window
is enabled in the config, and only for days inside it. It saves:

- SEIMPPR23's and FLOWSTH's forecast flows and limits, by calendar month;
- BOD, BOALF, PN and MELS for every relief-side unit the event audit can
  name (gas, battery, mixed gas and storage, or no plant type), by unit and
  calendar month;
- MNZT for the gas and mixed units, over the whole window;
- NESO's Constraint Breakdown inertia and voltage costs by day, for E7's
  day mark, when the window lies in the April 2024 to March 2025 file.

Each request's rows go to one JSON Lines file, sorted, with a `.meta.json`
beside it saying what was asked, when, how many rows came back, and the
rows' SHA-256. A file is written to a temporary name and renamed only when
complete (PIPELINE_RULES §5). A rerun skips every request whose two files
exist, so an interrupted pull resumes where it stopped.

    python -m cmpd.pull method-window

A second command pulls the same records for every unit either group's hand
table places on its relief side or leaves unassigned, for any window the
access module allows, with BMRS's BM unit list and, from 25 June 2026, MDO
and MDB. The window loader (`cmpd.window`) reads what it saves.

    python -m cmpd.pull relief-side --window method_development
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import sys
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import TextIO

import yaml

from cmpd.access import (
    BMRS_BOALF,
    BMRS_BOD,
    BMRS_MDB,
    BMRS_MDO,
    BMRS_MELS,
    BMRS_MNZT,
    BMRS_PN,
    CONSTRAINT_BREAKDOWN_2024_25,
    CONSTRAINT_BREAKDOWN_2026_27,
    CONSTRAINT_FLOWS,
    THERMAL_COSTS_2025_26,
    THERMAL_COSTS_2026_27,
    AccessError,
    AccessPolicy,
    BmrsRows,
    BmrsUnits,
    DateWindow,
    DayValueRows,
    Sleeper,
    Transport,
    ValueRows,
    query,
    read_policy,
    urllib_transport,
)
from cmpd.definitions import read_definitions
from cmpd.interconnectors import (
    BATCH_FOLDER,
    LINKS_PATH,
    SIDES_PATH,
    batch_name,
    batches,
    link_units,
    read_links,
    relief_links,
)
from cmpd.unit_assignment import Side, read_hand_table, read_settings

LOGGER = logging.getLogger(__name__)

FORMAT_VERSION = 1
CONFIG = Path("config/preregistration.yaml")
HAND_TABLE = Path("data/reference/bmu_hand_table_seimppr23.csv")
OUT_DIR = Path("data/raw/method_window")
TIME = "Date_ Time GMT_BST"
FLOW_FIELDS = ("Constraint Group", TIME, "Flow_MW", "Limit_MW")
UNIT_DATASETS = (BMRS_BOD, BMRS_BOALF, BMRS_PN, BMRS_MELS)
AUDIT_SIDES = frozenset({"inside", "unassigned"})
# E7's day mark (PLAN §5.7): only whether these costs are above zero is used.
BREAKDOWN_FIELDS = (
    "Date",
    "Reducing largest loss cost",
    "Increasing system inertia cost",
    "Voltage constraints cost",
)
# NESO's Constraint Breakdown, by financial year: the method window's file and
# the confirmatory window's (PLAN §5.7 step 9).
BREAKDOWN_FILES = (
    (date(2024, 4, 1), date(2025, 3, 31), CONSTRAINT_BREAKDOWN_2024_25),
    (date(2026, 4, 1), date(2027, 3, 31), CONSTRAINT_BREAKDOWN_2026_27),
)
# MDO and MDB are published from 25 June 2026 (`dispatch-realisation`
# DATA_SOURCES R6; GC0166 went live in NESO's control room on 30 June 2026).
# A window's adoption dates (PLAN §5.6) need every declaration from then on.
DECLARATIONS_FIRST = date(2026, 6, 25)
# NESO's Thermal Constraint Costs, by financial year (PLAN §5.1 cross-check).
THERMAL_COST_FILES = (
    (date(2025, 4, 1), date(2026, 3, 31), THERMAL_COSTS_2025_26),
    (date(2026, 4, 1), date(2027, 3, 31), THERMAL_COSTS_2026_27),
)
THERMAL_COST_FIELDS = ("Settlement Date", "Constraint Group", "Daily Cost GBP")
THERMAL_COSTS_FOLDER = Path("thermal_costs")
DECLARATION_DATASETS = (BMRS_MDO, BMRS_MDB)
RAW_ROOT = Path("data/raw")
REFERENCE_PATH = Path("reference") / "bmunits.jsonl"


class UnitRole(Enum):
    """What the event audit makes of a unit, from its register plant type."""

    GAS = "gas"
    BATTERY = "battery"
    MIXED = "mixed_gas_and_storage"
    UNTYPED = "no_register_plant_type"
    OTHER = "other"


def classify(register_plant_type: str) -> UnitRole:
    """PLAN §5.7: a battery's entry lists storage and no gas; both is mixed.

    Gas means the entry names CCGT, OCGT or gas; storage means it names
    energy storage, stored energy, batteries or ESS (the embedded capacity
    registers write "Batteries" and "Stored Energy", PLAN v2.1.24). An empty
    entry or "?" has no plant type. Units are never classified by name
    (PIPELINE_RULES §9).
    """
    text = register_plant_type.strip()
    if text in {"", "?"}:
        return UnitRole.UNTYPED
    lowered = text.lower()
    gas = any(t in lowered for t in ("ccgt", "ocgt", "gas"))
    storage = any(
        t in lowered for t in ("energy storage", "stored energy", "batter")
    ) or any(part.strip() == "ess" for part in lowered.split(";"))
    if gas and storage:
        return UnitRole.MIXED
    if gas:
        return UnitRole.GAS
    if storage:
        return UnitRole.BATTERY
    return UnitRole.OTHER


UNSTATED_FUEL = ("oil & agt", "chp", "combined heat and power", "thermal")


def fuel_unstated(register_plant_type: str) -> bool:
    """Whether an entry with no gas named is one that might still burn gas.

    "Oil & AGT", CHP and "Thermal" entries count as not gas unless a written
    source says the unit burns gas; a labelled sensitivity counts them as gas
    (PLAN v2.1.24). Andy chose this on 5 December 2026.
    """
    if classify(register_plant_type) is not UnitRole.OTHER:
        return False
    lowered = register_plant_type.lower()
    return any(t in lowered for t in UNSTATED_FUEL)


@dataclass(frozen=True)
class AuditUnit:
    """A unit the event audit can name, with its role and Gate 0 side."""

    bm_unit: str
    role: UnitRole
    side: str
    lists_pv: bool = False
    peaker: bool = False


def audit_units(rows: Iterable[dict[str, str]]) -> tuple[AuditUnit, ...]:
    """Units inside SEIMPPR23's relief side, or unassigned, that are not OTHER.

    Unassigned units enter only Enfield's bracketed runs (PLAN §8).
    """
    units = []
    for row in rows:
        side = row["seimppr23_side"]
        role = classify(row["register_plant_type"])
        if side in AUDIT_SIDES and role is not UnitRole.OTHER:
            plant = row["register_plant_type"]
            units.append(
                AuditUnit(
                    row["bmu_id"],
                    role,
                    side,
                    lists_pv="pv" in {p.strip().lower() for p in plant.split(";")},
                    peaker=row.get("peaker_tag", "").strip() == "peaker",
                )
            )
    return tuple(sorted(units, key=lambda u: u.bm_unit))


def read_audit_units(path: Path) -> tuple[AuditUnit, ...]:
    """Read the SEIMPPR23 hand table and return its audit units."""
    with path.open(encoding="utf-8", newline="") as handle:
        return audit_units(csv.DictReader(handle))


def audit_gas_units(units: Iterable[AuditUnit]) -> tuple[str, ...]:
    """The event audit's gas and mixed gas-and-storage units, whose MNZT E2 reads."""
    return tuple(u.bm_unit for u in units if u.role in {UnitRole.GAS, UnitRole.MIXED})


def month_spans(first: date, last: date) -> list[tuple[date, date]]:
    """Calendar-month pieces of first to last, inclusive."""
    if last < first:
        raise ValueError(f"last day {last} before first day {first}")
    spans = []
    start = first
    while start <= last:
        next_month = date(start.year + start.month // 12, start.month % 12 + 1, 1)
        spans.append((start, min(last, next_month - timedelta(days=1))))
        start = next_month
    return spans


@dataclass(frozen=True)
class Job:
    """One request and where its rows go, relative to the output folder."""

    path: Path
    request: ValueRows | BmrsRows | DayValueRows | BmrsUnits


def plan_jobs(
    first: date, last: date, groups: Sequence[str], units: Sequence[AuditUnit]
) -> tuple[Job, ...]:
    """Every request the pull makes, in a fixed order."""
    jobs: list[Job] = []
    spans = month_spans(first, last)
    for group in groups:
        for start, end in spans:
            flows = ValueRows(
                CONSTRAINT_FLOWS,
                FLOW_FIELDS,
                "Constraint Group",
                group,
                TIME,
                start,
                end,
            )
            jobs.append(Job(Path("flows") / group / f"{start}.jsonl", flows))
    for schema in UNIT_DATASETS:
        for unit in units:
            for start, end in spans:
                request = BmrsRows(schema, (unit.bm_unit,), start, end)
                path = Path("bmrs") / schema.name / unit.bm_unit / f"{start}.jsonl"
                jobs.append(Job(path, request))
    jobs.extend(mnzt_jobs(first, last, audit_gas_units(units)))
    jobs.extend(breakdown_jobs(first, last))
    return tuple(jobs)


def breakdown_jobs(first: date, last: date) -> tuple[Job, ...]:
    """E7's day mark (PLAN §5.7): the Constraint Breakdown file holding the
    window, when one file holds all of it; otherwise nothing, and the audit
    reports E7 as not computed."""
    for file_first, file_last, schema in BREAKDOWN_FILES:
        if file_first <= first and last <= file_last:
            request = DayValueRows(schema, BREAKDOWN_FIELDS, "Date", first, last)
            return (Job(Path("constraint_breakdown") / f"{first}.jsonl", request),)
    return ()


def mnzt_jobs(first: date, last: date, units: Sequence[str]) -> tuple[Job, ...]:
    """E2's MNZT (PLAN §5.7) for the event audit's gas and mixed units, over
    the window, saved where the method-window pull saves it."""
    return tuple(
        Job(
            Path("bmrs") / "MNZT" / f"{unit}.jsonl",
            BmrsRows(BMRS_MNZT, (unit,), first, last),
        )
        for unit in units
    )


def relief_side_units(
    config_path: Path, repo_root: Path, groups: Sequence[str]
) -> tuple[str, ...]:
    """Every BM unit a group's hand table puts on its relief side or leaves
    unassigned, across the groups, sorted (PLAN §5.1, §8).

    Unassigned units, Enfield among them, enter the bracketed runs and the
    sensitivity that places every unassigned unit on the relief side.
    """
    wanted = {Side.RELIEF, Side.UNASSIGNED}
    found: set[str] = set()
    for group in groups:
        settings = read_settings(config_path, group, repo_root)
        found.update(u.bmu_id for u in read_hand_table(settings) if u.side in wanted)
    return tuple(sorted(found))


def interconnector_units(
    repo_root: Path, groups: Sequence[str], reference: Path
) -> dict[str, tuple[str, ...]]:
    """Each relief-side interconnector's BM units, across the groups."""
    links = read_links(repo_root / LINKS_PATH)
    ids = sorted(
        {i for g in groups for i in relief_links(links, repo_root / SIDES_PATH, g)}
    )
    rows = [
        json.loads(line)
        for line in reference.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return link_units(rows, ids)


def plan_relief_jobs(
    first: date,
    last: date,
    groups: Sequence[str],
    units: Sequence[str],
    links: Mapping[str, Sequence[str]] | None = None,
    cost_group: str | None = None,
    audit_gas: Sequence[str] = (),
) -> tuple[Job, ...]:
    """Every request for one window's relief-side records, in a fixed order.

    Forecast rows and BOD, BOALF, PN and MELS go where the method-window pull
    puts them, so a unit already saved there is not fetched again. MDO and
    MDB run from 25 June 2026 to the window's last day, for adoption dates,
    and only when the window reaches that date. BMRS's BM unit list is
    saved once: it gives lead parties as of the day it is fetched.

    `links` maps each relief-side interconnector to its BM units. A link's
    units are fetched together, in batches, under `bmrs/<dataset>/_links/`;
    the loader splits the rows by `bmUnit` (PLAN v2.1.24).

    `cost_group` adds NESO's thermal constraint costs for that group, for
    PLAN §5.1's daily cross-check.

    `audit_gas` adds what the event audit (PLAN §5.7 step 9) reads beyond
    these records: MNZT for those units, and the Constraint Breakdown file
    holding the window, if there is one.
    """
    if list(units) != sorted(set(units)):
        raise ValueError("units must be sorted and distinct")
    spans = month_spans(first, last)
    jobs = [j for j in plan_jobs(first, last, groups, ()) if j.path.parts[0] == "flows"]
    for schema in UNIT_DATASETS:
        for unit in units:
            for start, end in spans:
                request = BmrsRows(schema, (unit,), start, end)
                path = Path("bmrs") / schema.name / unit / f"{start}.jsonl"
                jobs.append(Job(path, request))
    for schema in UNIT_DATASETS:
        for link, link_units_ in sorted((links or {}).items()):
            for batch in batches(link_units_):
                folder = Path("bmrs") / schema.name / BATCH_FOLDER
                for start, end in spans:
                    request = BmrsRows(schema, batch, start, end)
                    path = folder / batch_name(link, batch) / f"{start}.jsonl"
                    jobs.append(Job(path, request))
    if last >= DECLARATIONS_FIRST:
        for schema in DECLARATION_DATASETS:
            for unit in units:
                for start, end in month_spans(DECLARATIONS_FIRST, last):
                    request = BmrsRows(schema, (unit,), start, end)
                    path = Path("bmrs") / schema.name / unit / f"{start}.jsonl"
                    jobs.append(Job(path, request))
    jobs.extend(thermal_cost_jobs(first, last, cost_group))
    if audit_gas:
        jobs.extend(mnzt_jobs(first, last, audit_gas))
        jobs.extend(breakdown_jobs(first, last))
    jobs.append(Job(REFERENCE_PATH, BmrsUnits()))
    return tuple(jobs)


def thermal_cost_jobs(first: date, last: date, group: str | None) -> tuple[Job, ...]:
    """PLAN §5.1's daily cross-check: one group's thermal constraint costs.

    One request per financial-year file the window touches, saved under
    thermal_costs/<group>/<first day>.jsonl. None asks for nothing.
    """
    if group is None:
        return ()
    jobs = []
    for file_first, file_last, schema in THERMAL_COST_FILES:
        a, b = max(first, file_first), min(last, file_last)
        if a > b:
            continue
        request = ValueRows(
            schema,
            THERMAL_COST_FIELDS,
            "Constraint Group",
            group,
            "Settlement Date",
            a,
            b,
        )
        jobs.append(Job(THERMAL_COSTS_FOLDER / group / f"{a}.jsonl", request))
    return tuple(jobs)


def daily_cross_check_group(config_path: Path) -> str | None:
    """The thermal-cost group PLAN §5.1's cross-check reads, from the config."""
    loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    block = (loaded.get("definitions") or {}).get("daily_cross_check") or {}
    group = block.get("group")
    return group if isinstance(group, str) and group else None


def plan_window(config_path: Path, repo_root: Path, name: str) -> DateWindow:
    """A window by its config name: `method_development` or a plan window."""
    loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    raw = (
        loaded.get("method_development")
        if name == "method_development"
        else (loaded.get("plan_windows") or {}).get(name)
    )
    if not isinstance(raw, dict):
        raise AccessError(f"{config_path}: no window named {name!r}")
    first, last = raw.get("first"), raw.get("last")
    if not isinstance(first, date) or not isinstance(last, date):
        raise AccessError(f"{config_path}: window {name} needs first and last dates")
    return DateWindow(name, first, last)


def meta_path(path: Path) -> Path:
    """The meta record saved beside a raw file: rows, SHA-256, fetch time."""
    return path.with_name(path.name.removesuffix(".jsonl") + ".meta.json")


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    partial.write_text(text, encoding="utf-8")
    partial.replace(path)


@dataclass(frozen=True)
class PullSummary:
    """How many requests ran, were skipped as already saved, and rows saved."""

    fetched: int
    skipped: int
    rows: int


def run(
    jobs: Sequence[Job],
    policy: AccessPolicy,
    out_dir: Path,
    transport: Transport = urllib_transport,
    sleep: Sleeper = time.sleep,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> PullSummary:
    """Fetch each job not already saved; write its rows, then its meta file."""
    fetched = skipped = rows = 0
    for job in jobs:
        target = out_dir / job.path
        meta = meta_path(target)
        if target.exists() and meta.exists():
            skipped += 1
            continue
        started = now().isoformat(timespec="seconds")
        result = query(job.request, policy, transport, sleep)
        lines = [json.dumps(dict(r), sort_keys=True) for r in result.records]
        body = "".join(line + "\n" for line in lines)
        _write_atomic(target, body)
        _write_atomic(
            meta,
            json.dumps(
                {
                    "format_version": FORMAT_VERSION,
                    "scope": result.scope,
                    "fields": list(result.fields),
                    "rows": len(lines),
                    "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
                    "fetched_at": started,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
        )
        fetched += 1
        rows += len(lines)
        LOGGER.info("saved %s (%d rows)", job.path, len(lines))
    return PullSummary(fetched, skipped, rows)


def main(
    argv: Sequence[str] | None = None,
    repo_root: Path = Path("."),
    transport: Transport = urllib_transport,
    out: TextIO = sys.stdout,
) -> int:
    """Pull the method window; print the units, then a one-line summary."""
    parser = argparse.ArgumentParser(prog="cmpd.pull")
    commands = parser.add_subparsers(dest="command", required=True)
    window = commands.add_parser("method-window", help="PLAN §5.7 step 7")
    window.add_argument("--out", type=Path, default=OUT_DIR)
    relief = commands.add_parser(
        "relief-side", help="every relief-side unit's records for one window"
    )
    relief.add_argument("--window", required=True)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    policy = read_policy(repo_root / CONFIG, repo_root)
    if args.command == "relief-side":
        return _pull_relief_side(repo_root, args.window, policy, transport, out)
    method = policy.method_window
    if method is None:
        raise AccessError("the method window is not enabled in the config")
    definitions = read_definitions(repo_root / CONFIG)
    groups = (definitions.primary.code, definitions.negative_control.code)
    units = read_audit_units(repo_root / HAND_TABLE)
    for unit in units:
        print(f"{unit.bm_unit}\t{unit.role.value}\t{unit.side}", file=out)
    jobs = plan_jobs(method.first, method.last, groups, units)
    summary = run(jobs, policy, repo_root / args.out, transport)
    print(
        f"requests {len(jobs)}: fetched {summary.fetched}, already saved "
        f"{summary.skipped}; rows saved {summary.rows}",
        file=out,
    )
    return 0


def _pull_relief_side(
    repo_root: Path,
    name: str,
    policy: AccessPolicy,
    transport: Transport,
    out: TextIO,
) -> int:
    """Pull one window's relief-side records; state the scope first (CODING §5.7)."""
    config = repo_root / CONFIG
    window = plan_window(config, repo_root, name)
    reason = policy.refusal(window.first, window.last)
    if reason is not None:
        raise AccessError(f"{name}: {reason}")
    definitions = read_definitions(config)
    groups = (definitions.primary.code, definitions.negative_control.code)
    units = relief_side_units(config, repo_root, groups)
    folder = OUT_DIR if name == "method_development" else RAW_ROOT / name
    # The BM unit list carries no values; it comes first because it names
    # each interconnector's units.
    run([Job(REFERENCE_PATH, BmrsUnits())], policy, repo_root / folder, transport)
    links = interconnector_units(repo_root, groups, repo_root / folder / REFERENCE_PATH)
    cost_group = daily_cross_check_group(config)
    audit_gas = audit_gas_units(read_audit_units(repo_root / HAND_TABLE))
    jobs = plan_relief_jobs(
        window.first, window.last, groups, units, links, cost_group, audit_gas
    )
    print(
        f"{name} {window.first} to {window.last}: {len(units)} units, "
        f"{sum(len(u) for u in links.values())} interconnector units on "
        f"{len(links)} links ({', '.join(links) or 'none'}), {len(jobs)} requests",
        file=out,
    )
    summary = run(jobs, policy, repo_root / folder, transport)
    print(
        f"fetched {summary.fetched}, already saved {summary.skipped}; "
        f"rows saved {summary.rows}",
        file=out,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
