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
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import sys
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import TextIO

from cmpd.access import (
    BMRS_BOALF,
    BMRS_BOD,
    BMRS_MELS,
    BMRS_MNZT,
    BMRS_PN,
    CONSTRAINT_BREAKDOWN_2024_25,
    CONSTRAINT_FLOWS,
    AccessError,
    AccessPolicy,
    BmrsRows,
    DayValueRows,
    Sleeper,
    Transport,
    ValueRows,
    query,
    read_policy,
    urllib_transport,
)
from cmpd.definitions import read_definitions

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
BREAKDOWN_2024_25 = (date(2024, 4, 1), date(2025, 3, 31))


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
    energy storage or ESS. An empty entry or "?" has no plant type. Units are
    never classified by name (PIPELINE_RULES §9).
    """
    text = register_plant_type.strip()
    if text in {"", "?"}:
        return UnitRole.UNTYPED
    lowered = text.lower()
    gas = any(t in lowered for t in ("ccgt", "ocgt", "gas"))
    storage = "energy storage" in lowered or any(
        part.strip() == "ess" for part in lowered.split(";")
    )
    if gas and storage:
        return UnitRole.MIXED
    if gas:
        return UnitRole.GAS
    if storage:
        return UnitRole.BATTERY
    return UnitRole.OTHER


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
    request: ValueRows | BmrsRows | DayValueRows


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
    for unit in units:
        if unit.role in {UnitRole.GAS, UnitRole.MIXED}:
            request = BmrsRows(BMRS_MNZT, (unit.bm_unit,), first, last)
            jobs.append(Job(Path("bmrs") / "MNZT" / f"{unit.bm_unit}.jsonl", request))
    if BREAKDOWN_2024_25[0] <= first and last <= BREAKDOWN_2024_25[1]:
        breakdown = DayValueRows(
            CONSTRAINT_BREAKDOWN_2024_25, BREAKDOWN_FIELDS, "Date", first, last
        )
        jobs.append(Job(Path("constraint_breakdown") / f"{first}.jsonl", breakdown))
    return tuple(jobs)


def _meta_path(path: Path) -> Path:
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
        meta = _meta_path(target)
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
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    policy = read_policy(repo_root / CONFIG, repo_root)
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


if __name__ == "__main__":
    raise SystemExit(main())
