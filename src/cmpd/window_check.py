"""Check the window loader on the method window, records only (PLAN v2.1.24).

The loader (`cmpd.window`) is checked on winter 2024-25 before the freeze,
while every plan window is still unreadable. This module builds each
near-limit half-hour's records for each group's relief side and reports:

- how many unit half-hours are complete, and why the rest are not;
- BOALF's amendment and deemed flags, and acceptances whose own segments
  overlap, which the BSC rule of the highest-numbered acceptance cannot
  resolve;
- for SEIMPPR23's gas units and batteries, the loader's offer headroom,
  MEL x 0.5 h and flagged energy above PN against the event audit's own
  functions, which read the same files by another route (10-second steps);
- the hand-checked half-hours of `WORKED_EXAMPLES.md` §3, unit by unit,
  against the values worked by hand there.

It never builds portfolios or computes an index or a share: Part 2 does not
use the method window (PLAN §5.7, §6).

    python -m cmpd.window_check
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TextIO

from cmpd.access import read_policy
from cmpd.definitions import read_definitions
from cmpd.event_audit import (
    declared_energy,
    energy_above_pn,
    headroom,
    load_unit,
    view,
)
from cmpd.offered import (
    UnitInputs,
    UnitKind,
    UnitPeriod,
    gap_in,
    mel_energy_mwh,
    unit_period,
)
from cmpd.pull import (
    CONFIG,
    OUT_DIR,
    REFERENCE_PATH,
    AuditUnit,
    UnitRole,
    interconnector_units,
    read_audit_units,
)
from cmpd.pull import HAND_TABLE as SEIMPPR23_TABLE
from cmpd.relief import Action, UnitActions, accepted_mwh, forecast_count
from cmpd.score import UnitRecords, left_out
from cmpd.unit_assignment import Side, read_hand_table, read_settings
from cmpd.window import UnitSource, read_unit, unit_records

CHECK_DIR = Path("data/interim/window_check")
FORMAT_VERSION = 1
HALF_HOUR = timedelta(minutes=30)
# Loader and event audit agree when they differ by less than this. The event
# audit's 10-second steps are exact on whole-minute segments except where a
# level crosses PN or MEL inside a step (WORKED_EXAMPLES §5, choice 6).
AGREE_MWH = 0.05


@dataclass(frozen=True)
class HandValue:
    """A value worked by hand in WORKED_EXAMPLES.md §3, to one decimal place."""

    start: datetime
    bm_unit: str
    quantity: str  # "flagged_mwh" or "headroom_mwh"
    value_mwh: float
    where: str


def _t(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


HAND_VALUES = (
    HandValue(_t("2025-03-04T22:00"), "T_EECL-1", "flagged_mwh", 8.3, "§3.1"),
    HandValue(_t("2025-03-04T22:00"), "E_CLAYB-2", "headroom_mwh", 38.8, "§3.1"),
    HandValue(_t("2025-01-17T11:00"), "T_DAMC-1", "flagged_mwh", 112.0, "§3.2"),
    HandValue(_t("2025-01-17T11:00"), "T_KEMB-1", "headroom_mwh", 0.0, "§3.2"),
    HandValue(_t("2024-11-29T18:30"), "T_DAMC-1", "flagged_mwh", 240.0, "§3.4"),
)
HAND_TOLERANCE_MWH = 0.05  # the worked examples round to 0.1 MWh


@dataclass(frozen=True)
class UnitHalfHour:
    """What the loader gives for one unit and half-hour, before any portfolio."""

    bm_unit: str
    start: datetime
    status: str  # "complete" or the reason it is not
    offered_mw: float | None
    headroom_mwh: float | None
    mel_energy_mwh: float | None
    flagged_mwh: float | None
    opposing_mwh: float | None


def describe(bm_unit: str, start: datetime, records: UnitRecords) -> UnitHalfHour:
    """The loader's inputs and per-unit quantities for one unit and half-hour."""
    end = start + HALF_HOUR
    if records.absent:
        reason = "absent: outside its PN records"
        return UnitHalfHour(bm_unit, start, reason, None, None, None, None, None)
    accepted = accepted_mwh(
        UnitActions(bm_unit, records.actions, records.pn), start, end
    )
    flagged = opposing = None
    if not isinstance(accepted, tuple):
        accepted_status = accepted.reason
    else:
        flagged, opposing = float(accepted[0]), float(accepted[1])
        accepted_status = None
    if records.defect is not None:
        return UnitHalfHour(
            bm_unit, start, records.defect, None, None, None, flagged, opposing
        )
    inputs = UnitInputs(
        bm_unit, UnitKind.NON_STORAGE, records.pairs, records.pn, records.mel
    )
    period = unit_period(inputs, start, end)
    if not isinstance(period, UnitPeriod):
        return UnitHalfHour(
            bm_unit, start, period.reason, None, None, None, flagged, opposing
        )
    level = sum(p.level_mw for p in records.pairs if p.pair_id > 0 and p.level_mw > 0)
    mel_e = (
        float(mel_energy_mwh(records.mel, start, end))
        if gap_in(records.mel, start, end) is None
        else None
    )
    return UnitHalfHour(
        bm_unit,
        start,
        accepted_status or "complete",
        float(level),
        float(period.headroom_mwh),
        mel_e,
        flagged,
        opposing,
    )


def overlapping_acceptances(actions: Sequence[Action]) -> int:
    """Acceptances with two of their own segments overlapping in time."""
    count = 0
    for action in actions:
        ramps = sorted(action.ramps, key=lambda r: (r.start, r.end))
        if any(b.start < a.end for a, b in itertools.pairwise(ramps)):
            count += 1
    return count


def group_units(config: Path, repo_root: Path, group: str) -> tuple[str, ...]:
    """A group's relief-side and unassigned units, from its hand table."""
    settings = read_settings(config, group, repo_root)
    wanted = {Side.RELIEF, Side.UNASSIGNED}
    return tuple(u.bmu_id for u in read_hand_table(settings) if u.side in wanted)


def compare_with_audit(
    raw: Path,
    unit: AuditUnit,
    source: UnitSource,
    starts: Sequence[datetime],
    gate_closure: timedelta,
) -> list[dict[str, object]]:
    """Loader against event audit, one row per half-hour, for one audit unit."""
    data = load_unit(raw, unit)
    rows: list[dict[str, object]] = []
    for start in starts:
        end = start + HALF_HOUR
        records = unit_records(source, start, gate_closure)
        if records.absent:
            continue  # left out of the half-hour: nothing to compare
        mine = describe(unit.bm_unit, start, records)
        local = view(data, start - timedelta(hours=1), end + timedelta(hours=1))
        theirs = {
            "headroom_mwh": headroom(local, start, end),
            "mel_energy_mwh": declared_energy(local, start, end),
            "flagged_mwh": energy_above_pn(local, start, end, flagged_only=True)
            if local.acceptances
            else 0.0,
        }
        for name, other in theirs.items():
            value = getattr(mine, name)
            if value is None and other is None:
                continue
            agree = (
                value is not None
                and other is not None
                and abs(value - other) < AGREE_MWH
            )
            rows.append(
                {
                    "start": start.isoformat(),
                    "bm_unit": unit.bm_unit,
                    "role": unit.role.value,
                    "quantity": name,
                    "loader": "" if value is None else f"{value:.3f}",
                    "event_audit": "" if other is None else f"{other:.3f}",
                    "agree": agree,
                }
            )
    return rows


def check_group(
    raw: Path,
    group: str,
    units: Sequence[str],
    starts: Sequence[datetime],
    gate_closure: timedelta,
) -> tuple[dict[str, object], dict[str, UnitSource], list[UnitHalfHour]]:
    """Records-only summary for one group's near-limit half-hours."""
    statuses: Counter[str] = Counter()
    flags: Counter[str] = Counter()
    overlaps = 0
    no_rows: Counter[str] = Counter()
    sources: dict[str, UnitSource] = {}
    described: list[UnitHalfHour] = []
    for bm_unit in sorted(units):
        source = read_unit(raw, bm_unit)
        sources[bm_unit] = source
        flags.update(source.boalf_flags)
        overlaps += overlapping_acceptances(source.actions)
        for name, empty in (
            ("BOD", not source.bod),
            ("PN", not source.pn),
            ("MELS", not source.mel),
        ):
            if empty:
                no_rows[name] += 1
        for start in starts:
            row = describe(bm_unit, start, unit_records(source, start, gate_closure))
            described.append(row)
            statuses[_reason_class(row.status)] += 1
    complete_periods = sum(
        all(
            r.status == "complete" or r.status.startswith("absent")
            for r in described
            if r.start == s
        )
        for s in starts
    )
    summary: dict[str, object] = {
        "group": group,
        "near_limit_half_hours": len(starts),
        "units": len(units),
        "unit_half_hours": len(starts) * len(units),
        "unit_half_hours_by_status": dict(sorted(statuses.items())),
        "half_hours_with_every_unit_complete_or_absent": complete_periods,
        "units_with_no_rows": dict(sorted(no_rows.items())),
        "boalf_flags": dict(sorted(flags.items())),
        "acceptances_with_overlapping_segments": overlaps,
    }
    return summary, sources, described


def check_links(
    raw: Path,
    links: Mapping[str, Sequence[str]],
    starts: Sequence[datetime],
    gate_closure: timedelta,
) -> dict[str, object]:
    """Records-only summary of one group's relief-side interconnectors.

    Interconnectors offer nothing in any view; what matters is the flagged
    energy their acceptances add to R, so that is what is reported, by link.
    """
    found: dict[str, object] = {}
    for link, units in sorted(links.items()):
        statuses: Counter[str] = Counter()
        flags: Counter[str] = Counter()
        flagged = 0.0
        with_acceptances = 0
        for bm_unit in units:
            source = read_unit(raw, bm_unit)
            flags.update(source.boalf_flags)
            with_acceptances += bool(source.actions)
            for start in starts:
                records = unit_records(source, start, gate_closure)
                reason = left_out(UnitKind.INTERCONNECTOR, records)
                if reason is not None:
                    statuses[reason] += 1
                    continue
                row = describe(bm_unit, start, records)
                statuses[_reason_class(row.status)] += 1
                flagged += row.flagged_mwh or 0.0
        found[link] = {
            "units": len(units),
            "units_with_acceptances": with_acceptances,
            "flagged_mwh_in_near_limit_half_hours": round(flagged, 3),
            "unit_half_hours_by_status": dict(sorted(statuses.items())),
            "boalf_flags": dict(sorted(flags.items())),
        }
    return found


def _reason_class(status: str) -> str:
    """A status without its times, so reasons can be counted."""
    return status.split(" at ")[0].split(" from ")[0]


def _write_csv(path: Path, rows: Sequence[Mapping[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        if rows:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]), delimiter="\t")
            writer.writeheader()
            writer.writerows(rows)


def hand_rows(described: Sequence[UnitHalfHour]) -> list[dict[str, object]]:
    """The loader's values for WORKED_EXAMPLES §3 against the hand values."""
    index = {(r.bm_unit, r.start): r for r in described}
    rows: list[dict[str, object]] = []
    for hand in HAND_VALUES:
        found = index.get((hand.bm_unit, hand.start))
        value = None if found is None else getattr(found, hand.quantity)
        rows.append(
            {
                "where": hand.where,
                "start": hand.start.isoformat(),
                "bm_unit": hand.bm_unit,
                "quantity": hand.quantity,
                "hand": f"{hand.value_mwh:.1f}",
                "loader": "" if value is None else f"{value:.3f}",
                "agree": value is not None
                and abs(value - hand.value_mwh) < HAND_TOLERANCE_MWH,
            }
        )
    return rows


def run_check(repo_root: Path, raw: Path, out_dir: Path) -> dict[str, object]:
    """Run every check and write the summary and tables; return the summary."""
    config = repo_root / CONFIG
    policy = read_policy(config, repo_root)
    method = policy.method_window
    if method is None:
        raise SystemExit("the method window is not enabled in the config")
    definitions = read_definitions(config)
    gate = timedelta(minutes=definitions.gate_closure_minutes_before_start)
    report: dict[str, object] = {"format_version": FORMAT_VERSION, "groups": []}
    groups: list[dict[str, object]] = []
    all_described: list[UnitHalfHour] = []
    audit_rows: list[dict[str, object]] = []
    for group in (definitions.primary.code, definitions.negative_control.code):
        rows = tuple(
            r
            for p in sorted((raw / "flows" / group).glob("*.jsonl"))
            for r in _jsonl(p)
        )
        count = forecast_count(
            group, rows, method.first, method.last, definitions.min_flow_to_limit_ratio
        )
        starts = list(count.near_limit)
        if group == definitions.primary.code:
            starts = sorted({*starts, *(h.start for h in HAND_VALUES)})
        units = group_units(config, repo_root, group)
        summary, sources, described = check_group(raw, group, units, starts, gate)
        links = interconnector_units(repo_root, [group], raw / REFERENCE_PATH)
        summary["interconnectors"] = check_links(raw, links, starts, gate)
        groups.append(summary)
        all_described.extend(described)
        if group == definitions.primary.code:
            for unit in read_audit_units(repo_root / SEIMPPR23_TABLE):
                if unit.role in {UnitRole.GAS, UnitRole.BATTERY}:
                    audit_rows.extend(
                        compare_with_audit(
                            raw, unit, sources[unit.bm_unit], starts, gate
                        )
                    )
    report["groups"] = groups
    report["event_audit_comparisons"] = len(audit_rows)
    report["event_audit_disagreements"] = sum(not r["agree"] for r in audit_rows)
    hand = hand_rows(all_described)
    report["hand_values_agreeing"] = (
        f"{sum(bool(r['agree']) for r in hand)} of {len(hand)}"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    _write_csv(out_dir / "against_event_audit.tsv", audit_rows)
    _write_csv(out_dir / "against_hand_values.tsv", hand)
    return report


def _jsonl(path: Path) -> list[dict[str, object]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def main(
    argv: Sequence[str] | None = None,
    repo_root: Path = Path("."),
    out: TextIO = sys.stdout,
) -> int:
    """Check the loader on the method window and print the summary."""
    parser = argparse.ArgumentParser(prog="cmpd.window_check")
    parser.add_argument("--raw", type=Path, default=OUT_DIR)
    parser.add_argument("--out", type=Path, default=CHECK_DIR)
    args = parser.parse_args(argv)
    report = run_check(repo_root, repo_root / args.raw, repo_root / args.out)
    print(json.dumps(report, indent=2, sort_keys=True), file=out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
