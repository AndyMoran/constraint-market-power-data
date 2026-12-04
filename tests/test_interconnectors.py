"""The relief-side interconnectors and their BM units (PLAN §5.3, v2.1.24)."""

from __future__ import annotations

from pathlib import Path

import pytest

from cmpd.interconnectors import (
    LINKS_PATH,
    SIDES_PATH,
    InterconnectorError,
    Link,
    batch_name,
    batches,
    link_units,
    read_links,
    relief_links,
)

ROOT = Path(__file__).resolve().parents[1]


def test_committed_links_land_where_the_diagram_says() -> None:
    links = read_links(ROOT / LINKS_PATH)
    assert relief_links(links, ROOT / SIDES_PATH, "SEIMPPR23") == (
        "BRITNED",
        "ELECLINK",
        "FRANCE",
        "NEMOLINK",
    )
    assert relief_links(links, ROOT / SIDES_PATH, "FLOWSTH") == (
        "BRITNED",
        "ELECLINK",
        "FRANCE",
        "GREENLINK",
        "IFA2",
        "NEMOLINK",
    )


def test_a_landing_point_off_the_diagram_is_on_neither_side() -> None:
    links = (Link("MOYLE", "Moyle", "AUCHENCROSH"),)
    assert relief_links(links, ROOT / SIDES_PATH, "FLOWSTH") == ()


@pytest.mark.parametrize(
    ("body", "match"),
    [
        ("A,a,\n", "empty field"),
        ("A,a,X\nA,b,Y\n", "listed twice"),
    ],
)
def test_read_links_rejects_bad_rows(tmp_path: Path, body: str, match: str) -> None:
    path = tmp_path / "links.csv"
    path.write_text("interconnector_id,link,landing_substation\n" + body)
    with pytest.raises(InterconnectorError, match=match):
        read_links(path)


def test_link_units_from_the_bm_unit_list() -> None:
    rows: list[dict[str, str | None]] = [
        {"elexonBmUnit": "I_IFD-B", "interconnectorId": "FRANCE"},
        {"elexonBmUnit": "I_IFD-A", "interconnectorId": "FRANCE"},
        {"elexonBmUnit": "I_IFD-A", "interconnectorId": "FRANCE"},
        {"elexonBmUnit": "I_IVD-A", "interconnectorId": "VIKINGLINK"},
        {"elexonBmUnit": "T_X-1", "interconnectorId": None},
    ]
    assert link_units(rows, ["FRANCE"]) == {"FRANCE": ("I_IFD-A", "I_IFD-B")}
    with pytest.raises(InterconnectorError, match="no BM units listed for NSL"):
        link_units(rows, ["FRANCE", "NSL"])


def test_batches_and_their_names() -> None:
    units = [f"U{i:03d}" for i in range(120)]
    cut = batches(units)
    assert [len(b) for b in cut] == [50, 50, 20]
    assert [u for b in cut for u in b] == units
    assert batch_name("FRANCE", cut[0]) != batch_name("FRANCE", cut[1])
    assert batch_name("FRANCE", cut[0]).startswith("FRANCE-")
    with pytest.raises(InterconnectorError, match="sorted"):
        batches(["B", "A"])
