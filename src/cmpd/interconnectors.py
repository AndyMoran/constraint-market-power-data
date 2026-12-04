"""PLAN §5.3: the interconnectors on each group's relief side, and their BM units.

Gate 0 left interconnector units (`I_`) out of the hand tables, since they
are not plant. PLAN §5.3 still needs them: they count as zero offered energy
in every view, at their offered volume in a sensitivity, and their flagged
acceptances count in R (PLAN v2.1.24). A link is on a relief side when the
diagram places its landing substation there (`substation_sides.csv`).

Each link has many BM units, one pair per trader, so the pull fetches a
link's units together and the loader splits the rows by `bmUnit`.
"""

from __future__ import annotations

import csv
import hashlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LINKS_PATH = Path("data") / "reference" / "interconnectors.csv"
SIDES_PATH = Path("data") / "reference" / "substation_sides.csv"
RELIEF_SIDE = {"SEIMPPR23": "inside", "FLOWSTH": "south"}
BATCH_SIZE = 50  # units per request, to keep each URL short
BATCH_FOLDER = "_links"


class InterconnectorError(ValueError):
    """The interconnector table or a BM unit list is not as expected."""


@dataclass(frozen=True)
class Link:
    """One interconnector, by BMRS's `interconnectorId`, and where it lands."""

    interconnector_id: str
    name: str
    landing_substation: str


def read_links(path: Path) -> tuple[Link, ...]:
    """The interconnector table, in file order; each ID once."""
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    links: list[Link] = []
    for row in rows:
        link = Link(
            row["interconnector_id"].strip(),
            row["link"].strip(),
            row["landing_substation"].strip(),
        )
        if not all((link.interconnector_id, link.name, link.landing_substation)):
            raise InterconnectorError(f"{path.name}: a row with an empty field")
        if any(x.interconnector_id == link.interconnector_id for x in links):
            raise InterconnectorError(
                f"{path.name}: {link.interconnector_id} listed twice"
            )
        links.append(link)
    return tuple(links)


def relief_links(
    links: Iterable[Link], sides_path: Path, group: str
) -> tuple[str, ...]:
    """The interconnector IDs whose landing substation is on `group`'s relief side.

    A landing substation the diagram does not show is on neither relief side.
    """
    column = f"{group.lower()}_side"
    with sides_path.open(encoding="utf-8", newline="") as handle:
        sides = {r["diagram_label"].strip(): r[column] for r in csv.DictReader(handle)}
    relief = RELIEF_SIDE[group]
    return tuple(
        sorted(
            link.interconnector_id
            for link in links
            if sides.get(link.landing_substation) == relief
        )
    )


def link_units(
    reference: Iterable[Mapping[str, Any]], ids: Iterable[str]
) -> dict[str, tuple[str, ...]]:
    """Each wanted link's Elexon BM unit IDs, sorted, from BMRS's BM unit list.

    The list is BMRS's as of the day it was fetched, so a unit retired
    before then is missing; the pull states the list's date.
    """
    wanted = set(ids)
    found: dict[str, set[str]] = {i: set() for i in sorted(wanted)}
    for row in reference:
        link = str(row.get("interconnectorId") or "").strip()
        unit = str(row.get("elexonBmUnit") or "").strip()
        if link in wanted and unit:
            found[link].add(unit)
    empty = [i for i, units in found.items() if not units]
    if empty:
        raise InterconnectorError(f"no BM units listed for {', '.join(empty)}")
    return {i: tuple(sorted(units)) for i, units in found.items()}


def batches(
    units: Sequence[str], size: int = BATCH_SIZE
) -> tuple[tuple[str, ...], ...]:
    """Sorted units cut into requests of at most `size`."""
    if list(units) != sorted(set(units)):
        raise InterconnectorError("units must be sorted and distinct")
    return tuple(tuple(units[i : i + size]) for i in range(0, len(units), size))


def batch_name(link: str, units: Sequence[str]) -> str:
    """A batch's folder name: the link and a digest of its units.

    The digest changes when the unit list does, so a saved batch is never
    taken for a different set of units.
    """
    digest = hashlib.sha256("\n".join(units).encode("utf-8")).hexdigest()[:12]
    return f"{link}-{digest}"
