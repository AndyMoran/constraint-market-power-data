"""The single gate through which this repository reads source data.

PIPELINE_RULES §16 and CODING §5.9: before the freeze, code can read only
field names, distinct codes, row counts and time ranges. A request that would
return a value column raises ValueReadBeforeFreeze. The guard lifts only when
config/preregistration.yaml says the plan is frozen *and* the freeze tag named
there exists in the repository. Frozen or not, the confirmatory window's days
are refused until the day after its last day (PLAN §8, item 6).

One exception, PLAN §5.7: value rows may be read before the freeze inside the
method-development window named in the config, once it is enabled. The window
must not overlap any of the plan's windows; if it does, reading the config
fails, so no request can be made at all.

CODING §5.10: every query to NESO's CKAN API is built here, from a small set
of patterns. The distinct-code and time-range patterns ran against NESO's API
on 28 November 2026, and the dataset-file listing (CKAN's package_show) on
30 November. Four are not yet recorded as run against it: the daily-count
query, the half-hour count query, the reference-row query and the dated
value-row query. Each is recorded in DATA_SOURCES.md at its first live use,
and any new pattern is added here and tested first.

Registered capacity in a register (the TEC register's MW fields) is reference
data, not a value column, and may be read before the freeze (PLAN §8, Gate 0's
share of registered MW). Its fields carry the REFERENCE role.

Elexon's BMRS (Insights API) is read here too, under the same guard (PLAN §5.7,
§12). Endpoints and field names are from Elexon's API specification, read on
2 December 2026. Three request kinds exist: market-wide record counts per
settlement period (`/data-status/...`), the BM unit reference list, rows of
a unit-level dataset, and acceptance prices for one settlement period. The
last two return values, so they are guarded. No
BMRS pattern is yet recorded as run against the live API; each is recorded in
DATA_SOURCES.md at its first live use.
"""

from __future__ import annotations

import http.client
import json
import logging
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from zoneinfo import ZoneInfo

import yaml

LOGGER = logging.getLogger(__name__)

NESO_BASE_URL = "https://api.neso.energy/api/3/action"
BMRS_BASE_URL = "https://data.elexon.co.uk/bmrs/api/v1"
MAX_ATTEMPTS = 4
RETRY_WAITS_S = (2.0, 4.0, 8.0)
TIMEOUT_S = 60.0
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})

_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_TAG = re.compile(r"^v[0-9][A-Za-z0-9.\-]*$")
_PACKAGE = re.compile(r"^[a-z0-9][a-z0-9_\-]{1,99}$")
_FILE_KEYS = ("created", "id", "last_modified", "name")
# Elexon BM unit IDs: letters, digits, underscore and hyphen (T_EECL-1, 2__ABC).
UK_ZONE = ZoneInfo("Europe/London")
MIDNIGHT = datetime.min.time()
_BM_UNIT = re.compile(r"^[A-Z0-9][A-Z0-9_\-]{0,19}$")
# Datasets with a /data-status endpoint in the specification of 2 Dec 2026
# that this project needs (PLAN §12: BOD coverage for the method window).
BMRS_STATUS_DATASETS = frozenset({"BOALF", "BOD", "PN"})
BMRS_STATUS_KEYS = frozenset({"dataPointCount", "settlementDate", "settlementPeriod"})


class AccessError(Exception):
    """A request that the access module refuses to build or send."""


class ValueReadBeforeFreeze(AccessError):
    """A request would return a value column before the freeze."""


class UnknownField(AccessError):
    """A field is not declared in the resource's schema."""


class FetchFailed(AccessError):
    """An HTTP request failed after every permitted attempt."""


class FieldRole(Enum):
    """What a field holds, which decides when it may be read."""

    CODE = "code"
    TIME = "time"
    VALUE = "value"
    # Registered capacity from a register, not a measured or offered quantity:
    # readable before the freeze (PLAN §8, Gate 0's share of registered MW).
    REFERENCE = "reference"


@dataclass(frozen=True)
class ResourceSchema:
    """A CKAN resource and the role of every field it holds.

    A field missing from `fields` is unknown, and every request naming it is
    refused: the guard fails closed.
    """

    name: str
    resource_id: str
    fields: Mapping[str, FieldRole]

    def __post_init__(self) -> None:
        if not _UUID.match(self.resource_id):
            raise AccessError(f"{self.name}: not a resource id: {self.resource_id!r}")
        object.__setattr__(self, "fields", MappingProxyType(dict(self.fields)))

    def role(self, field: str) -> FieldRole:
        """Return a declared field's role, or raise UnknownField."""
        if field not in self.fields:
            raise UnknownField(f"{self.name}: field {field!r} is not declared")
        return self.fields[field]


# NESO, Day Ahead Constraint Flows and Limits. Field names as returned by the
# API on 28 November 2026 (PLAN §5.1). `_id` is CKAN's row number.
CONSTRAINT_FLOWS = ResourceSchema(
    name="day_ahead_constraint_flows_and_limits",
    resource_id="38a18ec1-9e40-465d-93fb-301e80fd1352",
    fields={
        "_id": FieldRole.CODE,
        "Constraint Group": FieldRole.CODE,
        "Date_ Time GMT_BST": FieldRole.TIME,
        "Limit_MW": FieldRole.VALUE,
        "Flow_MW": FieldRole.VALUE,
    },
)


# NESO, Skips Behind Constraints, constraint-level file. Field names as
# returned on 30 November 2026; monthly, one row per constraint and month.
SKIPS_BEHIND_CONSTRAINTS = ResourceSchema(
    name="skips_behind_constraints_constraint_level",
    resource_id="a88adc4c-d3a6-440d-946b-4e5a3e7ea1c5",
    fields={
        "_id": FieldRole.CODE,
        "constraint": FieldRole.CODE,
        "month": FieldRole.TIME,
        "in_merit_volume_mwh": FieldRole.VALUE,
        "skipped_volume_mwh": FieldRole.VALUE,
        "skip_rate": FieldRole.VALUE,
    },
)


# NESO, TEC Register. Field names as returned on 30 November 2026. One row
# per project and stage; MW fields are registered (contracted) capacity, so
# REFERENCE (PLAN §8, Gate 0 unit assignment).
TEC_REGISTER = ResourceSchema(
    name="tec_register",
    resource_id="17becbab-e3e8-473f-b303-3806f43a6a10",
    fields={
        "_id": FieldRole.CODE,
        "Project Name": FieldRole.CODE,
        "Customer Name": FieldRole.CODE,
        "Connection Site": FieldRole.CODE,
        "Stage": FieldRole.CODE,
        "MW Connected": FieldRole.REFERENCE,
        "MW Increase / Decrease": FieldRole.REFERENCE,
        "Cumulative Total Capacity (MW)": FieldRole.REFERENCE,
        "MW Effective From": FieldRole.TIME,
        "Project Status": FieldRole.CODE,
        "Agreement Type": FieldRole.CODE,
        "HOST TO": FieldRole.CODE,
        "Plant Type": FieldRole.CODE,
        "Project ID": FieldRole.CODE,
        "Project Number": FieldRole.CODE,
        "Gate": FieldRole.CODE,
    },
)


def _breakdown(name: str, resource_id: str) -> ResourceSchema:
    return ResourceSchema(
        name=name,
        resource_id=resource_id,
        fields={
            "_id": FieldRole.CODE,
            "Date": FieldRole.TIME,
            "Reducing largest loss cost": FieldRole.VALUE,
            "Increasing system inertia cost": FieldRole.VALUE,
            "Voltage constraints cost": FieldRole.VALUE,
            "Thermal constraints cost": FieldRole.VALUE,
            "Reducing largest loss volume": FieldRole.VALUE,
            "Increasing system inertia volume": FieldRole.VALUE,
            "Voltage constraints volume": FieldRole.VALUE,
            "Thermal constraints volume": FieldRole.VALUE,
        },
    )


# NESO, Constraint Breakdown Costs and Volume, one file per financial year.
# One row per day, GB-wide: no constraint or unit (PLAN §5.7, E7; matrix row
# 1d). The 2024-25 file's field names as returned on 3 December 2026, and the
# 2026-27 file's resource ID and field names as returned on 14 December 2026,
# both without values. NESO updates the file weekly.
CONSTRAINT_BREAKDOWN_2024_25 = _breakdown(
    "constraint_breakdown_2024_2025", "748557ef-2bb3-41c0-8181-5f1a148c1ff4"
)
CONSTRAINT_BREAKDOWN_2026_27 = _breakdown(
    "constraint_breakdown_2026_2027", "4136a8e2-07c5-4784-8096-28999447a16e"
)


def _thermal_costs(name: str, resource_id: str) -> ResourceSchema:
    return ResourceSchema(
        name=name,
        resource_id=resource_id,
        fields={
            "_id": FieldRole.CODE,
            "Settlement Date": FieldRole.TIME,
            "Constraint Group": FieldRole.CODE,
            "Daily Cost GBP": FieldRole.VALUE,
        },
    )


# NESO, Thermal Constraint Costs, one file per financial year (April to
# March). Resource IDs and field names as returned on 6 December 2026, without
# values. One row per day and constraint group (PLAN §5.1, daily cross-check).
THERMAL_COSTS_2025_26 = _thermal_costs(
    "thermal_constraint_costs_2025_2026", "407f3e9d-5c38-4a64-98f5-923dc4d64fb2"
)
THERMAL_COSTS_2026_27 = _thermal_costs(
    "thermal_constraint_costs_2026_2027", "c730b788-4328-43dc-9f84-27fd3adeda59"
)


@dataclass(frozen=True)
class FreezeState:
    """Whether the plan is frozen: config flag, tag name, tag present."""

    config_frozen: bool
    tag: str
    tag_exists: bool

    @property
    def is_frozen(self) -> bool:
        """True only when the config says frozen and the tag exists."""
        return self.config_frozen and self.tag_exists


@dataclass(frozen=True)
class DateWindow:
    """A named run of whole days, first and last inclusive, in UK local dates."""

    name: str
    first: date
    last: date

    def __post_init__(self) -> None:
        if self.last < self.first:
            raise AccessError(f"window {self.name}: ends before it starts")

    def overlaps(self, other: DateWindow) -> bool:
        """True if the two windows share at least one day."""
        return self.first <= other.last and other.first <= self.last

    def contains(self, first: date, last: date) -> bool:
        """True if every day from first to last lies inside this window."""
        return self.first <= first and last <= self.last


@dataclass(frozen=True)
class AccessPolicy:
    """What may be read: the freeze state, any open method window, and any
    plan window still running.

    `running` is the confirmatory window while it has not yet closed (PLAN §8,
    item 7). Its days stay refused even after the freeze, until the day after
    its last day, so that the one scoring run is also the first look.
    """

    freeze: FreezeState
    method_window: DateWindow | None
    running: DateWindow | None = None

    def allows_values(self, first: date, last: date) -> bool:
        """True if value rows for these days may be read now."""
        return self.refusal(first, last) is None

    def refusal(self, first: date, last: date) -> str | None:
        """Why value rows for these days may not be read now; None if they may."""
        running = self.running
        if running is not None and running.overlaps(DateWindow("request", first, last)):
            return (
                f"the {running.name} window runs until {running.last}; its days "
                f"are refused until {running.last + timedelta(days=1)}, frozen or not"
            )
        if self.freeze.is_frozen:
            return None
        window = self.method_window
        if window is not None and window.contains(first, last):
            return None
        freeze = self.freeze
        return (
            f"requested before the freeze (config frozen={freeze.config_frozen}, "
            f"tag {freeze.tag!r} exists={freeze.tag_exists}) and outside any "
            "enabled method window"
        )


def uk_today() -> date:
    """Today's date in UK local time, the time zone of the plan's windows."""
    return datetime.now(ZoneInfo("Europe/London")).date()


GitRunner = Callable[[list[str], Path], str]

# The plan window scored once, after it closes (PLAN §6, §8 item 7).
CONFIRMATORY = "confirmatory"


def run_git(args: list[str], repo_root: Path) -> str:
    """Run a git command in repo_root and return its standard output."""
    git = shutil.which("git")
    if git is None:
        raise AccessError("git is not on PATH; cannot check the freeze tag")
    completed = subprocess.run(  # noqa: S603  fixed argv from this module, no shell
        [git, *args],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout


def read_freeze_state(
    config_path: Path, repo_root: Path, git: GitRunner = run_git
) -> FreezeState:
    """Read the freeze flag and tag from the config, and check the tag exists.

    PLAN §8, item 6. The config's `freeze` block must hold `frozen` (a
    boolean) and `tag` (the freeze tag's name).
    """
    loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict) or not isinstance(loaded.get("freeze"), dict):
        raise AccessError(f"{config_path}: no 'freeze' block")
    block = loaded["freeze"]
    frozen = block.get("frozen")
    tag = block.get("tag")
    if not isinstance(frozen, bool):
        raise AccessError(f"{config_path}: freeze.frozen must be true or false")
    if not isinstance(tag, str) or not _TAG.match(tag):
        raise AccessError(f"{config_path}: freeze.tag is not a tag name: {tag!r}")
    listed = git(["tag", "--list", tag], repo_root).split()
    return FreezeState(config_frozen=frozen, tag=tag, tag_exists=tag in listed)


def _parse_window(name: str, raw: object, source: Path) -> DateWindow:
    if not isinstance(raw, dict):
        raise AccessError(f"{source}: window {name} is not a mapping")
    first, last = raw.get("first"), raw.get("last")
    if not isinstance(first, date) or not isinstance(last, date):
        raise AccessError(f"{source}: window {name} needs first and last dates")
    return DateWindow(name=name, first=first, last=last)


def read_policy(
    config_path: Path,
    repo_root: Path,
    git: GitRunner = run_git,
    today: date | None = None,
) -> AccessPolicy:
    """Read the freeze state, the plan's windows and the method window.

    PLAN §5.7, §6 and §8. Raises AccessError if the method window overlaps any
    plan window, enabled or not, so a bad config stops every read, and if the
    plan has no confirmatory window. While today (UK local, from the clock
    unless given) is on or before the confirmatory window's last day, that
    window's days are refused, frozen or not.
    """
    freeze = read_freeze_state(config_path, repo_root, git)
    loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    plan_raw = loaded.get("plan_windows")
    if not isinstance(plan_raw, dict) or not plan_raw:
        raise AccessError(f"{config_path}: no 'plan_windows' block")
    plan = [_parse_window(str(k), v, config_path) for k, v in sorted(plan_raw.items())]
    method_raw = loaded.get("method_development")
    if not isinstance(method_raw, dict):
        raise AccessError(f"{config_path}: no 'method_development' block")
    enabled = method_raw.get("enabled")
    if not isinstance(enabled, bool):
        raise AccessError(
            f"{config_path}: method_development.enabled must be true or false"
        )
    method = _parse_window("method_development", method_raw, config_path)
    for window in plan:
        if method.overlaps(window):
            raise AccessError(
                f"{config_path}: method window {method.first} to {method.last} "
                f"overlaps plan window {window.name} {window.first} to {window.last}"
            )
    confirmatory = next((w for w in plan if w.name == CONFIRMATORY), None)
    if confirmatory is None:
        raise AccessError(f"{config_path}: plan_windows has no {CONFIRMATORY!r} window")
    on = uk_today() if today is None else today
    return AccessPolicy(
        freeze=freeze,
        method_window=method if enabled else None,
        running=confirmatory if on <= confirmatory.last else None,
    )


@dataclass(frozen=True)
class FieldNames:
    """The resource's field names and types; no rows."""

    schema: ResourceSchema


@dataclass(frozen=True)
class DistinctCodes:
    """The distinct values of one code field."""

    schema: ResourceSchema
    field: str


@dataclass(frozen=True)
class TimeRangeByCode:
    """For each value of a code field: first and last time, and row count."""

    schema: ResourceSchema
    code_field: str
    time_field: str


@dataclass(frozen=True)
class ValueRows:
    """Rows of named fields for one code value over whole UK local days.

    Allowed after the freeze, or before it inside an enabled method window.
    """

    schema: ResourceSchema
    fields: tuple[str, ...]
    code_field: str
    code: str
    time_field: str
    first: date
    last: date


@dataclass(frozen=True)
class DayValueRows:
    """Rows of named fields over whole UK local days, from a resource with no code.

    For GB-wide daily files such as the Constraint Breakdown. Allowed as
    ValueRows are: after the freeze, or before it inside an enabled method
    window.
    """

    schema: ResourceSchema
    fields: tuple[str, ...]
    time_field: str
    first: date
    last: date


@dataclass(frozen=True)
class DailyCounts:
    """Rows per UK local day for one code value, over whole days. Counts only."""

    schema: ResourceSchema
    code_field: str
    code: str
    time_field: str
    first: date
    last: date


@dataclass(frozen=True)
class HalfHourCounts:
    """Rows per timestamp for one code value, over whole UK local days.

    PLAN §8, Gate 0 forecast coverage. Counts only: each distinct time and how
    many rows carry it.
    """

    schema: ResourceSchema
    code_field: str
    code: str
    time_field: str
    first: date
    last: date


@dataclass(frozen=True)
class ReferenceRows:
    """Every row of named code, time and reference fields. Never a value field.

    PLAN §8, Gate 0: registers such as the TEC register, read whole before the
    freeze. A VALUE field is refused whatever the freeze state; value rows go
    through ValueRows.
    """

    schema: ResourceSchema
    fields: tuple[str, ...]


@dataclass(frozen=True)
class DatasetFiles:
    """The files (resources) a CKAN dataset holds: names and dates, no contents."""

    package_id: str


@dataclass(frozen=True)
class BmrsSchema:
    """A BMRS unit-level dataset, read through its `/stream` endpoint.

    Every field it may return is declared with its role. A reply carrying an
    undeclared field is rejected unread: the guard fails closed.
    """

    name: str
    fields: Mapping[str, FieldRole]
    # MDO and MDB take a UTC timestamp range, not settlement dates and periods
    # (Elexon's specification, /datasets/MDO/stream).
    timestamp_range: bool = False

    def __post_init__(self) -> None:
        if not re.match(r"^[A-Z]{2,8}$", self.name):
            raise AccessError(f"not a BMRS dataset name: {self.name!r}")
        object.__setattr__(self, "fields", MappingProxyType(dict(self.fields)))


_BMRS_ROW_KEYS = {
    "dataset": FieldRole.CODE,
    "settlementDate": FieldRole.TIME,
    "settlementPeriod": FieldRole.TIME,
    "nationalGridBmUnit": FieldRole.CODE,
    "bmUnit": FieldRole.CODE,
}
_BMRS_SPAN = {
    "timeFrom": FieldRole.TIME,
    "timeTo": FieldRole.TIME,
    "levelFrom": FieldRole.VALUE,
    "levelTo": FieldRole.VALUE,
}

# Field names from Elexon's API specification, read 2 December 2026.
BMRS_BOD = BmrsSchema(
    "BOD",
    {
        **_BMRS_ROW_KEYS,
        **_BMRS_SPAN,
        "pairId": FieldRole.CODE,
        "offer": FieldRole.VALUE,
        "bid": FieldRole.VALUE,
    },
)
BMRS_BOALF = BmrsSchema(
    "BOALF",
    {
        **{k: v for k, v in _BMRS_ROW_KEYS.items() if k != "settlementPeriod"},
        **_BMRS_SPAN,
        "settlementPeriodFrom": FieldRole.TIME,
        "settlementPeriodTo": FieldRole.TIME,
        "acceptanceNumber": FieldRole.CODE,
        "acceptanceTime": FieldRole.TIME,
        "deemedBoFlag": FieldRole.CODE,
        "soFlag": FieldRole.CODE,
        "amendmentFlag": FieldRole.CODE,
        "storFlag": FieldRole.CODE,
        "rrFlag": FieldRole.CODE,
    },
)
BMRS_PN = BmrsSchema("PN", {**_BMRS_ROW_KEYS, **_BMRS_SPAN})
BMRS_MELS = BmrsSchema(
    "MELS",
    {
        **_BMRS_ROW_KEYS,
        **_BMRS_SPAN,
        "notificationTime": FieldRole.TIME,
        "notificationSequence": FieldRole.CODE,
    },
)
BMRS_MNZT = BmrsSchema(
    "MNZT", {**_BMRS_ROW_KEYS, "time": FieldRole.TIME, "periodMin": FieldRole.VALUE}
)
BMRS_NDZ = BmrsSchema(
    "NDZ", {**_BMRS_ROW_KEYS, "time": FieldRole.TIME, "notice": FieldRole.VALUE}
)
# MDO and MDB (PLAN §5.3, §5.6): declared delivery energy, published from 25
# June 2026. Fields as `dispatch-realisation` saw them in BMRS's replies
# (outputs/pull/probe_mdo.json, 23 November 2026): the row keys, including
# settlementDate and settlementPeriod, then timeFrom, timeTo, levelFrom,
# levelTo, publishTime and serialNumber. The loader reads the time span, not
# the settlement period.
_BMRS_DECLARATION = {
    **_BMRS_ROW_KEYS,
    **_BMRS_SPAN,
    "publishTime": FieldRole.TIME,
    "serialNumber": FieldRole.CODE,
}
BMRS_MDO = BmrsSchema("MDO", _BMRS_DECLARATION, timestamp_range=True)
BMRS_MDB = BmrsSchema("MDB", _BMRS_DECLARATION, timestamp_range=True)

# BMRS BM unit reference list. Capacities are registered, so REFERENCE.
BMRS_UNIT_FIELDS: Mapping[str, FieldRole] = MappingProxyType(
    {
        "nationalGridBmUnit": FieldRole.CODE,
        "elexonBmUnit": FieldRole.CODE,
        "eic": FieldRole.CODE,
        "fuelType": FieldRole.CODE,
        "leadPartyName": FieldRole.CODE,
        "bmUnitType": FieldRole.CODE,
        "fpnFlag": FieldRole.CODE,
        "bmUnitName": FieldRole.CODE,
        "leadPartyId": FieldRole.CODE,
        "demandCapacity": FieldRole.REFERENCE,
        "generationCapacity": FieldRole.REFERENCE,
        "productionOrConsumptionFlag": FieldRole.CODE,
        "transmissionLossFactor": FieldRole.REFERENCE,
        "workingDayCreditAssessmentImportCapability": FieldRole.REFERENCE,
        "nonWorkingDayCreditAssessmentImportCapability": FieldRole.REFERENCE,
        "workingDayCreditAssessmentExportCapability": FieldRole.REFERENCE,
        "nonWorkingDayCreditAssessmentExportCapability": FieldRole.REFERENCE,
        "creditQualifyingStatus": FieldRole.CODE,
        "demandInProductionFlag": FieldRole.CODE,
        "gspGroupId": FieldRole.CODE,
        "gspGroupName": FieldRole.CODE,
        "interconnectorId": FieldRole.CODE,
    }
)


@dataclass(frozen=True)
class BmrsDataStatus:
    """Market-wide record counts per settlement period for one BMRS dataset.

    PLAN §12: BMRS counts records without values only market-wide. Counts
    only, so allowed before the freeze for any dates.
    """

    dataset: str
    first: date
    last: date


@dataclass(frozen=True)
class BmrsUnits:
    """Elexon's current list of BM units: IDs, lead parties, fuel, capacity."""


# Elexon's acceptance-price endpoint: each acceptance's pair and price for one
# settlement period, market-wide (specification read 2 December 2026).
ACCEPTANCE_PRICE_FIELDS: Mapping[str, FieldRole] = MappingProxyType(
    {
        "settlementDate": FieldRole.TIME,
        "settlementPeriod": FieldRole.TIME,
        "bmUnit": FieldRole.CODE,
        "nationalGridBmUnit": FieldRole.CODE,
        "acceptanceNumber": FieldRole.CODE,
        "acceptanceTime": FieldRole.TIME,
        "bidPrice": FieldRole.VALUE,
        "offerPrice": FieldRole.VALUE,
        "bidOfferPairId": FieldRole.CODE,
    }
)


@dataclass(frozen=True)
class AcceptancePrices:
    """Every acceptance's pair and prices in one settlement period.

    Returns values. Allowed after the freeze, or before it inside an enabled
    method window (PLAN §5.7, test E1).
    """

    settlement_date: date
    settlement_period: int


@dataclass(frozen=True)
class BmrsRows:
    """Every row of one BMRS dataset for named BM units over settlement dates.

    Returns values. Allowed after the freeze, or before it inside an enabled
    method window. Settlement dates are UK local dates, as the windows are.
    """

    schema: BmrsSchema
    bm_units: tuple[str, ...]
    first: date
    last: date


def _bmrs_url(path: str, params: list[tuple[str, str]]) -> str:
    return f"{BMRS_BASE_URL}{path}?" + urllib.parse.urlencode(params)


def _bmrs_span_params(request: BmrsRows) -> list[tuple[str, str]]:
    """The date parameters of a /stream request for whole UK local days."""
    if request.schema.timestamp_range:
        # UK local midnights in UTC, so the range covers the same days as the
        # settlement-date requests, clock changes included.
        start = datetime.combine(request.first, MIDNIGHT, tzinfo=UK_ZONE)
        stop = datetime.combine(
            request.last + timedelta(days=1), MIDNIGHT, tzinfo=UK_ZONE
        )
        return [
            ("from", start.astimezone(UTC).strftime("%Y-%m-%dT%H:%MZ")),
            ("to", stop.astimezone(UTC).strftime("%Y-%m-%dT%H:%MZ")),
        ]
    # With settlement periods given, from and to are read as settlement dates
    # (Elexon's specification, /datasets/BOD), so periods 1-50 cover whole days.
    return [
        ("from", request.first.isoformat()),
        ("to", request.last.isoformat()),
        ("settlementPeriodFrom", "1"),
        ("settlementPeriodTo", "50"),
    ]


def _prepare_bmrs(
    request: BmrsDataStatus | BmrsUnits | BmrsRows | AcceptancePrices,
    policy: AccessPolicy,
) -> PreparedRequest:
    """Build a BMRS request; refuse value rows outside what the policy allows."""
    if isinstance(request, AcceptancePrices):
        day, period = request.settlement_date, request.settlement_period
        if not 1 <= period <= 50:
            raise AccessError(f"bmrs: settlement period {period} not in 1-50")
        reason = policy.refusal(day, day)
        if reason is not None:
            raise ValueReadBeforeFreeze(f"bmrs: acceptance prices for {day}: {reason}")
        url = _bmrs_url(
            f"/balancing/settlement/acceptances/all/{day.isoformat()}/{period}",
            [("format", "json")],
        )
        return PreparedRequest(
            url,
            frozenset(ACCEPTANCE_PRICE_FIELDS),
            f"bmrs: acceptance prices {day} period {period}",
            kind="bmrs",
        )
    if isinstance(request, BmrsUnits):
        url = _bmrs_url("/reference/bmunits/all", [("format", "json")])
        return PreparedRequest(
            url, frozenset(BMRS_UNIT_FIELDS), "bmrs: BM units", kind="bmrs"
        )
    if request.last < request.first:
        raise AccessError(f"bmrs: last day {request.last} before {request.first}")
    if isinstance(request, BmrsDataStatus):
        if request.dataset not in BMRS_STATUS_DATASETS:
            raise AccessError(f"bmrs: no status endpoint for {request.dataset!r}")
        url = _bmrs_url(
            f"/data-status/{request.dataset}",
            [
                ("settlementDateFrom", request.first.isoformat()),
                ("settlementDateTo", request.last.isoformat()),
                ("format", "json"),
            ],
        )
        return PreparedRequest(
            url,
            BMRS_STATUS_KEYS,
            f"bmrs: {request.dataset} record counts {request.first} to {request.last}",
            kind="bmrs",
        )
    units = request.bm_units
    if not units:
        raise AccessError(f"bmrs: {request.schema.name} requested for no BM units")
    if list(units) != sorted(set(units)):
        raise AccessError("bmrs: BM units must be sorted and distinct")
    for unit in units:
        if not _BM_UNIT.match(unit):
            raise AccessError(f"bmrs: not a BM unit ID: {unit!r}")
    reason = policy.refusal(request.first, request.last)
    if reason is not None:
        raise ValueReadBeforeFreeze(
            f"bmrs: {request.schema.name} rows for {request.first} to "
            f"{request.last}: {reason}"
        )
    params = [*_bmrs_span_params(request), *(("bmUnit", unit) for unit in units)]
    return PreparedRequest(
        _bmrs_url(f"/datasets/{request.schema.name}/stream", params),
        frozenset(request.schema.fields),
        f"bmrs: {request.schema.name} for {len(units)} units, "
        f"{request.first} to {request.last}",
        kind="bmrs",
    )


Request = (
    FieldNames
    | DistinctCodes
    | TimeRangeByCode
    | DailyCounts
    | HalfHourCounts
    | ReferenceRows
    | ValueRows
    | DayValueRows
    | DatasetFiles
    | BmrsDataStatus
    | BmrsUnits
    | BmrsRows
    | AcceptancePrices
)


@dataclass(frozen=True)
class PreparedRequest:
    """A checked request: the URL to fetch and the fields it may return."""

    url: str
    expected_fields: frozenset[str]
    scope: str
    kind: str = "datastore"


def _quote_identifier(name: str) -> str:
    if '"' in name:
        raise AccessError(f"field name contains a double quote: {name!r}")
    return f'"{name}"'


def _quote_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _require_role(schema: ResourceSchema, field: str, role: FieldRole) -> None:
    actual = schema.role(field)
    if actual is not role:
        raise AccessError(
            f"{schema.name}: {field!r} is a {actual.value} field, not {role.value}"
        )


def _start_of(day: date) -> str:
    return f"{day.isoformat()} 00:00:00"


def _sql_url(sql: str) -> str:
    return f"{NESO_BASE_URL}/datastore_search_sql?" + urllib.parse.urlencode(
        {"sql": sql}
    )


def prepare(request: Request, policy: AccessPolicy) -> PreparedRequest:
    """Check a request against the schema and the freeze, and build its URL.

    CODING §5.9 and §5.10. Raises ValueReadBeforeFreeze for a value read
    before the freeze outside an enabled method window, and UnknownField for
    any field not in the schema.
    """
    if isinstance(request, BmrsDataStatus | BmrsUnits | BmrsRows | AcceptancePrices):
        return _prepare_bmrs(request, policy)
    if isinstance(request, DatasetFiles):
        if not _PACKAGE.match(request.package_id):
            raise AccessError(f"not a dataset id: {request.package_id!r}")
        url = f"{NESO_BASE_URL}/package_show?" + urllib.parse.urlencode(
            {"id": request.package_id}
        )
        return PreparedRequest(
            url, frozenset(_FILE_KEYS), f"{request.package_id}: files", kind="files"
        )
    schema = request.schema
    table = _quote_identifier(schema.resource_id)
    if isinstance(request, FieldNames):
        url = f"{NESO_BASE_URL}/datastore_search?" + urllib.parse.urlencode(
            {"resource_id": schema.resource_id, "limit": 0}
        )
        return PreparedRequest(url, frozenset(), f"{schema.name}: field names")
    if isinstance(request, DistinctCodes):
        _require_role(schema, request.field, FieldRole.CODE)
        column = _quote_identifier(request.field)
        sql = f"SELECT DISTINCT {column} FROM {table}"  # noqa: S608  names checked against schema, quoted
        return PreparedRequest(
            _sql_url(sql),
            frozenset({request.field}),
            f"{schema.name}: distinct {request.field}",
        )
    if isinstance(request, TimeRangeByCode):
        _require_role(schema, request.code_field, FieldRole.CODE)
        _require_role(schema, request.time_field, FieldRole.TIME)
        code = _quote_identifier(request.code_field)
        when = _quote_identifier(request.time_field)
        sql = " ".join(
            [
                f"SELECT {code},",
                f"MIN({when}) AS first_time,",
                f"MAX({when}) AS last_time,",
                "COUNT(*) AS n_rows",
                f"FROM {table}",
                f"GROUP BY {code}",
            ]
        )
        return PreparedRequest(
            _sql_url(sql),
            frozenset({request.code_field, "first_time", "last_time", "n_rows"}),
            f"{schema.name}: time range by {request.code_field}",
        )
    if isinstance(request, DailyCounts):
        _require_role(schema, request.code_field, FieldRole.CODE)
        _require_role(schema, request.time_field, FieldRole.TIME)
        if request.last < request.first:
            raise AccessError(f"{schema.name}: last day before first day")
        code_column = _quote_identifier(request.code_field)
        when = _quote_identifier(request.time_field)
        day_after = request.last + timedelta(days=1)
        sql = " ".join(
            [
                f"SELECT date_trunc('day', {when}) AS day,",
                "COUNT(*) AS n_rows",
                f"FROM {table}",
                f"WHERE {code_column} = {_quote_literal(request.code)}",
                f"AND {when} >= {_quote_literal(_start_of(request.first))}",
                f"AND {when} < {_quote_literal(_start_of(day_after))}",
                "GROUP BY day",
            ]
        )
        return PreparedRequest(
            _sql_url(sql),
            frozenset({"day", "n_rows"}),
            f"{schema.name}: rows per day for {request.code}",
        )
    if isinstance(request, HalfHourCounts):
        _require_role(schema, request.code_field, FieldRole.CODE)
        _require_role(schema, request.time_field, FieldRole.TIME)
        if request.last < request.first:
            raise AccessError(f"{schema.name}: last day before first day")
        code_column = _quote_identifier(request.code_field)
        when = _quote_identifier(request.time_field)
        day_after = request.last + timedelta(days=1)
        sql = " ".join(
            [
                f"SELECT {when} AS slot,",
                "COUNT(*) AS n_rows",
                f"FROM {table}",
                f"WHERE {code_column} = {_quote_literal(request.code)}",
                f"AND {when} >= {_quote_literal(_start_of(request.first))}",
                f"AND {when} < {_quote_literal(_start_of(day_after))}",
                f"GROUP BY {when}",
            ]
        )
        return PreparedRequest(
            _sql_url(sql),
            frozenset({"slot", "n_rows"}),
            f"{schema.name}: rows per half-hour for {request.code}",
        )
    if isinstance(request, ReferenceRows):
        if not request.fields:
            raise AccessError(f"{schema.name}: no fields requested")
        for field in request.fields:
            if schema.role(field) is FieldRole.VALUE:
                raise ValueReadBeforeFreeze(
                    f"{schema.name}: {field!r} is a value field; "
                    "reference reads never return one"
                )
        columns = ", ".join(_quote_identifier(f) for f in request.fields)
        sql = f"SELECT {columns} FROM {table}"  # noqa: S608  names checked against schema, quoted
        return PreparedRequest(
            _sql_url(sql),
            frozenset(request.fields),
            f"{schema.name}: reference rows",
        )
    if isinstance(request, DayValueRows):
        return _day_value_rows(schema, table, request, policy)
    # ValueRows and DayValueRows: the only requests that return value columns.
    for field in request.fields:
        _ = schema.role(field)
    _require_role(schema, request.code_field, FieldRole.CODE)
    _require_role(schema, request.time_field, FieldRole.TIME)
    if request.last < request.first:
        raise AccessError(f"{schema.name}: last day before first day")
    reason = policy.refusal(request.first, request.last)
    if reason is not None:
        raise ValueReadBeforeFreeze(
            f"{schema.name}: value rows for {request.first} to {request.last}: {reason}"
        )
    if not request.fields:
        raise AccessError(f"{schema.name}: no fields requested")
    columns = ", ".join(_quote_identifier(f) for f in request.fields)
    code_column = _quote_identifier(request.code_field)
    when = _quote_identifier(request.time_field)
    day_after = request.last + timedelta(days=1)
    sql = " ".join(
        [
            f"SELECT {columns}",
            f"FROM {table}",
            f"WHERE {code_column} = {_quote_literal(request.code)}",
            f"AND {when} >= {_quote_literal(_start_of(request.first))}",
            f"AND {when} < {_quote_literal(_start_of(day_after))}",
        ]
    )
    return PreparedRequest(
        _sql_url(sql),
        frozenset(request.fields),
        f"{schema.name}: values for {request.code}",
    )


def _day_value_rows(
    schema: ResourceSchema, table: str, request: DayValueRows, policy: AccessPolicy
) -> PreparedRequest:
    for field in request.fields:
        _ = schema.role(field)
    _require_role(schema, request.time_field, FieldRole.TIME)
    if request.last < request.first:
        raise AccessError(f"{schema.name}: last day before first day")
    reason = policy.refusal(request.first, request.last)
    if reason is not None:
        raise ValueReadBeforeFreeze(
            f"{schema.name}: value rows for {request.first} to {request.last}: {reason}"
        )
    if not request.fields:
        raise AccessError(f"{schema.name}: no fields requested")
    columns = ", ".join(_quote_identifier(f) for f in request.fields)
    when = _quote_identifier(request.time_field)
    day_after = request.last + timedelta(days=1)
    sql = " ".join(
        [
            f"SELECT {columns}",
            f"FROM {table}",
            f"WHERE {when} >= {_quote_literal(_start_of(request.first))}",
            f"AND {when} < {_quote_literal(_start_of(day_after))}",
        ]
    )
    return PreparedRequest(
        _sql_url(sql), frozenset(request.fields), f"{schema.name}: daily values"
    )


@dataclass(frozen=True)
class Response:
    """An HTTP status and body."""

    status: int
    body: bytes


Transport = Callable[[str, float], Response]
Sleeper = Callable[[float], None]


def urllib_transport(url: str, timeout_s: float) -> Response:
    """Fetch a URL with the standard library; HTTP errors become responses."""
    try:
        with urllib.request.urlopen(url, timeout=timeout_s) as reply:  # noqa: S310
            return Response(status=int(reply.status), body=reply.read())
    except urllib.error.HTTPError as err:
        return Response(status=err.code, body=err.read())


def fetch(
    url: str,
    scope: str,
    transport: Transport = urllib_transport,
    sleep: Sleeper = time.sleep,
) -> bytes:
    """Fetch a URL with at most four attempts, retrying only transient failures.

    CODING §5.2: waits of 2, 4 and 8 seconds; timeouts, connection errors,
    HTTP 429 and 5xx are retried; any other status fails at once. A body cut
    off mid-transfer (`http.client.IncompleteRead`) is a connection error.
    """
    last_failure = "no attempt made"
    for attempt in range(MAX_ATTEMPTS):
        try:
            response = transport(url, TIMEOUT_S)
        except (
            TimeoutError,
            urllib.error.URLError,
            OSError,
            http.client.IncompleteRead,
        ) as err:
            last_failure = f"{type(err).__name__}: {err}"
        else:
            if response.status == 200:
                return response.body
            last_failure = f"HTTP {response.status}"
            if response.status not in RETRYABLE_STATUS:
                break
        if attempt < MAX_ATTEMPTS - 1:
            LOGGER.warning(
                "retrying %s after %s (attempt %d)", scope, last_failure, attempt + 1
            )
            sleep(RETRY_WAITS_S[attempt])
    raise FetchFailed(f"{scope}: {last_failure}")


@dataclass(frozen=True)
class QueryResult:
    """Records and field names from one request, sorted for determinism."""

    scope: str
    fields: tuple[str, ...]
    records: tuple[Mapping[str, object], ...]


def _record_key(record: Mapping[str, object]) -> str:
    return json.dumps(record, sort_keys=True, default=str)


def parse(body: bytes, prepared: PreparedRequest) -> QueryResult:
    """Parse a CKAN reply, and refuse any field the request did not ask for.

    A second line of defence for PIPELINE_RULES §16: if the server returns a
    column the request did not name, the reply is rejected unread.
    """
    reply = json.loads(body)
    if prepared.kind == "bmrs":
        return _parse_bmrs(reply, prepared)
    if not isinstance(reply, dict) or reply.get("success") is not True:
        raise AccessError(f"{prepared.scope}: CKAN reported failure")
    result = reply.get("result")
    if not isinstance(result, dict):
        raise AccessError(f"{prepared.scope}: reply has no result")
    if prepared.kind == "files":
        return _parse_files(result, prepared)
    raw_fields = result.get("fields", [])
    if not isinstance(raw_fields, list):
        raise AccessError(f"{prepared.scope}: fields is not a list")
    names = tuple(
        sorted(str(f["id"]) for f in raw_fields if isinstance(f, dict) and "id" in f)
    )
    records_raw = result.get("records", [])
    if not isinstance(records_raw, list):
        raise AccessError(f"{prepared.scope}: records is not a list")
    if prepared.expected_fields:
        returned = set(names)
        for record in records_raw:
            if isinstance(record, dict):
                returned.update(str(k) for k in record)
        extra = returned - prepared.expected_fields
        if extra:
            raise AccessError(
                f"{prepared.scope}: unrequested fields returned: {sorted(extra)}"
            )
    elif records_raw:
        raise AccessError(f"{prepared.scope}: rows returned for a field-name request")
    records = tuple(
        sorted(
            (
                MappingProxyType({str(k): v for k, v in r.items()})
                for r in records_raw
                if isinstance(r, dict)
            ),
            key=_record_key,
        )
    )
    if len(records) != len(records_raw):
        raise AccessError(f"{prepared.scope}: a record is not an object")
    return QueryResult(scope=prepared.scope, fields=names, records=records)


def _parse_bmrs(reply: object, prepared: PreparedRequest) -> QueryResult:
    """Parse a BMRS reply: a bare list, or an object holding a `data` list.

    Every record must be an object whose keys the request expected; any other
    key rejects the whole reply unread (PIPELINE_RULES §16).
    """
    rows = reply.get("data") if isinstance(reply, dict) else reply
    if not isinstance(rows, list):
        raise AccessError(f"{prepared.scope}: reply holds no list of records")
    records = []
    for row in rows:
        if not isinstance(row, dict):
            raise AccessError(f"{prepared.scope}: a record is not an object")
        extra = {str(k) for k in row} - prepared.expected_fields
        if extra:
            raise AccessError(
                f"{prepared.scope}: unrequested fields returned: {sorted(extra)}"
            )
        records.append(MappingProxyType({str(k): v for k, v in row.items()}))
    ordered = tuple(sorted(records, key=_record_key))
    return QueryResult(
        scope=prepared.scope,
        fields=tuple(sorted(prepared.expected_fields)),
        records=ordered,
    )


def _parse_files(
    result: Mapping[str, object], prepared: PreparedRequest
) -> QueryResult:
    """Keep only each file's name, id and dates; never its contents or URL."""
    resources = result.get("resources")
    if not isinstance(resources, list):
        raise AccessError(f"{prepared.scope}: resources is not a list")
    records = []
    for resource in resources:
        if not isinstance(resource, dict):
            raise AccessError(f"{prepared.scope}: a resource is not an object")
        records.append(MappingProxyType({k: resource.get(k) for k in _FILE_KEYS}))
    ordered = tuple(sorted(records, key=lambda r: (str(r["name"]), str(r["id"]))))
    return QueryResult(scope=prepared.scope, fields=_FILE_KEYS, records=ordered)


def query(
    request: Request,
    policy: AccessPolicy,
    transport: Transport = urllib_transport,
    sleep: Sleeper = time.sleep,
) -> QueryResult:
    """Check, send and parse one request. The only public way to read data."""
    prepared = prepare(request, policy)
    started = datetime.now(UTC).isoformat(timespec="seconds")
    body = fetch(prepared.url, prepared.scope, transport, sleep)
    result = parse(body, prepared)
    LOGGER.info(
        "read %s: %d rows, started %s", prepared.scope, len(result.records), started
    )
    return result
