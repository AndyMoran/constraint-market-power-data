"""Read metadata only: constraint groups' time ranges, or a dataset's files.

Replaces the two query scripts of 28 November 2026 (PLAN §8, Gate 0). Reads
through the access module, so it can return only codes, times, counts and
file names and dates.

Run from the repository root:

    uv run python -m cmpd.probe groups
    uv run python -m cmpd.probe files <dataset-id>
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TextIO

from cmpd.access import (
    CONSTRAINT_FLOWS,
    DatasetFiles,
    TimeRangeByCode,
    Transport,
    query,
    read_policy,
    urllib_transport,
)

CONFIG = Path("config/preregistration.yaml")
RANGE_KEYS = ("Constraint Group", "first_time", "last_time", "n_rows")
FILE_KEYS = ("name", "created", "last_modified", "id")


def format_rows(
    records: Sequence[Mapping[str, object]], keys: tuple[str, ...]
) -> list[str]:
    """Format records as tab-separated lines with a header, sorted."""
    rows = sorted(tuple(str(record.get(k)) for k in keys) for record in records)
    return ["\t".join(keys), *("\t".join(r) for r in rows)]


def main(
    argv: Sequence[str] | None = None,
    repo_root: Path = Path("."),
    transport: Transport = urllib_transport,
    out: TextIO = sys.stdout,
) -> int:
    """Print constraint groups' time ranges, or a dataset's file list."""
    parser = argparse.ArgumentParser(prog="cmpd.probe")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("groups", help="time range and row count per group")
    files = commands.add_parser("files", help="a NESO dataset's file names and dates")
    files.add_argument("dataset_id")
    args = parser.parse_args(argv)

    policy = read_policy(repo_root / CONFIG, repo_root)
    if args.command == "groups":
        request = TimeRangeByCode(
            CONSTRAINT_FLOWS, "Constraint Group", "Date_ Time GMT_BST"
        )
        lines = format_rows(query(request, policy, transport).records, RANGE_KEYS)
    else:
        result = query(DatasetFiles(args.dataset_id), policy, transport)
        lines = format_rows(result.records, FILE_KEYS)
    for line in lines:
        print(line, file=out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
