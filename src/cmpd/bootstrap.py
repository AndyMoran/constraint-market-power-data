"""Day-block bootstrap intervals for the pivotal shares (PLAN §5.5).

The bootstrap draws days from the window with replacement, as many as the
window holds, and recomputes each share from the drawn days' pooled
numerator and denominator. The interval runs between two percentiles of the
replicates. One set of draws serves every view, metric, slice and Enfield
run: draws are made once, as a matrix of how often each replicate drew each
day, and every share is reweighted by the same matrix.

Streams: the seed's child stream 0 draws single days; child stream 1 draws
circular blocks of consecutive days, the sensitivity. Child stream *i* of a
seed is numpy's `SeedSequence(seed, spawn_key=(i,))`, the same child that
`SeedSequence(seed).spawn(n)[i]` gives for any n > i.

Percentiles use numpy's default, linear interpolation between order
statistics. A replicate whose drawn days hold no denominator is left out of
the percentiles and counted.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from fractions import Fraction

import numpy as np
import numpy.typing as npt

from cmpd.definitions import Bootstrap
from cmpd.pivotality import Share

PRIMARY_STREAM = 0
BLOCK_STREAM = 1


class BootstrapError(Exception):
    """A bootstrap input breaks a contract the code relies on."""


def child_generator(seed: int, stream: int) -> np.random.Generator:
    """A generator on child stream `stream` of `SeedSequence(seed)` (§5.5, §7)."""
    if seed < 0 or stream < 0:
        raise BootstrapError(f"seed {seed} or stream {stream} below zero")
    return np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(stream,)))


@dataclass(frozen=True)
class Draws:
    """How often each replicate drew each day of the window."""

    days: tuple[date, ...]
    weights: npt.NDArray[np.int64]  # replicates x days

    def __post_init__(self) -> None:
        if self.weights.shape[1] != len(self.days):
            raise BootstrapError("weights and days disagree")
        if list(self.days) != sorted(set(self.days)):
            raise BootstrapError("days must be distinct and sorted")


def _weights(index: npt.NDArray[np.int64], n_days: int) -> npt.NDArray[np.int64]:
    out = np.zeros((index.shape[0], n_days), dtype=np.int64)
    rows = np.repeat(np.arange(index.shape[0]), index.shape[1])
    np.add.at(out, (rows, index.ravel()), 1)
    return out


def draw_days(days: Sequence[date], replicates: int, rng: np.random.Generator) -> Draws:
    """PLAN §5.5: single days drawn with replacement, len(days) per replicate."""
    window = tuple(sorted(days))
    if not window or replicates < 1:
        raise BootstrapError("need at least one day and one replicate")
    index = rng.integers(0, len(window), size=(replicates, len(window)))
    return Draws(window, _weights(index, len(window)))


def draw_blocks(
    days: Sequence[date], replicates: int, block_days: int, rng: np.random.Generator
) -> Draws:
    """PLAN §5.5's sensitivity: circular blocks of consecutive days.

    Each replicate draws block starts uniformly, takes `block_days` days from
    each, wrapping from the last day to the first, and keeps the first
    len(days) days drawn.
    """
    window = tuple(sorted(days))
    n = len(window)
    if not window or replicates < 1 or block_days < 1:
        raise BootstrapError("need days, replicates and a block length")
    n_blocks = -(-n // block_days)
    starts = rng.integers(0, n, size=(replicates, n_blocks))
    offsets = np.arange(block_days)
    index = (starts[:, :, None] + offsets[None, None, :]) % n
    index = index.reshape(replicates, n_blocks * block_days)[:, :n]
    return Draws(window, _weights(index, n))


@dataclass(frozen=True)
class Interval:
    """A share's bootstrap interval, and how many replicates were empty."""

    low: float | None
    high: float | None
    empty_replicates: int
    replicates: int


def _column(counts: dict[date, int], days: tuple[date, ...]) -> npt.NDArray[np.int64]:
    outside = set(counts) - set(days)
    if outside:
        raise BootstrapError(f"counts on days outside the window: {sorted(outside)}")
    return np.array([counts.get(d, 0) for d in days], dtype=np.int64)


def interval(share: Share, draws: Draws, level: Fraction) -> Interval:
    """PLAN §5.5: percentile interval of the pooled share over the replicates."""
    if not 0 < level < 1:
        raise BootstrapError(f"level out of range: {level}")
    num = draws.weights @ _column(dict(share.numerator), draws.days)
    den = draws.weights @ _column(dict(share.denominator), draws.days)
    full = den > 0
    empty = int((~full).sum())
    total = int(draws.weights.shape[0])
    if not full.any():
        return Interval(None, None, empty, total)
    ratios = num[full] / den[full]
    tail = float((1 - level) / 2) * 100
    low, high = np.percentile(ratios, [tail, 100 - tail])
    return Interval(float(low), float(high), empty, total)


def primary_draws(days: Sequence[date], settings: Bootstrap) -> Draws:
    """The shared single-day draws for every share of one window (stream 0)."""
    rng = child_generator(settings.seed, PRIMARY_STREAM)
    return draw_days(days, settings.replicates, rng)


def block_draws(days: Sequence[date], settings: Bootstrap) -> Draws:
    """The shared circular-block draws, the sensitivity (stream 1)."""
    rng = child_generator(settings.seed, BLOCK_STREAM)
    return draw_blocks(days, settings.replicates, settings.sensitivity_block_days, rng)
