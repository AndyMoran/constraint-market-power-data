"""Gate 0 unit assignment: the 95% assigned and 5% unassigned checks.

PLAN §8, Gate 0. Recomputes both checks, every sensitivity and every binding
judgment from a group's committed hand table and `config/preregistration.yaml`.

The hand tables in `data/reference/` are reference tables written by hand at
Gate 0, not source data, so they are read directly rather than through the
access module. Their only quantity is BMRS `generationCapacity`, which the
plan treats as reference data (PLAN §14, REFERENCE role).

The share is relief-side MW over relief-side plus unassigned MW. Units placed
on the other side cannot be on the relief side, so they are left out, as are
excluded units and bracketed units (PLAN §8).
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum
from fractions import Fraction
from pathlib import Path

import yaml

# PLAN §5.1: each group's relief side and other side, as the hand tables write
# them. SEIMPPR23's relief side lies inside the boundary; FLOWSTH's lies south.
GROUP_SIDES: Mapping[str, tuple[str, str]] = {
    "SEIMPPR23": ("inside", "outside"),
    "FLOWSTH": ("south", "north"),
}
UNASSIGNED = "unassigned"
EXCLUDED = "excluded"

# Evidence prefixes that say why a unit is excluded (PLAN §8, "Not counted").
OUT_OF_SERVICE = "Out of service"
NOT_GENERATING = "Not generating plant"

# Flag texts that mark a postcode placement (PLAN §8, postcode rule).
POSTCODE_MARKS = ("ASSET MISMATCH", "POSTCODE DISTRICT")

# Flag text that marks a TEC site placed through a DNO substation the register
# names only at a lower voltage (PLAN §8, register substation rule).
ECR_SUBSTATION_MARK = "VIA ECR SUBSTATION"

# Firm flags that carry no judgment about the side: a register site on the
# diagram, a Scottish unit, or a firm side with only the asset link in doubt.
# Every other flag, and every exclusion, is a judgment the binding search tests.
FIRM_PLAIN = frozenset({"FIRM", "FIRM (Scotland)"})
FIRM_SIDE = "FIRM side"

WIND = "WIND"


class UnitAssignmentError(Exception):
    """A hand table or config that the unit-assignment check cannot use."""


class Flag(Enum):
    """A hand table's quality flag, by the head that starts it (PLAN §8)."""

    FIRM = "FIRM"
    PROVISIONAL = "PROVISIONAL"
    GROUP_RULE = "GROUP RULE"
    OFF_DIAGRAM_SITE = "OFF-DIAGRAM SITE"
    NAME_ONLY = "NAME ONLY"
    NO_SIDE = "NO SIDE"
    NO_MATCH = "NO MATCH"
    BRACKETED = "BRACKETED"
    EXCLUDED = "EXCLUDED"


PLACED_FLAGS = frozenset(
    {
        Flag.FIRM,
        Flag.PROVISIONAL,
        Flag.GROUP_RULE,
        Flag.OFF_DIAGRAM_SITE,
        Flag.NAME_ONLY,
    }
)
UNASSIGNED_FLAGS = frozenset({Flag.NO_SIDE, Flag.NO_MATCH, Flag.BRACKETED})


class Side(Enum):
    """Where a hand table puts a unit, relative to the group's relief side."""

    RELIEF = "relief"
    OTHER = "other"
    UNASSIGNED = "unassigned"
    EXCLUDED = "excluded"


@dataclass(frozen=True)
class Unit:
    """One BM unit's row in a hand table."""

    bmu_id: str
    capacity_mw: Fraction
    side: Side
    flag: Flag
    flag_text: str
    fuel_type: str
    evidence: str

    @property
    def is_judgment(self) -> bool:
        """True if the unit's side or exclusion rests on a judgment (PLAN §8)."""
        if self.flag is not Flag.FIRM:
            return True
        return not (
            self.flag_text in FIRM_PLAIN or self.flag_text.startswith(FIRM_SIDE)
        )

    @property
    def station(self) -> str:
        """The unit's station: its ID up to the first hyphen."""
        return self.bmu_id.split("-")[0]


@dataclass(frozen=True)
class Settings:
    """Gate 0's unit-assignment settings for one group, from the config."""

    group: str
    min_assigned_share: Fraction
    max_unassigned_share: Fraction
    bracketed: tuple[str, ...]
    sensitivities: tuple[str, ...]
    table: Path
    columns: tuple[str, ...]
    flag_heads: tuple[str, ...]


@dataclass(frozen=True)
class Tally:
    """Relief-side and unassigned MW under one treatment, and the check."""

    relief_mw: Fraction
    unassigned_mw: Fraction
    min_assigned_share: Fraction
    max_unassigned_share: Fraction

    @property
    def assigned_share(self) -> Fraction:
        """Relief-side MW over relief-side plus unassigned MW, exactly."""
        total = self.relief_mw + self.unassigned_mw
        if total == 0:
            raise UnitAssignmentError("no relief-side or unassigned capacity")
        return self.relief_mw / total

    @property
    def passes(self) -> bool:
        """True if both Gate 0 checks pass: at least 95% and at most 5%."""
        share = self.assigned_share
        return (
            share >= self.min_assigned_share and 1 - share <= self.max_unassigned_share
        )

    @property
    def margin_mw(self) -> Fraction:
        """Further unassigned MW the checks can take before either fails."""
        by_min = self.relief_mw * (1 - self.min_assigned_share)
        by_min /= self.min_assigned_share
        by_max = self.relief_mw * self.max_unassigned_share
        by_max /= 1 - self.max_unassigned_share
        return min(by_min, by_max) - self.unassigned_mw


@dataclass(frozen=True)
class Treatment:
    """A named alternative treatment and its tally."""

    name: str
    unit_ids: tuple[str, ...]
    tally: Tally


@dataclass(frozen=True)
class AssignmentReport:
    """PLAN §8, Gate 0: one group's unit-assignment check in full."""

    group: str
    units: tuple[Unit, ...]
    main: Tally
    bracket_runs: tuple[Treatment, ...]
    sensitivities: tuple[Treatment, ...]
    binding: tuple[Treatment, ...]


def _fraction(raw: object, where: str) -> Fraction:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise UnitAssignmentError(f"{where}: not a number: {raw!r}")
    share = Fraction(str(raw))
    if not 0 < share < 1:
        raise UnitAssignmentError(f"{where}: share out of range: {raw}")
    return share


def _mapping(raw: object, where: str) -> Mapping[str, object]:
    if not isinstance(raw, dict):
        raise UnitAssignmentError(f"config: {where} missing or not a mapping")
    return raw


def _strings(raw: object, where: str) -> tuple[str, ...]:
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        raise UnitAssignmentError(f"config: {where} must be a list of strings")
    return tuple(raw)


def read_settings(config_path: Path, group: str, repo_root: Path) -> Settings:
    """Read the group's unit-assignment settings from the config. PLAN §8."""
    if group not in GROUP_SIDES:
        raise UnitAssignmentError(f"unknown group {group!r}")
    loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    gate0 = _mapping(_mapping(loaded, "top level").get("gate0"), "gate0")
    block = _mapping(gate0.get("unit_assignment"), "gate0.unit_assignment")
    tables = _mapping(gate0.get("hand_tables"), "gate0.hand_tables")
    columns = _mapping(block.get("hand_table_columns"), "hand_table_columns")
    bracketed = _mapping(block.get("bracketed_units", {}), "bracketed_units")
    table = tables.get(group)
    if not isinstance(table, str):
        raise UnitAssignmentError(f"config: no hand table for {group}")
    side_column = f"{group.lower()}_side"
    required = [
        *_strings(columns.get("reference"), "hand_table_columns.reference"),
        *_strings(columns.get("placement"), "hand_table_columns.placement"),
    ]
    flags = _strings(block.get("quality_flags"), "quality_flags")
    return Settings(
        group=group,
        min_assigned_share=_fraction(
            block.get("min_assigned_share"), "min_assigned_share"
        ),
        max_unassigned_share=_fraction(
            block.get("max_unassigned_share"), "max_unassigned_share"
        ),
        bracketed=_strings(bracketed.get(group, []), f"bracketed_units.{group}"),
        sensitivities=_strings(block.get("sensitivities"), "sensitivities"),
        table=repo_root / table,
        columns=tuple(side_column if c == "side" else c for c in required),
        flag_heads=tuple(f.split(":")[0].strip() for f in flags),
    )


def parse_flag(text: str, heads: Sequence[str]) -> Flag:
    """The flag whose head starts the text, choosing the longest head.

    Raises UnitAssignmentError for a flag that starts with no head in the
    config's list, or whose head the code does not know.
    """
    matches = [h for h in heads if text.startswith(h)]
    if not matches:
        raise UnitAssignmentError(f"quality flag not in the config's list: {text!r}")
    head = max(matches, key=len)
    try:
        return Flag(head)
    except ValueError as err:
        raise UnitAssignmentError(f"quality flag head unknown: {head!r}") from err


def parse_capacity(raw: str, bmu_id: str) -> Fraction:
    """A unit's registered capacity in MW, exactly; never negative."""
    try:
        value = Decimal(raw.strip())
    except InvalidOperation as err:
        raise UnitAssignmentError(f"{bmu_id}: capacity not a number: {raw!r}") from err
    if not value.is_finite() or value < 0:
        raise UnitAssignmentError(f"{bmu_id}: capacity out of range: {raw!r}")
    return Fraction(value)


def parse_side(raw: str, group: str, bmu_id: str) -> Side:
    """The hand table's side for a unit, relative to the group's relief side."""
    relief, other = GROUP_SIDES[group]
    sides = {
        relief: Side.RELIEF,
        other: Side.OTHER,
        UNASSIGNED: Side.UNASSIGNED,
        EXCLUDED: Side.EXCLUDED,
    }
    if raw not in sides:
        raise UnitAssignmentError(f"{bmu_id}: side {raw!r} is not one of {group}'s")
    return sides[raw]


def check_unit(unit: Unit, bracketed: Sequence[str]) -> None:
    """Raise if a unit's side, flag and bracket status disagree. PLAN §8."""
    placed = unit.side in (Side.RELIEF, Side.OTHER)
    if placed and unit.flag not in PLACED_FLAGS:
        raise UnitAssignmentError(f"{unit.bmu_id}: placed but flagged {unit.flag}")
    if unit.side is Side.UNASSIGNED and unit.flag not in UNASSIGNED_FLAGS:
        raise UnitAssignmentError(f"{unit.bmu_id}: unassigned but flagged {unit.flag}")
    if (unit.side is Side.EXCLUDED) != (unit.flag is Flag.EXCLUDED):
        raise UnitAssignmentError(f"{unit.bmu_id}: side and EXCLUDED flag disagree")
    if (unit.flag is Flag.BRACKETED) != (unit.bmu_id in bracketed):
        raise UnitAssignmentError(f"{unit.bmu_id}: BRACKETED flag and config disagree")
    if unit.flag is Flag.EXCLUDED:
        _ = excluded_kind(unit)


def excluded_kind(unit: Unit) -> str:
    """Why a unit is excluded, from its evidence's opening words. PLAN §8."""
    for kind in (OUT_OF_SERVICE, NOT_GENERATING):
        if unit.evidence.startswith(kind):
            return kind
    raise UnitAssignmentError(f"{unit.bmu_id}: excluded without a stated reason")


def read_hand_table(settings: Settings) -> tuple[Unit, ...]:
    """Read and check a group's hand table, sorted by BM unit ID. PLAN §8."""
    with settings.table.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        header = tuple(reader.fieldnames or ())
        missing = [c for c in settings.columns if c not in header]
        if missing:
            raise UnitAssignmentError(f"{settings.table.name}: missing {missing}")
        rows = list(reader)
    return parse_units(rows, settings)


def parse_units(
    rows: Iterable[Mapping[str, str]], settings: Settings
) -> tuple[Unit, ...]:
    """Build checked units from hand-table rows; raise on any bad row."""
    side_column = f"{settings.group.lower()}_side"
    units: dict[str, Unit] = {}
    for row in rows:
        bmu_id = (row.get("bmu_id") or "").strip()
        if not bmu_id:
            raise UnitAssignmentError(f"{settings.group}: a row with no BM unit ID")
        if bmu_id in units:
            raise UnitAssignmentError(f"{bmu_id}: listed twice")
        flag_text = (row.get("quality_flag") or "").strip()
        unit = Unit(
            bmu_id=bmu_id,
            capacity_mw=parse_capacity(row.get("generation_capacity_mw") or "", bmu_id),
            side=parse_side(row.get(side_column) or "", settings.group, bmu_id),
            flag=parse_flag(flag_text, settings.flag_heads),
            flag_text=flag_text,
            fuel_type=(row.get("bmrs_fuel_type") or "").strip(),
            evidence=(row.get("evidence") or "").strip(),
        )
        check_unit(unit, settings.bracketed)
        units[bmu_id] = unit
    for bmu_id in settings.bracketed:
        if bmu_id not in units:
            raise UnitAssignmentError(f"{bmu_id}: bracketed but not in the table")
    return tuple(units[k] for k in sorted(units))


def tally(
    units: Sequence[Unit],
    settings: Settings,
    as_unassigned: frozenset[str] = frozenset(),
    as_relief: frozenset[str] = frozenset(),
) -> Tally:
    """Relief-side and unassigned MW, with some units moved. PLAN §8.

    Units in `as_unassigned` count as unassigned whatever their side, excluded
    and bracketed units included. Units in `as_relief` count on the relief
    side. Bracketed units not moved are left out.
    """
    relief_mw = Fraction(0)
    unassigned_mw = Fraction(0)
    for unit in units:
        if unit.bmu_id in as_unassigned:
            unassigned_mw += unit.capacity_mw
        elif unit.bmu_id in as_relief or unit.side is Side.RELIEF:
            relief_mw += unit.capacity_mw
        elif unit.side is Side.UNASSIGNED and unit.flag is not Flag.BRACKETED:
            unassigned_mw += unit.capacity_mw
    return Tally(
        relief_mw,
        unassigned_mw,
        settings.min_assigned_share,
        settings.max_unassigned_share,
    )


def _ids(units: Iterable[Unit]) -> frozenset[str]:
    return frozenset(u.bmu_id for u in units)


def sensitivity_units(name: str, units: Sequence[Unit]) -> frozenset[str]:
    """The units a named sensitivity counts as unassigned. PLAN §8.

    Placed units move only from the relief or other side; excluded units are
    brought in at their registered MW. Raises for a name the code does not know.
    """
    placed = [u for u in units if u.side in (Side.RELIEF, Side.OTHER)]
    excluded = [u for u in units if u.side is Side.EXCLUDED]
    group_rule = _ids(u for u in placed if u.flag is Flag.GROUP_RULE)
    weak_site = _ids(
        u for u in placed if u.flag in (Flag.OFF_DIAGRAM_SITE, Flag.NAME_ONLY)
    )
    provisional = [u for u in placed if u.flag is Flag.PROVISIONAL]
    if name == "group_rule_as_unassigned":
        return group_rule
    if name == "off_diagram_and_name_only_as_unassigned":
        return weak_site
    if name == "both":
        return group_rule | weak_site
    if name == "out_of_service_as_unassigned":
        return _ids(u for u in excluded if excluded_kind(u) == OUT_OF_SERVICE)
    if name == "not_generating_at_registered_mw":
        return _ids(u for u in excluded if excluded_kind(u) == NOT_GENERATING)
    if name == "provisional_landing_points_as_unassigned":
        return _ids(u for u in provisional if u.fuel_type == WIND)
    if name == "postcode_placements_as_unassigned":
        return _ids(
            u for u in provisional if any(m in u.flag_text for m in POSTCODE_MARKS)
        )
    if name == "ecr_substation_links_as_unassigned":
        return _ids(u for u in provisional if ECR_SUBSTATION_MARK in u.flag_text)
    raise UnitAssignmentError(f"unknown sensitivity {name!r}")


def binding_stations(
    units: Sequence[Unit], settings: Settings
) -> tuple[Treatment, ...]:
    """Each station resting on a judgment without which the group fails.

    PLAN §8: the report names every placement or exclusion without which a
    group fails. A station is tested if any of its placed or excluded units
    rests on a judgment (`Unit.is_judgment`); its units are counted as
    unassigned together. Firm placements are summarised by `firm_over_margin`.
    Sorted by capacity, largest first, then by station.
    """
    stations: dict[str, list[Unit]] = {}
    for unit in units:
        if unit.side in (Side.RELIEF, Side.OTHER, Side.EXCLUDED):
            stations.setdefault(unit.station, []).append(unit)
    ranked: list[tuple[Fraction, str, Treatment]] = []
    for station in sorted(stations):
        members = stations[station]
        if not any(u.is_judgment for u in members):
            continue
        moved = _ids(members)
        result = tally(units, settings, as_unassigned=moved)
        if not result.passes:
            mw = sum((u.capacity_mw for u in members), Fraction(0))
            ranked.append(
                (-mw, station, Treatment(station, tuple(sorted(moved)), result))
            )
    return tuple(t for _, _, t in sorted(ranked))


def firm_over_margin(
    units: Sequence[Unit], margin_mw: Fraction
) -> tuple[int, Fraction]:
    """Firm placed stations larger than the margin, and the largest one's MW.

    Any one of them, if its placement were refused, would fail the check.
    """
    stations: dict[str, Fraction] = {}
    for unit in units:
        if unit.side in (Side.RELIEF, Side.OTHER) and not unit.is_judgment:
            stations[unit.station] = stations.get(unit.station, Fraction(0)) + (
                unit.capacity_mw
            )
    over = sorted(mw for mw in stations.values() if mw > margin_mw)
    return len(over), (over[-1] if over else Fraction(0))


def bracket_runs(units: Sequence[Unit], settings: Settings) -> tuple[Treatment, ...]:
    """Each bracketed unit placed inside, outside, then unassigned. PLAN §8."""
    runs: list[Treatment] = []
    for bmu_id in sorted(settings.bracketed):
        one = frozenset({bmu_id})
        runs.extend(
            [
                Treatment(
                    f"{bmu_id} on relief side",
                    (bmu_id,),
                    tally(units, settings, as_relief=one),
                ),
                Treatment(
                    f"{bmu_id} off relief side", (bmu_id,), tally(units, settings)
                ),
                Treatment(
                    f"{bmu_id} unassigned",
                    (bmu_id,),
                    tally(units, settings, as_unassigned=one),
                ),
            ]
        )
    return tuple(runs)


def assess(units: Sequence[Unit], settings: Settings) -> AssignmentReport:
    """Run Gate 0's unit-assignment check, sensitivities and binding search."""
    sensitivities = tuple(
        Treatment(
            name,
            tuple(sorted(sensitivity_units(name, units))),
            tally(units, settings, as_unassigned=sensitivity_units(name, units)),
        )
        for name in settings.sensitivities
    )
    return AssignmentReport(
        group=settings.group,
        units=tuple(units),
        main=tally(units, settings),
        bracket_runs=bracket_runs(units, settings),
        sensitivities=sensitivities,
        binding=binding_stations(units, settings),
    )


def _mw(value: Fraction) -> str:
    return f"{float(value):.3f}"


def _share(t: Tally) -> str:
    return f"{float(t.assigned_share):.4f}\t{'pass' if t.passes else 'fail'}"


def format_report(report: AssignmentReport) -> list[str]:
    """The report as tab-separated lines, in a fixed order. PLAN §8.

    Totals and the main result first, then bracket runs, sensitivities and
    binding stations. Shares to four places; MW to three.
    """
    main = report.main
    share = main.assigned_share
    excluded_mw = sum(
        (u.capacity_mw for u in report.units if u.side is Side.EXCLUDED), Fraction(0)
    )
    lines = [
        f"group\t{report.group}",
        f"units\t{len(report.units)}",
        f"relief_mw\t{_mw(main.relief_mw)}",
        f"unassigned_mw\t{_mw(main.unassigned_mw)}",
        f"excluded_mw\t{_mw(excluded_mw)}",
        f"assigned_share\t{share.numerator}/{share.denominator}\t{float(share):.4f}",
        f"unassigned_share\t{float(1 - share):.4f}",
        f"min_assigned_share\t{float(main.min_assigned_share):.4f}",
        f"max_unassigned_share\t{float(main.max_unassigned_share):.4f}",
        f"result\t{'pass' if main.passes else 'fail'}",
        f"margin_mw\t{_mw(main.margin_mw)}",
    ]
    for run in report.bracket_runs:
        lines.append(f"bracket\t{run.name}\t{_share(run.tally)}")
    for sens in report.sensitivities:
        n_units = len(sens.unit_ids)
        lines.append(f"sensitivity\t{sens.name}\t{n_units} units\t{_share(sens.tally)}")
    n_firm, largest = firm_over_margin(report.units, main.margin_mw)
    lines.append(f"firm_over_margin\t{n_firm} stations\tlargest {_mw(largest)}")
    flags = {u.bmu_id: u.flag_text for u in report.units}
    for bind in report.binding:
        mw = sum(
            (u.capacity_mw for u in report.units if u.bmu_id in bind.unit_ids),
            Fraction(0),
        )
        kinds = sorted({flags[i] for i in bind.unit_ids})
        lines.append(
            f"binding\t{bind.name}\t{_mw(mw)}\t{'; '.join(kinds)}\t{_share(bind.tally)}"
        )
    return lines
