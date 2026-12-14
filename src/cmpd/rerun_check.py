"""Compare a rerun of a scored window with its earlier run (PLAN §8 item 7, D1).

Deviation D1 scored the baseline winter early, at tag `v1.0-baseline`. The
scoring run reruns it with the code at the scoring run's tag and reports any
difference. This module does that comparison file by file: every result
table must be byte-identical, and `summary.json` must be identical except
for `code_commit`, which names the code that ran. The inputs manifest is
compared too, so a rerun on different raw files shows as a difference
rather than passing unseen.

    python -m cmpd.rerun_check <earlier output folder> <rerun output folder>

It prints one line per file and exits 1 if any differs.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

# The files `cmpd.scoring` writes (cmpd.scoring._write_outputs, score_plan_window).
TABLES = (
    "results_internal.tsv",
    "results_public.tsv",
    "counts.tsv",
    "units_left_out_internal.tsv",
    "incomplete_internal.tsv",
    "inputs_manifest.tsv",
)
SUMMARY = "summary.json"
EXPECTED_TO_DIFFER = ("code_commit",)


def _without(path: Path, keys: Sequence[str]) -> object:
    loaded = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError(f"{path}: not a JSON object")
    return {k: v for k, v in loaded.items() if k not in keys}


def compare_runs(earlier: Path, rerun: Path) -> list[tuple[str, str]]:
    """Each output file's name and its result: same, differs or missing."""
    found = []
    for name in TABLES:
        a, b = earlier / name, rerun / name
        if not a.is_file() or not b.is_file():
            found.append((name, "missing"))
        else:
            found.append(
                (name, "same" if a.read_bytes() == b.read_bytes() else "differs")
            )
    a, b = earlier / SUMMARY, rerun / SUMMARY
    if not a.is_file() or not b.is_file():
        found.append((SUMMARY, "missing"))
    else:
        same = _without(a, EXPECTED_TO_DIFFER) == _without(b, EXPECTED_TO_DIFFER)
        found.append((SUMMARY, "same apart from code_commit" if same else "differs"))
    return found


def main(argv: Sequence[str] | None = None, out: TextIO = sys.stdout) -> int:
    """Print each file's result; 1 if any file differs or is missing."""
    parser = argparse.ArgumentParser(prog="python -m cmpd.rerun_check")
    parser.add_argument("earlier", type=Path)
    parser.add_argument("rerun", type=Path)
    args = parser.parse_args(argv)
    results = compare_runs(args.earlier, args.rerun)
    for name, result in results:
        print(f"{name}\t{result}", file=out)
    return 0 if all(r.startswith("same") for _, r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
