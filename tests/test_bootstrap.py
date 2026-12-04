"""The day-block bootstrap (PLAN §5.5), hand-worked and checked for determinism."""

from __future__ import annotations

from datetime import date, timedelta
from fractions import Fraction

import numpy as np
import pytest

from cmpd.bootstrap import (
    BootstrapError,
    Draws,
    block_draws,
    child_generator,
    draw_blocks,
    draw_days,
    interval,
    primary_draws,
)
from cmpd.definitions import Bootstrap
from cmpd.pivotality import Share

D1, D2, D3 = date(2025, 1, 1), date(2025, 1, 2), date(2025, 1, 3)
LEVEL = Fraction(95, 100)
SETTINGS = Bootstrap(LEVEL, 200, 20261204, 7)


def test_a_three_day_window_by_hand() -> None:
    """Share: day 1 has 1 pivotal of 2, day 2 none of 2, day 3 no periods.

    Replicate 1 draws each day once: 1 / 4 = 0.25.
    Replicate 2 draws day 1 three times: 3 / 6 = 0.5.
    Replicate 3 draws day 3 three times: no denominator, counted as empty.
    Percentiles of [0.25, 0.5], linear: 2.5th = 0.25 + 0.025 x 0.25 =
    0.25625; 97.5th = 0.25 + 0.975 x 0.25 = 0.49375.
    """
    draws = Draws((D1, D2, D3), np.array([[1, 1, 1], [3, 0, 0], [0, 0, 3]]))
    share = Share({D1: 1}, {D1: 2, D2: 2})
    got = interval(share, draws, LEVEL)
    assert got.low == pytest.approx(0.25625)
    assert got.high == pytest.approx(0.49375)
    assert got.empty_replicates == 1
    assert got.replicates == 3


def test_every_replicate_empty() -> None:
    draws = Draws((D1,), np.array([[1]]))
    got = interval(Share({}, {}), draws, LEVEL)
    assert (got.low, got.high, got.empty_replicates) == (None, None, 1)


def test_each_replicate_draws_as_many_days_as_the_window_holds() -> None:
    days = [D1 + timedelta(days=i) for i in range(146)]
    for draws in (primary_draws(days, SETTINGS), block_draws(days, SETTINGS)):
        assert draws.weights.shape == (200, 146)
        assert (draws.weights.sum(axis=1) == 146).all()


def test_draws_are_fixed_by_the_seed() -> None:
    days = [D1 + timedelta(days=i) for i in range(30)]
    a, b = primary_draws(days, SETTINGS), primary_draws(days, SETTINGS)
    assert np.array_equal(a.weights, b.weights)
    blocks = block_draws(days, SETTINGS)
    assert not np.array_equal(a.weights, blocks.weights)


def test_child_stream_i_is_the_same_whatever_the_number_spawned() -> None:
    spawned = np.random.SeedSequence(20261205).spawn(100)[42]
    expected = np.random.default_rng(spawned).integers(0, 10**9, size=5)
    got = child_generator(20261205, 42).integers(0, 10**9, size=5)
    assert np.array_equal(expected, got)


def test_blocks_are_consecutive_and_wrap() -> None:
    """Five days, blocks of 3: each replicate takes two blocks and keeps 5
    days, so some day is drawn at least once in every replicate, and one
    block starting on the last day wraps to the first two days."""

    class FixedStarts:
        def integers(self, low: int, high: int, size: tuple[int, int]) -> np.ndarray:
            return np.array([[4, 1]])

    days = [D1 + timedelta(days=i) for i in range(5)]
    draws = draw_blocks(days, 1, 3, FixedStarts())  # type: ignore[arg-type]  # a stub with only integers()
    # Blocks: days 4, 0, 1 then 1, 2 (cut at five days).
    assert draws.weights.tolist() == [[1, 2, 1, 0, 1]]


def test_bad_inputs_raise() -> None:
    rng = child_generator(1, 0)
    with pytest.raises(BootstrapError):
        draw_days([], 10, rng)
    with pytest.raises(BootstrapError):
        draw_blocks([D1], 10, 0, rng)
    with pytest.raises(BootstrapError):
        child_generator(-1, 0)
    with pytest.raises(BootstrapError):
        Draws((D2, D1), np.array([[1, 1]]))
    with pytest.raises(BootstrapError):
        Draws((D1,), np.array([[1, 1]]))
    draws = Draws((D1,), np.array([[1]]))
    with pytest.raises(BootstrapError):
        interval(Share({D2: 1}, {D2: 1}), draws, LEVEL)
    with pytest.raises(BootstrapError):
        interval(Share({}, {D1: 1}), draws, Fraction(1))
