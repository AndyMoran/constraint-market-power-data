"""The event audit's counts against its second prediction (PLAN §5.7 steps 8-9).

The second prediction, `predictions/event_audit_confirmatory.yaml`, gives
three scenarios built in stages and a central and 90% subjective interval
for each test's share. Its counts are derived, not written down: the number
of near-limit half-hours is the forecast half-hours times the near-limit
share; events are that times the gas-acceptance share, the gas units per
qualifying half-hour and the passed-over-battery share; unexplained events
are events times the headline or pooled chain. The low-event and
high-event scenarios bound the 90% interval. PLAN §5.7 step 8 records the
results: 194 events (48 to 915), 6 unexplained by the headline rule (0 to
106) and 9 by the pooled rule (0 to 149). This module derives them the same
way, so the comparison reads the frozen file rather than copied numbers
(PIPELINE_RULES §13).

It then sets the audit's counts from `cmpd.event_audit run` beside them,
for the primary runs with Enfield inside and outside, and says whether each
lies below, inside or above its interval. Like the worked examples' §7, it
describes the first evidence of calibration; it tests nothing.

The scenarios differ by when Sheaf (T_SANDB-1, 249 MW) offers. Which
scenario's fleet held is described, not scored: the first day in the window
on which Sheaf's BOD holds an offer pair above zero, and the share of
near-limit half-hours in which it does.

    python -m cmpd.prediction --raw data/raw/confirmatory \
        --audit data/interim/event_audit/confirmatory
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, TextIO

import yaml

from cmpd.definitions import read_definitions
from cmpd.event_audit import near_limit_periods, read_rows, settlement_of
from cmpd.pull import CONFIG

FORMAT_VERSION = 1
PREDICTION = Path("predictions/event_audit_confirmatory.yaml")
SCENARIOS = ("low_event", "central", "high_event")
SHEAF = "T_SANDB-1"
RUNS = ("primary_enfield_inside", "primary_enfield_outside")
TESTS = {
    "E1": "E1_price",
    "E2": "E2_already_committed",
    "E3": "E3_battery_power",
    "E4": "E4_battery_energy",
}


class PredictionError(Exception):
    """The prediction or the audit's summary lacks what the comparison needs."""


def _number(value: object, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise PredictionError(f"{where}: not a number")
    return float(value)


def read_prediction(path: Path) -> Mapping[str, Any]:
    """The `prediction` block of a prediction file."""
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    block = loaded.get("prediction") if isinstance(loaded, dict) else None
    if not isinstance(block, dict):
        raise PredictionError(f"{path}: no prediction block")
    return block


def derive_counts(prediction: Mapping[str, Any]) -> dict[str, dict[str, float]]:
    """Each scenario's near-limit half-hours, events and unexplained counts."""
    hours = _number(
        prediction["facts"]["half_hours_with_forecast_rows"],
        "facts.half_hours_with_forecast_rows",
    )
    counts = {}
    for name in SCENARIOS:
        s = prediction["scenarios"][name]
        stage = {
            k: _number(s[k]["value"], f"scenarios.{name}.{k}")
            for k in (
                "near_limit_share",
                "gas_acceptance_share",
                "gas_units_per_qualifying_period",
                "passed_over_battery_share",
            )
        }
        chain = {
            k: _number(s["headline_chain"][k], f"scenarios.{name}.headline_chain.{k}")
            for k in (
                "E2_ruled_out",
                "cheaper_given_E2",
                "big_enough_given_cheaper",
                "pooled_big_enough_given_cheaper",
            )
        }
        near = hours * stage["near_limit_share"]
        events = (
            near
            * stage["gas_acceptance_share"]
            * stage["gas_units_per_qualifying_period"]
            * stage["passed_over_battery_share"]
        )
        both = chain["E2_ruled_out"] * chain["cheaper_given_E2"]
        counts[name] = {
            "near_limit": near,
            "events_t_p": events,
            "unexplained_headline": events * both * chain["big_enough_given_cheaper"],
            "unexplained_pooled": events
            * both
            * chain["pooled_big_enough_given_cheaper"],
        }
    return counts


@dataclass(frozen=True)
class Row:
    """One figure: the prediction's low, central and high, and what was seen."""

    run: str
    figure: str
    low: float
    central: float
    high: float
    observed: float | None

    @property
    def position(self) -> str:
        """Below, inside or above the interval; unknown if nothing was seen."""
        if self.observed is None:
            return "not_observed"
        if self.observed < self.low:
            return "below"
        if self.observed > self.high:
            return "above"
        return "inside"


def _share(part: object, whole: object) -> float | None:
    if not isinstance(part, int) or not isinstance(whole, int) or whole == 0:
        return None
    return part / whole


def compare(
    prediction: Mapping[str, Any], summaries: Sequence[Mapping[str, Any]]
) -> list[Row]:
    """The prediction's figures beside one or more primary runs' counts."""
    counts = derive_counts(prediction)
    by_run = {str(s["run"]): s for s in summaries}
    rows: list[Row] = []
    for run in RUNS:
        if run not in by_run:
            raise PredictionError(f"audit summary has no run {run}")
        got = by_run[run]
        events = got["events_t_p"]
        for figure in (
            "near_limit",
            "events_t_p",
            "unexplained_headline",
            "unexplained_pooled",
        ):
            low, mid, high = (counts[s][figure] for s in SCENARIOS)
            rows.append(Row(run, figure, low, mid, high, float(got[figure])))
        for short, name in TESTS.items():
            entry = prediction["tests"][name]["ruled_out"]
            results = got["tests_any_battery"][short]
            rows.append(
                Row(
                    run,
                    f"{short}_ruled_out_share",
                    _number(entry["low"], name),
                    _number(entry["central"], name),
                    _number(entry["high"], name),
                    _share(results.get("ruled_out"), events),
                )
            )
        e7 = prediction["tests"]["E7_voltage_inertia"]["share_of_events_on_marked_days"]
        marked = got["E7"]
        rows.append(
            Row(
                run,
                "E7_share_of_events_on_marked_days",
                _number(e7["low"], "E7"),
                _number(e7["central"], "E7"),
                _number(e7["high"], "E7"),
                _share(marked.get("events_on_marked_days"), events)
                if isinstance(marked, dict)
                else None,
            )
        )
        apart = prediction["subsets"]["gas_energy_below_tolerance_reported_apart"]
        rows.append(
            Row(
                run,
                "gas_energy_below_tolerance_per_event",
                _number(apart["low"], "subsets"),
                _number(apart["central"], "subsets"),
                _number(apart["high"], "subsets"),
                _share(
                    got["reported_beside"].get("gas_energy_below_tolerance", 0), events
                ),
            )
        )
    return rows


@dataclass(frozen=True)
class SheafFleet:
    """When Sheaf offered: the fact that tells the prediction's scenarios apart."""

    first_day_offering: date | None
    near_limit_half_hours: int
    near_limit_half_hours_offering: int


def sheaf_fleet(raw: Path, near_limit: Sequence[Any]) -> SheafFleet:
    """Sheaf's first day with a BOD offer pair above zero, and how many
    near-limit half-hours it offered in (PLAN §5.7 step 8's scenarios)."""
    offering: set[tuple[date, int]] = set()
    for row in read_rows(raw / "bmrs" / "BOD" / SHEAF):
        if int(row["pairId"]) > 0 and float(row["levelFrom"]) > 0:
            day = date.fromisoformat(str(row["settlementDate"]))
            offering.add((day, int(row["settlementPeriod"])))
    return SheafFleet(
        first_day_offering=min((d for d, _ in offering), default=None),
        near_limit_half_hours=len(near_limit),
        near_limit_half_hours_offering=sum(
            settlement_of(t) in offering for t in near_limit
        ),
    )


def run_compare(
    repo_root: Path, raw: Path, audit: Path, prediction_path: Path | None = None
) -> dict[str, object]:
    """Write prediction_check.tsv and prediction_check.json beside the audit."""
    prediction = read_prediction(prediction_path or repo_root / PREDICTION)
    if prediction.get("window") != "confirmatory":
        raise PredictionError("the comparison is for the confirmatory prediction")
    summaries = json.loads((audit / "summary.json").read_text(encoding="utf-8"))
    rows = compare(prediction, summaries)
    definitions = read_definitions(repo_root / CONFIG)
    group = definitions.primary.code
    periods = near_limit_periods(
        read_rows(raw / "flows" / group), definitions.min_flow_to_limit_ratio
    )
    sheaf = sheaf_fleet(raw, periods.near_limit)
    with (audit / "prediction_check.tsv").open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(
            ["run", "figure", "low", "central", "high", "observed", "position"]
        )
        for r in rows:
            writer.writerow(
                [
                    r.run,
                    r.figure,
                    f"{r.low:.3f}",
                    f"{r.central:.3f}",
                    f"{r.high:.3f}",
                    "" if r.observed is None else f"{r.observed:.3f}",
                    r.position,
                ]
            )
    result: dict[str, object] = {
        "format_version": FORMAT_VERSION,
        "prediction": PREDICTION.as_posix(),
        "positions": {f"{r.run} {r.figure}": r.position for r in rows},
        "sheaf": {
            "unit": SHEAF,
            "first_day_offering": None
            if sheaf.first_day_offering is None
            else sheaf.first_day_offering.isoformat(),
            "near_limit_half_hours": sheaf.near_limit_half_hours,
            "near_limit_half_hours_offering": sheaf.near_limit_half_hours_offering,
        },
    }
    (audit / "prediction_check.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return result


def main(
    argv: Sequence[str] | None = None,
    repo_root: Path = Path("."),
    out: TextIO = sys.stdout,
) -> int:
    """Compare the audit's counts with the second prediction; print the table."""
    parser = argparse.ArgumentParser(prog="python -m cmpd.prediction")
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    args = parser.parse_args(argv)
    result = run_compare(repo_root, repo_root / args.raw, repo_root / args.audit)
    print(json.dumps(result, indent=2, sort_keys=True), file=out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
