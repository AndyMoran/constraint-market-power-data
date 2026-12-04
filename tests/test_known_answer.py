"""Gate 1: every band in PLAN §7, every run (CODING §7.5, PIPELINE_RULES §12).

The full suite runs `known_answer.runs` runs of all 12 groups, spread over
the machine's processors. It fails the build if any check of any run misses.
"""

from __future__ import annotations

import io
import os
from fractions import Fraction
from pathlib import Path

import pytest

from cmpd.known_answer import (
    NAMES,
    Check,
    load_context,
    main,
    report,
    run_all,
    run_group,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "preregistration.yaml"


def test_there_are_twelve_groups() -> None:
    assert len(NAMES) == 12


def test_a_run_is_fixed_by_its_stream() -> None:
    ctx = load_context(CONFIG)
    assert run_group("G1", 3, ctx) == run_group("G1", 3, ctx)
    assert run_group("G1", 3, ctx) != run_group("G1", 4, ctx)


def test_checks_pass_and_fail_as_defined() -> None:
    band = Fraction(2, 100)
    assert Check("G", 0, "x", Fraction(1, 2), Fraction(51, 100), band).passed
    assert not Check("G", 0, "x", Fraction(1, 2), Fraction(53, 100), band).passed
    assert not Check("G", 0, "x", Fraction(0), Fraction(1, 10**6), None).passed
    assert not Check("G", 0, "x", Fraction(0), None, None).passed
    out = io.StringIO()
    assert not report([Check("G1", 0, "x", Fraction(0), None, None)], out)
    assert out.getvalue().endswith("Gate 1: FAIL\n")


def test_the_command_reports_a_short_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(ROOT)
    out = io.StringIO()
    assert main(["--runs", "1", "--group", "G10", "--workers", "1"], out) == 0
    assert out.getvalue().endswith("Gate 1: PASS\n")


def test_every_group_passes_one_run_in_this_process() -> None:
    """The same checks as the full suite, run here so coverage sees them."""
    checks = run_all(NAMES, 1, CONFIG, 1)
    assert {c.group for c in checks} == set(NAMES)
    assert all(c.passed for c in checks)


def test_gate_1_every_band_in_every_run() -> None:
    """PLAN §8 item 5: every band in §7 passes in all runs."""
    ctx = load_context(CONFIG)
    checks = run_all(NAMES, ctx.known.runs, CONFIG, os.cpu_count() or 1)
    failed = [c for c in checks if not c.passed]
    assert len({c.run for c in checks}) == ctx.known.runs
    assert not failed, [
        (c.group, c.run, c.name, c.expected, c.got) for c in failed[:20]
    ]
