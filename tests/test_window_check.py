"""Tests for the loader's records-only check on the method window (PLAN v2.1.24)."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from cmpd.offered import OfferPair, Ramp
from cmpd.quantities import MW
from cmpd.relief import Action
from cmpd.score import UnitRecords
from cmpd.window_check import (
    HAND_VALUES,
    describe,
    hand_rows,
    main,
    overlapping_acceptances,
    run_check,
)

ROOT = Path(__file__).resolve().parents[1]
T0 = datetime(2025, 1, 17, 11, 0, tzinfo=UTC)
T1 = T0 + timedelta(minutes=30)


def _z(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _span(a: datetime, b: datetime, level: float) -> dict[str, object]:
    return {"timeFrom": _z(a), "timeTo": _z(b), "levelFrom": level, "levelTo": level}


def _write(path: Path, rows: Sequence[Mapping[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows), encoding="utf-8"
    )


def _unit(
    raw: Path, unit: str, pn: float, mel: float, offer: float, accepted: float | None
) -> None:
    period = {"settlementDate": "2025-01-17", "settlementPeriod": 23}
    month = "2025-01-01.jsonl"
    _write(raw / "bmrs" / "PN" / unit / month, [{**period, **_span(T0, T1, pn)}])
    _write(
        raw / "bmrs" / "MELS" / unit / month,
        [
            {
                **_span(T0 - timedelta(hours=1), T1, mel),
                "notificationTime": _z(T0 - timedelta(hours=2)),
                "notificationSequence": 1,
            }
        ],
    )
    _write(
        raw / "bmrs" / "BOD" / unit / month,
        [{**period, **_span(T0, T1, offer), "pairId": 1, "offer": 150.0, "bid": 100.0}],
    )
    if accepted is not None:
        _write(
            raw / "bmrs" / "BOALF" / unit / month,
            [
                {
                    **_span(T0, T1, accepted),
                    "acceptanceNumber": 167242,
                    "soFlag": True,
                    "acceptanceTime": _z(T0 - timedelta(hours=1)),
                    "amendmentFlag": "ORI",
                    "deemedBoFlag": False,
                },
            ],
        )


def _raw(tmp_path: Path) -> Path:
    raw = tmp_path / "raw"
    for group in ("SEIMPPR23", "FLOWSTH"):
        _write(
            raw / "flows" / group / "2025-01-01.jsonl",
            [
                {
                    "Constraint Group": group,
                    "Date_ Time GMT_BST": "2025-01-17T11:00:00",
                    "Flow_MW": 99.0,
                    "Limit_MW": 100.0,
                },
            ],
        )
    # Damhead: PN zero, accepted at 224 MW for the half-hour: 112.0 MWh, as
    # WORKED_EXAMPLES §3.2. Kemsley: PN at MEL, so headroom zero.
    _unit(raw, "T_DAMC-1", pn=0, mel=812, offer=500, accepted=224)
    _unit(raw, "T_KEMB-1", pn=50, mel=50, offer=50, accepted=None)
    # One unit per relief-side link; IFA's is accepted at 100 MW above a zero
    # PN for the half-hour, saved with another unit in its link's batch file.
    links = ("BRITNED", "ELECLINK", "FRANCE", "GREENLINK", "IFA2", "NEMOLINK")
    _write(
        raw / "reference" / "bmunits.jsonl",
        [{"elexonBmUnit": f"I_X{k[:3]}-1", "interconnectorId": k} for k in links],
    )
    batch = "2025-01-01.jsonl"
    period = {"settlementDate": "2025-01-17", "settlementPeriod": 23}
    _write(
        raw / "bmrs" / "PN" / "_links" / "FRANCE-abc" / batch,
        [
            {**period, **_span(T0, T1, 0), "bmUnit": "I_XFRA-1"},
            {**period, **_span(T0, T1, 0), "bmUnit": "I_XOTHER-1"},
        ],
    )
    _write(
        raw / "bmrs" / "BOALF" / "_links" / "FRANCE-abc" / batch,
        [
            {
                **_span(T0, T1, 100),
                "bmUnit": "I_XFRA-1",
                "acceptanceNumber": 9,
                "soFlag": True,
                "acceptanceTime": _z(T0 - timedelta(hours=1)),
                "amendmentFlag": "ORI",
                "deemedBoFlag": False,
            }
        ],
    )
    return raw


def test_run_check_end_to_end(tmp_path: Path) -> None:
    raw = _raw(tmp_path)
    out = tmp_path / "out"
    report = run_check(ROOT, raw, out)
    groups = report["groups"]
    assert isinstance(groups, list)
    primary = groups[0]
    assert primary["group"] == "SEIMPPR23"
    # The one near-limit half-hour plus the other hand-checked half-hours.
    assert primary["near_limit_half_hours"] == len({h.start for h in HAND_VALUES})
    assert primary["boalf_flags"] == {"amendmentFlag=ORI": 1, "deemedBoFlag=False": 1}
    assert groups[1]["near_limit_half_hours"] == 1
    # Units without files are absent everywhere; Damhead and Kemsley are
    # complete in the half-hour their PN covers and absent in the other two.
    assert primary["half_hours_with_every_unit_complete_or_absent"] == 3
    links = primary["interconnectors"]
    assert sorted(links) == ["BRITNED", "ELECLINK", "FRANCE", "NEMOLINK"]
    assert links["FRANCE"]["units_with_acceptances"] == 1
    hand_hours = len({h.start for h in HAND_VALUES})
    # 100 MW for the one near-limit half-hour that the acceptance covers.
    assert links["FRANCE"]["flagged_mwh_in_near_limit_half_hours"] == 50.0
    assert links["BRITNED"]["flagged_mwh_in_near_limit_half_hours"] == 0.0
    assert sum(links["BRITNED"]["unit_half_hours_by_status"].values()) == hand_hours
    assert sorted(groups[1]["interconnectors"]) == [
        "BRITNED",
        "ELECLINK",
        "FRANCE",
        "GREENLINK",
        "IFA2",
        "NEMOLINK",
    ]
    assert report["event_audit_disagreements"] == 0
    with (out / "against_hand_values.tsv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    damhead = next(
        r for r in rows if r["where"] == "§3.2" and r["bm_unit"] == "T_DAMC-1"
    )
    assert damhead["loader"] == "112.000"
    assert damhead["agree"] == "True"
    kemsley = next(r for r in rows if r["bm_unit"] == "T_KEMB-1")
    assert kemsley["loader"] == "0.000"


def test_main_prints_the_summary(tmp_path: Path) -> None:
    raw = _raw(tmp_path)
    out = io.StringIO()
    assert main(["--raw", str(raw), "--out", str(tmp_path / "o")], ROOT, out) == 0
    assert json.loads(out.getvalue())["format_version"] == 1


def _ramp(a: datetime, b: datetime, level: float) -> Ramp:
    return Ramp(a, b, MW(level), MW(level))


def test_describe_reports_a_defect_and_still_counts_relief() -> None:
    action = Action(1, True, (_ramp(T0, T1, 100),))
    records = UnitRecords((), (_ramp(T0, T1, 0),), (), (action,), defect="BOD bad")
    row = describe("U", T0, records)
    assert row.status == "BOD bad"
    assert row.flagged_mwh == pytest.approx(50.0)


def test_describe_reports_missing_mel() -> None:
    records = UnitRecords((OfferPair(1, MW(10)),), (_ramp(T0, T1, 0),), ())
    row = describe("U", T0, records)
    assert row.status.startswith("MEL")
    assert row.headroom_mwh is None


def test_describe_reports_missing_pn_for_an_acceptance() -> None:
    action = Action(1, True, (_ramp(T0, T1, 100),))
    records = UnitRecords((), (), (_ramp(T0, T1, 100),), (action,))
    row = describe("U", T0, records)
    assert row.status.startswith("PN")
    assert row.flagged_mwh is None


def test_overlapping_acceptances() -> None:
    clean = Action(1, True, (_ramp(T0, T1, 1), _ramp(T1, T1 + timedelta(minutes=5), 1)))
    tangled = Action(
        2, True, (_ramp(T0, T1, 1), _ramp(T0 + timedelta(minutes=5), T1, 2))
    )
    assert overlapping_acceptances([clean, tangled]) == 1


def test_hand_rows_without_records_do_not_agree() -> None:
    rows = hand_rows([])
    assert len(rows) == len(HAND_VALUES)
    assert not any(r["agree"] for r in rows)
