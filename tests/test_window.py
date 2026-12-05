"""Tests for the window loader (PIPELINE_RULES §17, PLAN §5.3-5.6)."""

from __future__ import annotations

import json
import random
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from cmpd.access import DateWindow
from cmpd.offered import (
    MdoNotice,
    OfferPair,
    Ramp,
    UnitInputs,
    UnitKind,
    UnitPeriod,
    unit_period,
)
from cmpd.pull import REFERENCE_PATH
from cmpd.quantities import MW, MWh
from cmpd.relief import Action
from cmpd.score import UnitRecords
from cmpd.window import (
    Declaration,
    MethodWindowScoring,
    Segment,
    UnitSource,
    WindowError,
    actions_from,
    adopted_by,
    bod_pairs,
    build_records,
    declarations_from,
    forecast_rows,
    interconnector_records,
    lead_parties,
    load_window,
    mdo_notices,
    mel_ramps,
    pn_ramps,
    read_parents,
    read_unit,
    relief_records,
    segment,
    unit_kind,
    unit_parents,
    unit_records,
    unit_rows,
)

GATE = timedelta(hours=1)
T0 = datetime(2025, 1, 17, 11, 0, tzinfo=UTC)
T1 = T0 + timedelta(minutes=30)
METHOD = DateWindow("method_development", date(2024, 11, 6), date(2025, 3, 31))


def _at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def _z(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _span(
    a: datetime, b: datetime, lo: float, hi: float | None = None
) -> dict[str, object]:
    return {
        "timeFrom": _z(a),
        "timeTo": _z(b),
        "levelFrom": lo,
        "levelTo": lo if hi is None else hi,
    }


def _ramp(a: float, b: float, lo: float, hi: float | None = None) -> Ramp:
    return Ramp(_at(a), _at(b), MW(lo), MW(lo if hi is None else hi))


def _notice(a: float, b: float, level: float, notified: float, seq: int = 0) -> Segment:
    return Segment(_ramp(a, b, level), _at(notified), seq)


# --- Segments --------------------------------------------------------------------


def test_segment_drops_a_zero_length_step() -> None:
    assert segment(_span(T0, T0, 5.0)) is None


def test_segment_raises_on_a_reversed_span() -> None:
    with pytest.raises(WindowError, match="ends before"):
        segment(_span(T1, T0, 5.0))


def test_segment_raises_on_a_time_without_a_zone() -> None:
    row = {
        "timeFrom": "2025-01-17T11:00:00",
        "timeTo": "2025-01-17T11:30:00",
        "levelFrom": 1,
        "levelTo": 1,
    }
    with pytest.raises(WindowError, match="without a zone"):
        segment(row)


def test_pn_merges_exact_copies() -> None:
    ramp = _ramp(0, 30, 100)
    assert pn_ramps((ramp, ramp), T0, T1) == (ramp,)


def test_pn_overlap_with_different_levels_is_a_defect() -> None:
    result = pn_ramps((_ramp(0, 30, 100), _ramp(0, 30, 90)), T0, T1)
    assert isinstance(result, str)
    assert "overlap" in result


def test_pn_keeps_only_segments_touching_the_half_hour() -> None:
    before, inside = _ramp(-30, 0, 10), _ramp(0, 30, 20)
    assert pn_ramps((before, inside), T0, T1) == (inside,)


# --- MEL as known at each instant ---------------------------------------------------


def test_mel_switches_to_a_later_notice_when_it_is_made() -> None:
    """Notice A (made 10:55) gives 100 MW over the half-hour. Notice B, made
    at 11:15, gives 50 MW from 11:10. B is not known before 11:15, so MEL is
    100 MW from 11:00 to 11:15 and 50 MW from 11:15 to 11:30.
    """
    a = _notice(0, 30, 100, notified=-5)
    b = _notice(10, 30, 50, notified=15)
    assert mel_ramps((a, b), T0, T1) == (
        _ramp(0, 10, 100),
        _ramp(10, 15, 100),
        _ramp(15, 30, 50),
    )


def test_mel_headroom_hand_worked() -> None:
    """With 200 MW offered and PN zero, headroom is the MEL integral:
    100 MW x 15 min + 50 MW x 15 min = 25 + 12.5 = 37.5 MWh.
    """
    mel = mel_ramps(
        (_notice(0, 30, 100, notified=-5), _notice(10, 30, 50, notified=15)), T0, T1
    )
    assert not isinstance(mel, str)
    inputs = UnitInputs(
        "U", UnitKind.NON_STORAGE, (OfferPair(1, MW(200)),), (_ramp(0, 30, 0),), mel
    )
    period = unit_period(inputs, T0, T1)
    assert isinstance(period, UnitPeriod)
    assert period.headroom_mwh == pytest.approx(37.5)


def test_mel_leaves_an_unknown_piece_out() -> None:
    """A notice made at 11:10 for the whole half-hour leaves 11:00-11:10 unknown."""
    assert mel_ramps((_notice(0, 30, 100, notified=10),), T0, T1) == (
        _ramp(10, 30, 100),
    )


def test_mel_later_sequence_wins_at_the_same_time() -> None:
    first = _notice(0, 30, 100, notified=-5, seq=1)
    second = _notice(0, 30, 80, notified=-5, seq=2)
    assert mel_ramps((first, second), T0, T1) == (_ramp(0, 30, 80),)


def test_mel_tie_with_different_levels_is_a_defect() -> None:
    result = mel_ramps(
        (_notice(0, 30, 100, notified=-5), _notice(0, 30, 80, notified=-5)), T0, T1
    )
    assert isinstance(result, str)
    assert "tied" in result


def test_mel_notice_without_a_time_raises() -> None:
    with pytest.raises(WindowError, match="notification time"):
        mel_ramps((Segment(_ramp(0, 30, 100)),), T0, T1)


# --- BOD ---------------------------------------------------------------------------


def _pair(
    pair_id: int, level: float, level_to: float | None = None, offer: float = 50.0
) -> dict[str, object]:
    return {
        "pairId": pair_id,
        "levelFrom": level,
        "levelTo": level if level_to is None else level_to,
        "offer": offer,
        "bid": offer - 5,
    }


def test_bod_pairs_sorted_by_number() -> None:
    assert bod_pairs([_pair(2, 20), _pair(-1, -30), _pair(1, 10)]) == (
        OfferPair(-1, MW(-30)),
        OfferPair(1, MW(10)),
        OfferPair(2, MW(20)),
    )


def test_bod_exact_copies_merge() -> None:
    assert bod_pairs([_pair(1, 10), _pair(1, 10)]) == (OfferPair(1, MW(10)),)


def test_bod_pair_listed_twice_differently_is_a_defect() -> None:
    result = bod_pairs([_pair(1, 10), _pair(1, 12)])
    assert isinstance(result, str)
    assert "listed twice" in result


def test_bod_level_changing_in_the_half_hour_is_a_defect() -> None:
    result = bod_pairs([_pair(1, 10, 12)])
    assert isinstance(result, str)
    assert "changes" in result


def test_bod_empty_gives_no_pairs() -> None:
    assert bod_pairs([]) == ()


# --- BOALF -------------------------------------------------------------------------


def _boalf(
    number: int, a: datetime, b: datetime, level: float, so: object
) -> dict[str, object]:
    return {
        **_span(a, b, level),
        "acceptanceNumber": number,
        "soFlag": so,
        "acceptanceTime": _z(a - GATE),
        "amendmentFlag": "ORI",
        "deemedBoFlag": False,
    }


def test_actions_group_by_number_and_carry_the_flag() -> None:
    rows = [
        _boalf(7, _at(0), _at(10), 100, False),
        _boalf(7, _at(10), _at(30), 100, True),
        _boalf(7, _at(10), _at(10), 100, False),  # a step marker, dropped
        _boalf(3, _at(0), _at(30), 50, "false"),
    ]
    actions = actions_from(rows)
    assert [a.number for a in actions] == [3, 7]
    assert [a.so_flag for a in actions] == [False, True]
    assert len(actions[1].ramps) == 2


# --- MDO and adoption --------------------------------------------------------------


def _decl(dataset: str, level: float, published: float) -> Declaration:
    return Declaration(dataset, _at(published), _ramp(-60, 60, level))


def test_default_declaration_does_not_adopt() -> None:
    assert not adopted_by([_decl("MDO", 9999, -120)], T0 - GATE)


def test_declaration_published_after_gate_closure_does_not_adopt() -> None:
    assert not adopted_by([_decl("MDB", -40, -30)], T0 - GATE)


def test_non_default_declaration_before_gate_closure_adopts() -> None:
    assert adopted_by([_decl("MDB", -40, -61)], T0 - GATE)


def test_mdo_notices_valued_at_the_start_and_only_mdo() -> None:
    """A ramp from 20 MWh at 10:00 to 80 MWh at 12:00 is 50 MWh at 11:00."""
    ramp = Declaration("MDO", _at(-90), Ramp(_at(-60), _at(60), MW(20), MW(80)))
    mdb = _decl("MDB", -40, -90)
    late = _decl("MDO", 30, -10)
    assert mdo_notices([ramp, mdb, late], T0, T0 - GATE) == (
        MdoNotice(_at(-90), T0, T1, MWh(50.0)),
    )


def test_declarations_from_rows() -> None:
    rows = [
        {**_span(_at(0), _at(30), 12.0), "publishTime": _z(_at(-70))},
        {**_span(_at(0), _at(0), 12.0), "publishTime": _z(_at(-70))},
    ]
    assert declarations_from("MDO", rows) == [
        Declaration("MDO", _at(-70), _ramp(0, 30, 12.0))
    ]


# --- One unit from saved files --------------------------------------------------------


def _write(
    raw: Path,
    dataset: str,
    unit: str,
    rows: Sequence[Mapping[str, object]],
    name: str = "2025-01-01.jsonl",
) -> None:
    folder = raw / "bmrs" / dataset / unit
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows), encoding="utf-8"
    )


def _unit_files(raw: Path, unit: str = "T_X-1") -> None:
    period = {"settlementDate": "2025-01-17", "settlementPeriod": 23}
    _write(
        raw,
        "BOD",
        unit,
        [
            {**period, **_span(T0, T1, 0), **_pair(1, 60)},
            {**period, **_span(T0, T1, 0), **_pair(-1, -60)},
        ],
    )
    _write(
        raw,
        "PN",
        unit,
        [{**period, **_span(T0, T1, 100)}, {**period, **_span(T0, T0, 100)}],
    )
    _write(
        raw,
        "MELS",
        unit,
        [
            {
                **_span(_at(-30), _at(60), 140),
                "notificationTime": _z(_at(-40)),
                "notificationSequence": 1,
            },
        ],
    )
    _write(raw, "BOALF", unit, [_boalf(11, _at(0), _at(30), 130, True)])


def test_unit_records_hand_worked(tmp_path: Path) -> None:
    """PN 100 MW, MEL 140 MW, one offer pair of 60 MW: headroom is
    min(60, 140 - 100) = 40 MW for half an hour, 20 MWh. One flagged
    acceptance at 130 MW gives 30 MW above PN, 15 MWh of R.
    """
    _unit_files(tmp_path)
    source = read_unit(tmp_path, "T_X-1")
    records = unit_records(source, T0, GATE)
    assert records.defect is None
    assert records.pairs == (OfferPair(-1, MW(-60)), OfferPair(1, MW(60)))
    assert not records.adopted
    inputs = UnitInputs(
        "T_X-1", UnitKind.NON_STORAGE, records.pairs, records.pn, records.mel
    )
    period = unit_period(inputs, T0, T1)
    assert isinstance(period, UnitPeriod)
    assert period.headroom_mwh == pytest.approx(20.0)
    assert [a.number for a in records.actions] == [11]
    assert source.boalf_flags == {"amendmentFlag=ORI": 1, "deemedBoFlag=False": 1}


def test_unit_records_other_period_has_no_bod(tmp_path: Path) -> None:
    _unit_files(tmp_path)
    records = unit_records(read_unit(tmp_path, "T_X-1"), T1, GATE)
    assert records.pairs == ()
    assert records.actions == ()


def test_unit_records_report_a_defect(tmp_path: Path) -> None:
    _unit_files(tmp_path)
    _write(tmp_path, "PN", "T_X-1", [{**_span(T0, T1, 90)}], name="2025-01-02.jsonl")
    records = unit_records(read_unit(tmp_path, "T_X-1"), T0, GATE)
    assert records.defect is not None
    assert "PN segments overlap" in records.defect
    assert records.pn == ()


def test_unit_records_need_an_aware_start(tmp_path: Path) -> None:
    _unit_files(tmp_path)
    with pytest.raises(WindowError, match="naive"):
        unit_records(read_unit(tmp_path, "T_X-1"), T0.replace(tzinfo=None), GATE)


def test_unit_records_at_the_autumn_clock_change(tmp_path: Path) -> None:
    """On 27 October 2024 the settlement day starts at 23:00 UTC on the 26th
    (midnight BST). Periods 1-4 are 23:00-01:00 UTC, so the half-hour from
    01:00 UTC, the second 01:00 local, is period 5.
    """
    start = datetime(2024, 10, 27, 1, 0, tzinfo=UTC)
    _write(
        tmp_path,
        "BOD",
        "T_Y-1",
        [
            {
                "settlementDate": "2024-10-27",
                "settlementPeriod": 5,
                **_span(start, start + timedelta(minutes=30), 0),
                **_pair(1, 25),
            },
        ],
    )
    _write(
        tmp_path,
        "PN",
        "T_Y-1",
        [
            {
                "settlementDate": "2024-10-27",
                "settlementPeriod": 5,
                **_span(start, start + timedelta(minutes=30), 0),
            }
        ],
    )
    records = unit_records(read_unit(tmp_path, "T_Y-1"), start, GATE)
    assert records.pairs == (OfferPair(1, MW(25)),)


def test_unit_with_no_files_has_empty_records(tmp_path: Path) -> None:
    records = unit_records(read_unit(tmp_path, "T_NONE-1"), T0, GATE)
    assert records == UnitRecords(pairs=(), pn=(), mel=(), actions=(), absent=True)


# --- Units and the window -----------------------------------------------------------


def _hand(
    bm_unit: str, side: str, plant: str, mw: str = "100", peaker: str = ""
) -> dict[str, str]:
    return {
        "bmu_id": bm_unit,
        "seimppr23_side": side,
        "register_plant_type": plant,
        "generation_capacity_mw": mw,
        "peaker_tag": peaker,
    }


@pytest.mark.parametrize(
    ("plant", "kind"),
    [
        ("CCGT", UnitKind.NON_STORAGE),
        ("Energy Storage System", UnitKind.BATTERY),
        ("Demand;ESS;PV", UnitKind.BATTERY),
        ("Energy Storage System;Gas Reciprocating", UnitKind.NON_STORAGE),
        ("Wind Offshore", UnitKind.NON_STORAGE),
        ("?", None),
    ],
)
def test_unit_kind(plant: str, kind: UnitKind | None) -> None:
    assert unit_kind(plant) is kind


def test_relief_records() -> None:
    rows = [
        _hand("T_GAS-1", "inside", "OCGT", "30", "peaker"),
        _hand("T_MIX-1", "inside", "Energy Storage System;Gas Reciprocating", "40"),
        _hand("T_BAT-1", "inside", "Energy Storage System", "50"),
        _hand("T_OUT-1", "outside", "CCGT"),
        _hand("T_ENF-1", "unassigned", "CCGT", "444"),
        _hand("E_HUT-2", "inside", "?"),
    ]
    units, left_out = relief_records(
        rows,
        "SEIMPPR23",
        {"T_GAS-1": "Lead A", "T_BAT-1": "Lead B"},
        bracketed=["T_ENF-1"],
        parents={"T_BAT-1": "Parent P"},
    )
    by_id = {u.bm_unit: u for u in units}
    assert sorted(by_id) == ["T_BAT-1", "T_ENF-1", "T_GAS-1", "T_MIX-1"]
    assert by_id["T_GAS-1"].gas_mw == pytest.approx(30.0)
    assert by_id["T_GAS-1"].peaker
    assert by_id["T_MIX-1"].gas_mw == pytest.approx(40.0)
    assert not by_id["T_MIX-1"].peaker
    assert by_id["T_BAT-1"].kind is UnitKind.BATTERY
    assert by_id["T_BAT-1"].gas_mw == 0.0
    assert by_id["T_BAT-1"].parent == "Parent P"
    assert by_id["T_ENF-1"].bracketed
    assert by_id["T_MIX-1"].lead_party == ""
    assert left_out == (("E_HUT-2", "no register plant type"),)


def test_relief_records_need_a_plant_type_column() -> None:
    rows = [{"bmu_id": "T_A-1", "flowsth_side": "south", "generation_capacity_mw": "1"}]
    with pytest.raises(WindowError, match="register_plant_type"):
        relief_records(rows, "FLOWSTH", {}, bracketed=[])


def test_lead_parties(tmp_path: Path) -> None:
    path = tmp_path / REFERENCE_PATH
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps({"elexonBmUnit": "T_A-1", "leadPartyName": " Lead A "})
        + "\n"
        + json.dumps({"elexonBmUnit": None, "leadPartyName": "X"})
        + "\n",
        encoding="utf-8",
    )
    assert lead_parties(tmp_path) == {"T_A-1": "Lead A"}


def test_lead_parties_need_the_saved_list(tmp_path: Path) -> None:
    with pytest.raises(WindowError, match="no saved BM unit list"):
        lead_parties(tmp_path)


def test_forecast_rows_need_saved_files(tmp_path: Path) -> None:
    with pytest.raises(WindowError, match="no saved forecast"):
        forecast_rows(tmp_path, "SEIMPPR23")


def _flows(raw: Path) -> None:
    folder = raw / "flows" / "SEIMPPR23"
    folder.mkdir(parents=True)
    (folder / "2025-12-01.jsonl").write_text(
        json.dumps(
            {
                "Date_ Time GMT_BST": "2025-12-01T11:00:00",
                "Flow_MW": 99,
                "Limit_MW": 100,
            }
        )
        + "\n",
        encoding="utf-8",
    )


def test_load_window_refuses_the_method_window(tmp_path: Path) -> None:
    window = DateWindow("trial", date(2025, 3, 1), date(2025, 4, 30))
    with pytest.raises(MethodWindowScoring, match="records only"):
        load_window(tmp_path, "SEIMPPR23", window, METHOD, (), (), GATE)


def test_load_window_builds_records(tmp_path: Path) -> None:
    _flows(tmp_path)
    _unit_files(tmp_path)
    units, _ = relief_records(
        [_hand("T_X-1", "inside", "CCGT")], "SEIMPPR23", {"T_X-1": "L"}, []
    )
    baseline = DateWindow("baseline", date(2025, 11, 6), date(2026, 3, 31))
    window = load_window(tmp_path, "SEIMPPR23", baseline, METHOD, units, [T0], GATE)
    assert window.records[T0]["T_X-1"].pairs == (
        OfferPair(-1, MW(-60)),
        OfferPair(1, MW(60)),
    )
    assert len(window.forecast_rows) == 1


def test_build_records_every_unit_every_start(tmp_path: Path) -> None:
    _unit_files(tmp_path)
    records = build_records(tmp_path, ["T_X-1", "T_Z-1"], [T1, T0], GATE)
    assert list(records) == [T0, T1]
    assert sorted(records[T0]) == ["T_X-1", "T_Z-1"]


# --- Parent companies ----------------------------------------------------------------

PARENT_HEADER = (
    "lead_party,parent,grade,evidence,source,read_on,covers_from,covers_to\n"
)


def _parents(tmp_path: Path, rows: Sequence[str]) -> Path:
    path = tmp_path / "parents.csv"
    path.write_text(PARENT_HEADER + "".join(r + "\n" for r in rows), encoding="utf-8")
    return path


BASELINE = DateWindow("baseline", date(2025, 11, 6), date(2026, 3, 31))


def test_parents_need_an_a_row_for_the_group(tmp_path: Path) -> None:
    path = _parents(
        tmp_path,
        [
            "Gas Co,Group G,A,e,s,2026-12-04,2024-11-06,2027-03-31",
            "Battery Co,Group G,B,e,s,2026-12-04,2024-11-06,2027-03-31",
            "Lone Co,Group L,B,e,s,2026-12-04,2024-11-06,2027-03-31",
            "Unknown Co,Group U,C,e,s,2026-12-04,2024-11-06,2027-03-31",
        ],
    )
    assert read_parents(path, BASELINE) == {
        "Battery Co": "Group G",
        "Gas Co": "Group G",
    }


def test_parents_must_cover_the_window(tmp_path: Path) -> None:
    path = _parents(tmp_path, ["Gas Co,Group G,A,e,s,2026-12-04,2025-12-01,2027-03-31"])
    assert read_parents(path, BASELINE) == {}


@pytest.mark.parametrize(
    ("rows", "match"),
    [
        (["Gas Co,,A,e,s,2026-12-04,2024-11-06,2027-03-31"], "without"),
        (["Gas Co,G,D,e,s,2026-12-04,2024-11-06,2027-03-31"], "grade"),
        (
            [
                "Gas Co,G,A,e,s,2026-12-04,2024-11-06,2027-03-31",
                "Gas Co,G,A,e,s,2026-12-04,2024-11-06,2027-03-31",
            ],
            "twice",
        ),
    ],
)
def test_parents_reject_bad_rows(tmp_path: Path, rows: list[str], match: str) -> None:
    with pytest.raises(WindowError, match=match):
        read_parents(_parents(tmp_path, rows), BASELINE)


def test_unit_parents() -> None:
    leads = {"U2": "Battery Co", "U1": "Gas Co", "U3": "Other"}
    parents = {"Gas Co": "G", "Battery Co": "G"}
    assert unit_parents(leads, parents) == {"U1": "G", "U2": "G"}


def test_committed_parent_table_reads() -> None:
    root = Path(__file__).resolve().parents[1]
    parents = read_parents(
        root / "data" / "reference" / "parent_companies.csv", BASELINE
    )
    assert parents["THURROCK POWER LIMITED"] == parents["THURROCK STORAGE LIMITED"]
    assert parents["Medway Power Ltd"] == parents["SSEPG (Operations) Ltd"]


def test_unit_rows_pick_a_link_unit_out_of_its_batch(tmp_path: Path) -> None:
    rows = [
        {"bmUnit": "I_A-1", "n": 1},
        {"bmUnit": "I_B-1", "n": 2},
        {"bmUnit": "I_A-1", "n": 3},
    ]
    _write(tmp_path, "PN", "_links/FRANCE-x", rows[:2])
    _write(tmp_path, "PN", "_links/FRANCE-x", rows[2:], "2025-02-01.jsonl")
    assert [r["n"] for r in unit_rows(tmp_path, "PN", "I_A-1")] == [1, 3]
    assert [r["n"] for r in unit_rows(tmp_path, "PN", "I_B-1")] == [2]
    assert unit_rows(tmp_path, "PN", "I_C-1") == []
    assert unit_rows(tmp_path, "BOD", "I_A-1") == []
    # A file saved later is read: the split follows the files on disk.
    _write(tmp_path, "PN", "_links/FRANCE-y", [{"bmUnit": "I_C-1", "n": 4}])
    assert [r["n"] for r in unit_rows(tmp_path, "PN", "I_C-1")] == [4]


def test_unit_rows_refuse_a_batch_row_without_a_unit(tmp_path: Path) -> None:
    _write(tmp_path, "PN", "_links/NSL-x", [{"n": 1}])
    with pytest.raises(WindowError, match="without bmUnit"):
        unit_rows(tmp_path, "PN", "I_A-1")


def test_interconnector_records_offer_nothing_and_keep_their_trader() -> None:
    records = interconnector_records(
        {"FRANCE": ("I_IFD-B", "I_IFD-A"), "NEMOLINK": ("I_IND-A",)},
        {"I_IFD-A": "Trader A"},
        {"I_IFD-A": "Parent A"},
    )
    assert [r.bm_unit for r in records] == ["I_IFD-A", "I_IFD-B", "I_IND-A"]
    assert {r.kind for r in records} == {UnitKind.INTERCONNECTOR}
    assert records[0].lead_party == "Trader A"
    assert records[0].parent == "Parent A"
    assert records[1].lead_party == ""
    assert all(r.gas_mw == 0.0 and not r.peaker for r in records)


def test_unit_source_near_finds_every_touching_row() -> None:
    """The index gives the same rows, in the same order, as a full scan."""
    rng = random.Random(20261205)  # noqa: S311 - fixed test data, not security
    base = datetime(2025, 1, 1, tzinfo=UTC)

    def span() -> tuple[datetime, datetime]:
        a = base + timedelta(minutes=rng.randrange(0, 2880))
        return a, a + timedelta(minutes=rng.choice([1, 30, 90, 600, 2000]))

    pn = tuple(
        sorted(
            (Ramp(*span(), MW(1), MW(1)) for _ in range(200)),
            key=lambda r: (r.start, r.end),
        )
    )
    mel = tuple(Segment(Ramp(*span(), MW(2), MW(2)), base, i) for i in range(200))
    actions = tuple(
        Action(i, True, tuple(Ramp(*span(), MW(3), MW(3)) for _ in range(2)))
        for i in range(100)
    )
    source = UnitSource("U", {}, pn, mel, actions, (), {})
    for k in range(0, 2880, 30):
        start = base + timedelta(minutes=k)
        end = start + timedelta(minutes=30)
        near_pn, near_mel, near_actions = source.near(start, end)

        def touches(
            a: datetime, b: datetime, start: datetime = start, end: datetime = end
        ) -> bool:
            return a < end and b > start

        assert [r for r in pn if touches(r.start, r.end)] == [
            r for r in near_pn if touches(r.start, r.end)
        ]
        assert [n for n in mel if touches(n.ramp.start, n.ramp.end)] == [
            n for n in near_mel if touches(n.ramp.start, n.ramp.end)
        ]
        assert [
            a for a in actions if any(touches(r.start, r.end) for r in a.ramps)
        ] == [a for a in near_actions if any(touches(r.start, r.end) for r in a.ramps)]


# --- Units outside their PN records (PLAN v2.1.24) ---------------------------------


def _pn_rows(a: datetime, b: datetime) -> list[dict[str, object]]:
    step = timedelta(minutes=30)
    return [
        {"settlementDate": "x", "settlementPeriod": 0, **_span(t, t + step, 10)}
        for t in (a + step * i for i in range(int((b - a) / step)))
    ]


def test_a_unit_is_absent_outside_its_pn_records(tmp_path: Path) -> None:
    hh = timedelta(minutes=30)
    # PN from T0 for two hours, with one half-hour missing in the middle.
    rows = [r for r in _pn_rows(T0, T0 + 4 * hh) if r["timeFrom"] != _z(T0 + hh)]
    _write(tmp_path, "PN", "T_P-1", rows)
    source = read_unit(tmp_path, "T_P-1")
    assert unit_records(source, T0 - hh, GATE).absent
    assert not unit_records(source, T0, GATE).absent
    # A gap between the first and last record is not absence.
    middle = unit_records(source, T0 + hh, GATE)
    assert not middle.absent
    assert middle.pn == ()
    assert not unit_records(source, T0 + 3 * hh, GATE).absent
    assert unit_records(source, T0 + 4 * hh, GATE).absent


def test_an_acceptance_keeps_a_unit_present_outside_its_pn(tmp_path: Path) -> None:
    hh = timedelta(minutes=30)
    _write(tmp_path, "PN", "T_P-1", _pn_rows(T0, T0 + hh))
    _write(tmp_path, "BOALF", "T_P-1", [_boalf(1, T0 + hh, T0 + 2 * hh, 50, True)])
    records = unit_records(read_unit(tmp_path, "T_P-1"), T0 + hh, GATE)
    assert not records.absent
    assert len(records.actions) == 1


def test_oil_chp_and_thermal_count_as_gas_only_in_the_sensitivity() -> None:
    rows = [
        _hand("E_PGH", "inside", "Oil & AGT", "6"),
        _hand("E_CHP-1", "inside", "CHP (Combined Heat and Power)", "20"),
        _hand("E_THM-1", "inside", "Thermal", "40"),
        _hand("T_WND-1", "inside", "Wind Offshore", "300"),
    ]
    main, _ = relief_records(rows, "SEIMPPR23", {}, bracketed=[])
    assert all(u.gas_mw == 0.0 for u in main)
    sens, _ = relief_records(
        rows, "SEIMPPR23", {}, bracketed=[], unstated_fuel_as_gas=True
    )
    gas = {u.bm_unit: u.gas_mw for u in sens}
    assert gas == {"E_CHP-1": 20.0, "E_PGH": 6.0, "E_THM-1": 40.0, "T_WND-1": 0.0}
    assert {u.kind for u in sens} == {UnitKind.NON_STORAGE}
