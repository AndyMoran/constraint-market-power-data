"""Tests for the baseline rerun comparison (PLAN §8 item 7, deviation D1)."""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path

from cmpd.rerun_check import SUMMARY, TABLES, compare_runs, main


def _run(folder: Path, commit: str, share: str = "0.3880") -> Path:
    folder.mkdir(parents=True)
    for name in TABLES:
        (folder / name).write_text(
            f"metric\tshare\nprimary V0\t{share}\n", encoding="utf-8"
        )
    summary = {"code_commit": commit, "cells": 10}
    (folder / SUMMARY).write_text(json.dumps(summary), encoding="utf-8")
    return folder


def test_a_rerun_differing_only_in_its_commit_is_the_same(tmp_path: Path) -> None:
    a = _run(tmp_path / "a", "159469e")
    b = _run(tmp_path / "b", "abc1234")
    out = io.StringIO()
    assert main([str(a), str(b)], out) == 0
    assert "summary.json\tsame apart from code_commit" in out.getvalue()


def test_a_changed_share_or_missing_file_fails(tmp_path: Path) -> None:
    a = _run(tmp_path / "a", "159469e")
    b = _run(tmp_path / "b", "abc1234", share="0.4000")
    assert ("results_public.tsv", "differs") in compare_runs(a, b)
    assert main([str(a), str(b)], io.StringIO()) == 1
    c = tmp_path / "c"
    shutil.copytree(a, c)
    (c / "counts.tsv").unlink()
    assert ("counts.tsv", "missing") in compare_runs(a, c)
